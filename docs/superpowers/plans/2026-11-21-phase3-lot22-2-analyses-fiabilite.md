# Lot 22.2 « Analyses de fiabilité » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task (exécution native ; aucun commit).

**Goal:** Pareto des pannes par machine et par coût, MTBF par type de composant toutes machines confondues, top 10 des machines critiques enrichi (coût, criticité, AMDEC), sur la page Indicateurs, avec des composants défaillants dans le jeu.

**Architecture:** `apps/analytics/services/reliability.py` (MTBF par type, top 10 enrichi) et `failure_analysis.py` (Pareto par machine et par coût) ; actions de `KpiViewSet` ; sections de `features/kpis/KpiPage.tsx`.

**Tech Stack:** Django 5 + DRF, pytest ; React + TypeScript, Recharts, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-21-lot22-amdec-fiabilite-design.md` (choix 9 et 13) ; conception `02-modele-de-donnees.md` § 15 (MTBF par type de composant), `03-api.md` § 18.

## Global Constraints

- Mêmes définitions que les indicateurs existants : défaillance = correctif clôturé avec codes (`scope.failures`) ; temps de fonctionnement = en service moins arrêts.
- Main-d'œuvre masquée (E56) : sans le droit, coûts **hors main-d'œuvre**, signalés.
- Réponse du top 10 compatible (champs ajoutés seulement).
- i18n FR/EN ; aucun commit.

## Review Focus

1. Pareto par coût sans droit sur la main-d'œuvre : jamais le total avec main-d'œuvre.
2. Type de composant sans panne : MTBF vide (pas d'infini), composants comptés.
3. Machine réformée : hors des analyses (comme `failures`).
4. % cumulé du Pareto : 100 % sur la dernière barre, ordre décroissant stable.
5. Top 10 trié par coût sans droit : tri sur le coût hors main-d'œuvre.

---

### Task 1: Pareto par machine et par coût

**Files:** Modify `apps/analytics/services/failure_analysis.py`, `apps/analytics/api/views.py` (`GET /kpis/failure-pareto/?by=machine|cost|mode`), `api/serializers.py` ; Create `apps/analytics/tests/test_reliability_analyses.py`.

**Interfaces — Produces:** `failure_analysis.pareto_by_machine(scope) -> list[dict]` (`asset_id`, `code`, `name`, `count`, `downtime_hours`, `cumulative_percent`) ; `failure_analysis.pareto_by_cost(scope, *, with_labor: bool) -> list[dict]` (`asset_id`, `code`, `name`, `cost`, `count`, `cumulative_percent`) — coût = Σ `total_cost` des pannes (hors `labor_cost` si `with_labor=False`), pannes de la machine et de ses composants.

- [ ] **Step 1 (RED)** : `test_pareto_by_machine_sorted_with_cumulative_percent` ; `test_pareto_by_cost_without_labor_excludes_labor` ; `test_decommissioned_machine_left_out`.
- [ ] **Step 2:** FAIL. **Step 3:** implémentation. **Step 4:** PASS.

### Task 2: MTBF par type de composant

**Files:** Modify `apps/analytics/services/reliability.py`, `api/views.py` (`GET /kpis/component-types/`), `api/serializers.py`, test du Task 1.

**Interfaces — Produces:** `reliability.by_component_type(scope) -> list[dict]` (`asset_class`, `code`, `name`, `components`, `failures`, `operating_hours`, `downtime_hours`, `mtbf_hours`, `mttr_hours`) : composants (non réformés) des machines du périmètre, groupés par type ; temps de fonctionnement = Σ temps de fonctionnement de la machine de chaque composant ; pannes = `failures(scope)` dont le composant défaillant est du type ; tri : pannes décroissantes puis MTBF croissant.

- [ ] **Step 1 (RED)** : `test_mtbf_by_component_type` (2 moteurs sur 2 machines, 3 pannes moteur → MTBF = heures cumulées / 3) ; `test_type_without_failure_has_no_mtbf`.
- [ ] **Step 2:** FAIL. **Step 3:** implémentation. **Step 4:** PASS.

### Task 3: Top 10 enrichi

**Files:** Modify `reliability.top_assets`, `TopAssetSerializer`, vue `top-assets` (`by=failures|downtime|cost`).

**Interfaces — Produces:** lignes du top 10 + `cost` (pannes, hors main-d'œuvre sans le droit), `criticality` (classe de la machine), `fmea_max_criticality` (plus forte C des lignes des AMDEC non archivées de la machine et de ses composants) ; tri `failures` (défaut, inchangé), `downtime`, `cost`.

- [ ] **Step 1 (RED)** : `test_top_assets_sorted_by_cost_with_criticality_and_fmea` ; test existant du top 10 inchangé → PASS.
- [ ] **Step 3:** implémentation. **Step 4:** PASS.

### Task 4: Page Indicateurs

**Files:** Modify `frontend/src/features/kpis/{KpiPage.tsx,FailurePareto.tsx,api.ts}`, Create `features/kpis/ComponentTypesTable.tsx`, locales, `kpi-page.test.tsx`.

- [ ] Pareto : sélecteur « par mode / par machine / par coût » (barres + courbe du % cumulé ; mention « hors main-d'œuvre ») ; top 10 : tri (pannes, arrêt, coût), colonnes coût, criticité, C max AMDEC (lien vers l'AMDEC) ; section « MTBF par type de composant ».
- [ ] Tests : `change le Pareto par machine puis par coût`, `affiche le MTBF par type de composant`.

### Task 5: Jeu de démonstration (composant défaillant) et livraison

**Files:** Create `apps/reliability/seed_failed_components.py` (ou section du jeu 22.1), test ; README (section lot 22, parcours), CLAUDE.md, E77, § 5.5, notes 02/03/04.

- [ ] Renseigner `failed_component` sur les pannes de l'historique sans composant : composant de la machine dont le type correspond au mode de la panne (table de correspondance mode → type), sinon le premier composant de la machine ; rejouable.
- [ ] Vérification complète : backend (ruff, format, migrations, schéma, pytest complet seul), front (tsc, eslint, prettier, build, Vitest complet seul), `seed_demo` ×2.
