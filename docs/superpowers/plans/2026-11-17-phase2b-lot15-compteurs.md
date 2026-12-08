# Phase 2B — Lot 15 : Compteurs et fin de vie des composants — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Phase 2B en sept lots (2026-11-16) ; lot 15 lancé le 2026-11-17 (« Commencer le lot 15 »). Pas de conception séparée : le lot suit la conception existante (D17, E4, 02 `Meter`, `MeterReading`, `MountingHistory`, règle 19) ; mes choix sont listés ci-dessous et repris dans le compte rendu. Un seul plan.

**Goal:** Compteurs par machine ou composant (heures de marche, cycles, distance, autre), relevés datés saisis ou importés, moyenne journalière, usage cumulé des composants depuis leur montage calculé à partir du compteur de la machine porteuse (D17), et alerte de fin de vie au seuil paramétrable (règle 19, 90 % par défaut).

**Architecture:** `assets/models/meters.py` (`Meter`, `MeterReading`, immuable), services `assets/services/meters.py` (`add_reading`, `avg_daily_usage`) et `assets/services/usage.py` (`apply_delta`, règle 19). Champs sur `Asset` : `usage_since_install`, `life_alert_pct`, `life_alert_sent_at` ; sur `MountingHistory` : `meter_at_mount`, `meter_at_removal`, `usage`. Le remplacement (règle 5, `work.services.components`) remet l'usage à zéro et remplit l'historique. Import par le cadre des imports existant.

**Spec:** SPEC 2.4 (« Compteurs par machine ou composant : heures de marche, cycles, km, etc. Relevés datés, saisis manuellement ou importés. Ils alimentent les plans préventifs et la durée de vie des composants »), 3.4 (« Une alerte se déclenche quand l'usage cumulé atteint 90 % de la durée de vie prévue (seuil paramétrable) ») ; conception D17, E4, 02 (`Meter`, `MeterReading`, `Asset.usage_since_install`, `life_alert_pct`, `MountingHistory.meter_at_*`, `usage`), règle 19 (`assets.services.usage`), 03 (`/meters/`, `/meters/{id}/readings/`, `/meter-readings/import/`), 04 (onglet « Compteurs & mesures »).

## Décisions (mes choix)

1. **Compteur** sur une machine ou un composant : `code` unique sur le nœud, `name`, `meter_type` (`RUNNING_HOURS` « Heures de marche », `CYCLES` « Cycles », `DISTANCE` « Distance », `OTHER` « Autre »), `unit` (texte court : h, cycles, km…), `current_value`, `last_reading_at`, `avg_daily_usage` (moyenne des 90 derniers jours, recalculée à chaque relevé). Suppression logique ; un compteur qui a des relevés ne se supprime pas (il se désactive).
2. **Relevé** immuable : valeur cumulée ; refusée si elle est inférieure à la précédente, sauf « remise à zéro » (`is_reset`, compteur remplacé : le delta vaut la valeur) ; refusée si elle est datée avant le dernier relevé ou dans le futur ; `source` `MANUAL`, `IMPORT`, `WORK_ORDER` ; OT facultatif. Une erreur se corrige par un nouveau relevé (pas de modification).
3. **Usage (D17)** : un relevé d'un compteur de **machine** ajoute son delta à l'usage des composants de son arbre (non réformés) dont l'unité de durée de vie correspond (`HOURS` ↔ `RUNNING_HOURS`, `CYCLES` ↔ `CYCLES`) et qui n'ont pas leur propre compteur de ce type ; un relevé d'un compteur de **composant** l'alimente lui-même. Un composant sans date de montage compte aussi (usage depuis la mise en place des compteurs).
4. **Règle 19** : seuil `life_alert_pct` du composant, sinon `Organisation.settings["component_life_alert_pct"]`, sinon 90 ; quand l'usage atteint le seuil, notification `COMPONENT_LIFE` « Composant en fin de vie » aux responsables du site (`work.approve_workorder`) et aux planificateurs (`work.plan_workorder`), une fois par montage (`life_alert_sent_at`).
5. **Remplacement (règle 5)** : la ligne déposée reçoit `meter_at_removal` et `usage` (usage du montage), la nouvelle pose `meter_at_mount` (valeur du compteur de la machine du bon type) ; `usage_since_install` et `life_alert_sent_at` remis à zéro.
6. **Droits** : lecture avec la machine (`assets.view_asset`) ; compteurs créés ou modifiés avec `assets.change_asset` ; relevés saisis par qui peut modifier la machine **ou** exécuter des OT sur le site (technicien, chef d'équipe : `work.execute_own_workorder` / `execute_team_workorder`).
7. **Écrans** : fiche machine ou composant, onglet « Compteurs » : compteurs (valeur, dernier relevé, moyenne par jour), « Ajouter un compteur », « Saisir un relevé », historique des relevés ; sur une machine, « Durée de vie des composants » (usage / durée prévue, %, barre colorée, alerte). Widget « Composants en fin de vie » (responsable, méthodes). Import « Relevés de compteurs » dans Administration › Imports.
8. **Jeu** : compteur d'heures sur chaque machine et de cycles sur les presses, relevés hebdomadaires sur 18 mois cohérents avec 2 à 3 postes par jour ; usage de quelques composants au-delà de 90 % (alerte), d'autres entre 70 et 90 %.

## Review Focus

- **Relevé inférieur au précédent** (erreur de saisie) : refus clair ; remise à zéro explicite seulement → test tâche 1.
- **Composant qui a son propre compteur** : pas compté deux fois → test tâche 2.
- **Alerte une seule fois par montage**, puis de nouveau après remplacement → test tâche 2.
- **Composant réformé** : plus d'usage → test tâche 2.
- **Import d'une ligne invalide** (machine ou compteur inconnu, valeur décroissante) : ligne en erreur, les autres passent → test tâche 3.

---

### Task 1: Compteurs et relevés

**Files:** Create `assets/models/meters.py`, migration, `assets/services/meters.py`, `assets/tests/test_meters.py` ; Modify `assets/models/__init__.py`, `assets/apps.py` (audit de `Meter`), `assets/models/assets.py` (`usage_since_install` Decimal(14,1) défaut 0, `life_alert_pct` 1–100 nullable, `life_alert_sent_at`), `assets/models/mounting.py` (`meter_at_mount`, `meter_at_removal`, `usage`), `core/models/notifications.py` (`COMPONENT_LIFE`).

**Interfaces:** `Meter`, `MeterReading` ; `meters.save_meter(meter, *, actor)` ; `meters.add_reading(meter, *, value, read_at=None, is_reset=False, source="MANUAL", work_order=None, actor=None) -> MeterReading` (verrou du compteur ; met à jour `current_value`, `last_reading_at`, `avg_daily_usage` ; appelle `usage.apply_delta`) ; `meters.machine_meter(machine, life_unit) -> Meter | None`.

- [ ] Tests : `test_reading_accumulates_and_updates_the_meter` ; `test_lower_value_needs_a_reset` ; `test_reset_counts_the_new_value_as_delta` ; `test_reading_cannot_be_backdated_or_in_the_future` ; `test_average_daily_usage_over_90_days` ; `test_meter_code_unique_on_its_node`.

### Task 2: Usage des composants et règle 19

**Files:** Create `assets/services/usage.py`, `work/tests/test_rule_19_component_life.py` ; Modify `work/services/components.py` (remise à zéro et historique au remplacement).

**Interfaces:** `usage.apply_delta(meter, delta, *, at)` ; `usage.life_ratio(component) -> Decimal | None` ; `usage.alert_threshold(component) -> int`.

- [ ] Tests : `test_machine_hours_feed_component_usage` ; `test_unit_must_match` (composant en cycles non alimenté par les heures) ; `test_component_meter_takes_precedence` ; `test_decommissioned_component_stops_counting` ; `test_rule_19_alert_once_per_mounting` (90 % → une notification aux responsables et planificateurs ; relevé suivant : rien) ; `test_rule_19_threshold_from_component_then_organisation` ; `test_replacement_resets_usage_and_fills_the_history` (ligne déposée : `usage`, `meter_at_removal` ; nouvelle pose : `meter_at_mount` ; alerte de nouveau possible).

### Task 3: API et import

**Files:** Create `assets/api/meters.py`, `assets/importers/meter_readings.py`, `work/tests/test_meters_api.py` ; Modify `config/api_v1.py`, `assets/apps.py` (import), `assets/api/assets.py` (`usage_since_install`, `life_ratio`, `life_alert_pct` dans la fiche ; action `GET /assets/{id}/component-life/` : composants de l'arbre avec durée de vie), `schema.yml`.

**Interfaces:** `/meters/?asset=` (CRUD, SiteScoped par `asset__site_id`) ; `GET/POST /meters/{id}/readings/` ; import `meter_readings` (colonnes : machine ou composant (code), compteur (code), valeur, date, remise à zéro).

- [ ] Tests : `test_meter_crud_and_readings` ; `test_technician_records_a_reading_but_cannot_create_a_meter` ; `test_requester_cannot_record` ; `test_component_life_list` ; `test_import_meter_readings` (ligne valide, ligne en erreur).

### Task 4: Widget « Composants en fin de vie »

**Files:** Modify `analytics/widgets.py` (`component_life`, `kind` `asset`, modèles responsable maintenance et méthodes), `analytics/tests/test_dashboard.py` ; Create `work/tests/test_component_life_widget.py`.

- [ ] Tests : composants au-delà du seuil d'abord, triés par pourcentage ; filtre de site ; modèles par rôle.

### Task 5: Écrans

**Files:** Create `frontend/src/features/meters/{api.ts,MetersTab.tsx,MeterDialog.tsx,ReadingDialog.tsx,ComponentLifeSection.tsx,meters.test.tsx}` ; Modify `features/assets/AssetPage.tsx` (onglet « Compteurs »), `home/WidgetCard.tsx`, locales, `schema.ts`.

- [ ] Tests : l'onglet liste les compteurs et l'historique ; « Saisir un relevé » envoie `{value, read_at, is_reset}` et affiche l'erreur d'une valeur décroissante ; la durée de vie des composants affiche le pourcentage et l'alerte ; le demandeur ne voit pas « Saisir un relevé ».

### Task 6: Jeu, documentation, vérifications

**Files:** Create `assets/seed_meters.py`, `assets/tests/test_seed_meters.py` ; Modify registre des seeders (après `seed_certifications`), docs (E50, § 5.4 lot 15, 02, 03, 04, README, CLAUDE.md, graphe).

- [ ] Test : compteurs et relevés créés, un composant au moins au-delà de 90 %, deux passages identiques, aucun e-mail.
- [ ] Vérifications finales et essai de bout en bout.
