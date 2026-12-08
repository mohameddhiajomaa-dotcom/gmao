# Lot 22.1 « AMDEC » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task (exécution native ; aucun commit).

**Goal:** AMDEC de machine, de composant ou générique d'un type, notées sur la grille de l'organisation (C = G × F × D), validées et révisées, avec suivi des actions, conversion d'une action en plan préventif, modes de défaillance d'un composant, export Excel et écrans.

**Architecture:** nouvelle app `apps/reliability` (modèles `FmeaGrid`, `Fmea`, `FmeaLine` ; services `grid.py`, `fmeas.py`, `conversion.py`, `export.py` ; API `api.py`) ; front `features/reliability/` (liste, fiche et éditeur, grille, onglet des fiches machine et composant).

**Tech Stack:** Django 5 + DRF, PostgreSQL 16, openpyxl, pytest ; React + TypeScript, TanStack Query/Router, shadcn/ui, Vitest + MSW.

**Spec:** `docs/superpowers/specs/2026-11-21-lot22-amdec-fiabilite-design.md` (choix 1 à 8, 10 à 13) ; conception `02-modele-de-donnees.md` § 15, `03-api.md` § 18, `04-ecrans.md` § 3.11.

## Global Constraints

- C = G × F × D, C' = G' × F' × D' (calculés côté serveur, stockés) ; notes entières dans 1..longueur de l'échelle de la grille.
- Grille par défaut : 3 échelles de 1 à 4, seuil d'action (acceptable) 12, seuil critique 27.
- Au plus une AMDEC brouillon et une validée par cible (machine, composant ou type).
- AMDEC validée : analyse figée ; suivi des actions modifiable. Archivée : lecture seule.
- Générique (sans site) : écriture réservée aux rôles valables sur tous les sites.
- i18n FR/EN ; aucun commit ; backend dans Docker ; pytest et Vitest jamais en même temps.

## Review Focus

1. Modifier l'analyse d'une AMDEC validée (ligne, note, ajout ou suppression de ligne) est refusé ; le suivi des actions passe.
2. Deux brouillons pour la même cible, ou une seconde validée sans archivage : refusés (contrainte et service).
3. Conversion d'une ligne : refus d'une seconde conversion, refus sans droit sur le préventif du site, cible d'un autre type pour une AMDEC générique refusée.
4. Raccourcir une échelle sous une note utilisée : refusé.
5. AMDEC générique : un rôle limité à un site ne la modifie pas ; il la lit.

---

### Task 1: App, modèles, grille, droits, migrations

**Files:** Create `backend/apps/reliability/{__init__,apps,models}.py`, `services/{__init__,grid}.py`, `tests/{__init__,conftest,test_models_grid}.py` ; Modify `config/settings/base.py` (INSTALLED_APPS après purchasing, ENUM_NAME_OVERRIDES `FmeaStatusEnum`, `FmeaActionStatusEnum`), `apps/core/system_roles.py` (`MANAGED_APPS` + `reliability` ; `FMEA_READ`, `FMEA_ALL`), `apps/core/models/numbering.py` (`ObjectType.FMEA`), `apps/core/services/reference_data.py` (`AMDEC-{SEQ:5}`, jamais remis à zéro).

**Interfaces — Produces:**
- `FmeaGrid(organisation OneToOne, severity_scale, occurrence_scale, detection_scale : JSON [{"level": n, "label", "description"}], acceptable_threshold=12, critical_threshold=27)` ; `grid.for_organisation(org) -> FmeaGrid` (crée la grille par défaut) ; `grid.save_grid(grid, *, user, severity_scale, occurrence_scale, detection_scale, acceptable_threshold, critical_threshold)` (2 à 10 niveaux, niveaux 1..n dans l'ordre, libellé non vide ; 1 < acceptable ≤ critique ≤ max C ; refus si une note utilisée dépasse la nouvelle longueur) ; `grid.band(grid, c) -> "OK" | "WATCH" | "CRITICAL"`.
- `FmeaStatus` DRAFT/VALIDATED/ARCHIVED ; `Fmea(organisation, site null, asset null, asset_class null, code, title, revision=1, status, analysed_on, team, notes, validated_at, validated_by)` ; contrainte : exactement une cible (asset ou asset_class) ; uniques partiels : (asset, status) et (asset_class, status) pour DRAFT et VALIDATED ; code + révision unique par organisation.
- `ActionStatus` TODO/IN_PROGRESS/DONE ; `FmeaLine(fmea, sequence, function, failure_code null (FailureCode PROBLEM), failure_mode, effect, cause, detection_means, severity, occurrence, detection, criticality, recommended_action, action_owner null (people.Employee), action_due_on, action_status, pm_plan null (preventive.PMPlan, SET_NULL), severity_after, occurrence_after, detection_after, criticality_after)`.
- Droits : `FMEA_READ` (view fmea, fmealine, fmeagrid) au chef d'équipe et au technicien ; `FMEA_ALL` (+ add/change/delete fmea et fmealine, change fmeagrid) au responsable maintenance et aux méthodes ; Direction par `VIEW_ALL`, administrateur par `ALL`.

- [ ] **Step 1 (RED)** `test_models_grid.py` : `test_default_grid_is_one_to_four_with_thresholds_12_and_27` ; `test_band_colours` (11 → OK, 12 → WATCH, 27 → CRITICAL) ; `test_grid_refuses_shrinking_below_used_rating` (ligne notée G = 4, échelle G ramenée à 3 → ValidationError) ; `test_grid_thresholds_must_fit` ; `test_one_draft_and_one_validated_per_target` (IntegrityError) ; `test_fmea_has_exactly_one_target` ; `test_permissions_by_role` (méthodes : add_fmea ; chef d'équipe : view_fmea sans add ; magasinier : rien).
- [ ] **Step 2:** lancer → FAIL. **Step 3:** implémentation, `makemigrations reliability core`. **Step 4:** PASS.

### Task 2: AMDEC : création, lignes, cycle, révisions, gel

**Files:** Create `services/fmeas.py`, `tests/test_fmeas.py`.

**Interfaces — Produces:**
- `fmeas.create(*, user, title, asset=None, asset_class=None, team="", analysed_on=None, notes="") -> Fmea` (site = celui de l'équipement ; générique : sans site ; refus si un brouillon existe déjà pour la cible ; code par `next_code(ObjectType.FMEA)`).
- `fmeas.save_line(fmea, *, user, line=None, **fields) -> FmeaLine` : champs d'analyse (`ANALYSIS_FIELDS`) seulement en brouillon ; champs de suivi (`TRACKING_FIELDS` : action_owner, action_due_on, action_status, severity_after, occurrence_after, detection_after) en brouillon ou validée ; rien sur une archivée ; notes dans l'échelle ; C et C' recalculés ; `failure_code` de niveau Problème de l'organisation (le libellé remplit `failure_mode` vide).
- `fmeas.delete_line(line, *, user)` (brouillon), `fmeas.update(fmea, *, user, **header)` (brouillon : titre, équipe, date, notes).
- `fmeas.validate(fmea, *, user) -> Fmea` : au moins une ligne ; toutes notées ; action préconisée si C ≥ seuil d'action ; archive la validée précédente de la même cible.
- `fmeas.new_revision(fmea, *, user) -> Fmea` : depuis une validée ; refus si un brouillon existe ; copie l'en-tête (révision + 1) et les lignes (suivi compris, sans `pm_plan`… voir Ruling si changé).
- `fmeas.failure_modes(component) -> list[dict]` (lignes de l'AMDEC du composant, validée sinon brouillon, et de l'AMDEC générique validée de son type ; source indiquée).
- `fmeas.can_write(user, fmea, perm) -> bool` (site : `has_site_perm` ; générique : `site_access(user, perm).all_sites`).

- [ ] **Step 1 (RED)** : `test_criticality_is_g_times_f_times_d` (2 × 3 × 4 = 24 ; après 1 × 2 × 4 = 8) ; `test_rating_outside_scale_refused` ; `test_validated_freezes_analysis_but_not_tracking` (modifier l'effet → BusinessRuleError ; responsable, échéance, état, G' → OK ; ajout de ligne refusé) ; `test_validate_needs_rated_lines_and_actions_above_threshold` ; `test_new_revision_copies_then_archives_previous_on_validation` ; `test_second_draft_for_same_target_refused` ; `test_generic_fmea_write_needs_all_sites_role` ; `test_failure_modes_of_a_component_merge_own_and_generic`.
- [ ] **Step 2:** FAIL. **Step 3:** implémentation. **Step 4:** PASS.

### Task 3: Conversion d'une action en plan préventif

**Files:** Create `services/conversion.py`, `tests/test_conversion.py`.

**Interfaces — Produces:** `conversion.to_pm_plan(line, *, user, asset=None, job_plan=None, interval_value=6, interval_unit="MONTH", anchor_date=None, job_plan_code=None, plan_code=None, plan_name=None) -> PMPlan` : AMDEC validée ou brouillon (pas archivée) ; ligne avec action préconisée et sans `pm_plan` ; cible = équipement de l'AMDEC, sinon `asset` (obligatoire pour une générique, de la classe de l'AMDEC) ; droits : `reliability.change_fmea` sur la cible + `preventive.add_pmplan` et (si nouvelle gamme) `preventive.add_jobplan` sur le site de la cible, sinon `PermissionDenied` ; nouvelle gamme : code `AMDEC-<n°>-L<rang>` (suffixe -2, -3… s'il existe), nom = action (200 caractères), une opération = action, activée ; plan : code `PM-<équipement>-A<rang>` (suffixe si besoin), type d'OT `PREV`, déclencheur `TIME` (intervalle, unité, date de départ = aujourd'hui) ; ligne : `pm_plan`, `action_status = DONE`.

- [ ] **Step 1 (RED)** : `test_converts_line_into_active_job_plan_and_pm_plan` ; `test_second_conversion_refused` ; `test_conversion_needs_preventive_rights_on_site` (chef d'équipe → PermissionDenied ; méthodes → OK) ; `test_generic_fmea_needs_an_asset_of_its_class` ; `test_existing_active_job_plan_can_be_reused` ; `test_codes_are_suffixed_when_taken`.
- [ ] **Step 2:** FAIL. **Step 3:** implémentation. **Step 4:** PASS.

### Task 4: API, export, schéma

**Files:** Create `apps/reliability/api.py`, `services/export.py`, `tests/test_api.py` ; Modify `config/api_v1.py`, `apps/reliability/apps.py` (audit `Fmea`, cibles de documents `reliability.fmea`).

**Interfaces — Produces (routes) :**
- `GET/PATCH /fmea-grid/` (lecture : `view_fmeagrid` ; écriture : `change_fmeagrid` sur tous les sites).
- `GET/POST /fmeas/` (filtres `asset` (et ses composants avec `include_components=true`), `asset_class`, `site`, `status`, `generic`, `overdue_actions`, recherche) ; `GET/PATCH /fmeas/{id}/` ; `POST /fmeas/{id}/validate/`, `/new-revision/` ; `GET /fmeas/{id}/export/` (xlsx) ; lignes : `POST /fmeas/{id}/lines/`, `PATCH/DELETE /fmeas/{id}/lines/{line_id}/`, `POST /fmeas/{id}/lines/{line_id}/create-pm-plan/` ; `GET /assets/{id}/failure-modes/`.
- Détail : en-tête, cible (code, nom, type), `site_code`, compteurs (`lines_count`, `critical_count`, `overdue_actions`, `max_criticality`), `band` des lignes, `lines` (libellés du code, du responsable, du plan), `grid` résumée (échelles, seuils), `can_edit_analysis`, `can_edit_tracking`.
- Portée : machine et composant par site (`view_fmea`) ; génériques visibles de tout lecteur de l'organisation.

- [ ] **Step 1 (RED)** : `test_planner_creates_rates_validates_and_converts` ; `test_team_leader_reads_only` ; `test_other_site_hidden_generic_visible` ; `test_export_is_xlsx` ; `test_failure_modes_endpoint` ; `test_grid_api`.
- [ ] **Step 2:** FAIL. **Step 3:** implémentation, `spectacular --validate --fail-on-warn`. **Step 4:** PASS.

### Task 5: Écrans

**Files:** Create `frontend/src/features/reliability/{api.ts,labels.tsx,FmeasPage.tsx,FmeaPage.tsx,FmeaLineDialog.tsx,ConvertDialog.tsx,FmeaGridPage.tsx,AssetFmeaTab.tsx,reliability.test.tsx}` ; Modify `router.tsx` (`/reliability/fmeas`, `/reliability/fmeas/$fmeaId`, `/administration/fmea-grid`), `Sidebar.tsx` (« Fiabilité »), `features/assets/AssetPage.tsx` (onglet « AMDEC »), locales FR/EN, `test/fixtures.ts`, `features/audit/api.ts` (historique `fmeas`).

- [ ] Liste (cible, révision, statut, lignes critiques, actions en retard ; filtres statut et « génériques ») ; « Nouvelle AMDEC » (machine ou composant, ou type).
- [ ] Fiche : en-tête et actions (Valider, Nouvelle révision, Exporter) ; éditeur en grille (fonction, mode, effet, cause, détection, G, F, D, C coloré, action, responsable, échéance, état, G'/F'/D'/C') ; ligne en boîte d'édition (analyse en brouillon, suivi seulement en validée) ; « Créer un plan préventif » (boîte : cible pour une générique, gamme nouvelle ou existante, intervalle) ; documents, commentaires, historique.
- [ ] Grille (Administration) : trois échelles éditables (niveaux, libellés, descriptions), seuils, aperçu des couleurs.
- [ ] Onglet « AMDEC » des fiches machine et composant (liste et création ; pour un composant : « Modes de défaillance »).
- [ ] Tests : `liste les AMDEC avec les actions en retard`, `colore C selon les seuils et bloque l'analyse d'une AMDEC validée`, `crée un plan préventif depuis une ligne`, `montre les modes de défaillance d'un composant`.

### Task 6: Jeu de démonstration

**Files:** Create `apps/reliability/seed.py`, `tests/test_seed.py` ; Modify `apps/reliability/apps.py` (enregistrement, après les demandes de prix).

`seed_reliability(org) -> str`, rejouable : grille par défaut ; AMDEC validée d'une presse (8 à 10 lignes sur ses composants, codes Problème du bloc 1, deux actions converties en plans préventifs, une en retard), sa révision 2 en brouillon ; AMDEC brouillon d'un moteur de la presse ; AMDEC générique validée du type « Moteur ».

- [ ] **Step 1 (RED)** `test_seed_reliability_twice`. **Step 3:** implémentation. **Step 4:** PASS ; `seed_demo` ×2.

### Task 7: Documentation

E77 (partie AMDEC), § 5.5, notes « Livré au lot 22 » de 02 § 15, 03 § 18, 04 § 3.11 et fiche composant.
