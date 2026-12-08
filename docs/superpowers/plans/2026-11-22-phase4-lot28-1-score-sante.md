# Lot 28.1 « Calcul du score, historique et API » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** score de santé 0–100 par machine, calculé par lot et à une date, instantanés quotidiens, API (machine, matrice), widget et historique du jeu.

**Architecture:** `monitoring/services/health.py` (`compute_many(machines, as_of=None) -> dict[machine_id, Health]`, requêtes groupées par clé de racine) ; modèle `AssetHealthSnapshot` ; tâche `monitoring.snapshot_health` ; vues `AssetHealthView`, `HealthMatrixView` ; widget `machine_health` ; jeu `monitoring/seed_health.py`.

**Tech Stack:** Django, DRF, Celery, pytest.

**Spec:** `docs/superpowers/specs/2026-11-22-lot28-sante-machines-design.md`.

## Global Constraints

- Poids : mesures 30, pannes 30, backlog 20, usure 20 ; composante absente → poids recalculés.
- Pannes = `analytics.services.scope.failures` sur 12 mois ; backlog = OT ouverts hors brouillons.
- Point « non relevé » au-delà de 30 jours.
- Bandes 0–39, 40–69, 70–100 ; instantané unique (machine, jour).
- Droit : `monitoring.view_measurementpoint` sur le site.
- Requêtes bornées (tests `django_assert_max_num_queries`).

## Review Focus

1. Panne en cours : comptée au backlog, pas aux pannes.
2. Point sans relevé depuis 40 jours : n'abaisse pas le score.
3. Machine sans point : poids recalculés, composante « mesures » absente.
4. Demandeur : pas d'accès à la santé ni à la matrice.
5. Deux calculs de la nuit le même jour : un seul instantané.

### Task 1: Modèle et calcul

**Files:** `monitoring/models.py` (`AssetHealthSnapshot` : `asset, day, score, components JSON, method_version, computed_at` ; unique `(asset, day)`), migration, `monitoring/services/health.py`
**Test:** `monitoring/tests/test_health.py`

- [ ] Tests (rouges) : `test_perfect_new_machine_scores_100`, `test_alarm_point_and_warning_point`, `test_stale_point_is_ignored_and_weights_renormalised`, `test_failures_use_the_kpi_definition_and_open_breakdown_counts_in_backlog`, `test_backlog_penalties`, `test_wear_mixes_age_and_component_life`, `test_as_of_date_uses_dated_data`, `test_bands`, `test_compute_many_query_count_is_bounded`.
- [ ] Implémenter ; verts.

### Task 2: Instantanés, API, widget

**Files:** `monitoring/tasks.py` (`snapshot_health`), réglages (beat 4:10), `monitoring/api.py` (`GET /assets/{id}/health/`, `GET /health/matrix/?site=`), `analytics/widgets_phase4.py` (`machine_health`) + registre + rôles + tests figés, `schema.yml`
**Test:** `monitoring/tests/test_health_api.py`, `analytics/tests/test_widgets_phase4.py`

- [ ] Tests (rouges) : `test_snapshot_once_per_day`, `test_asset_health_endpoint_with_history`, `test_matrix_counts_cells_and_lists_machines`, `test_requester_has_no_health`, `test_machine_health_widget`.
- [ ] Implémenter ; verts ; schéma ; types.

### Task 3: Historique du jeu

**Files:** `monitoring/seed_health.py` (+ enregistrement après le jeu de surveillance), test
- [ ] Test (rouge) `test_seed_health_twice` : 26 instantanés hebdomadaires par machine, rejouable.
- [ ] Implémenter ; essai à blanc sur la base de développement (répartition des bandes, PR-400 rouge ou ambre, CP-01 pas vert) ; ajuster si la matrice ne discrimine pas (décision consignée).
