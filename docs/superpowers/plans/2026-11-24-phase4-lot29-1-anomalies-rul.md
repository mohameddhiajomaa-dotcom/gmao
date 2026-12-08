# Lot 29.1 « Anomalies et durée de vie résiduelle » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** détection d'anomalies (Isolation Forest) et durée de vie résiduelle par point de mesure, calculées chaque nuit, affichées dans l'onglet Santé de la fiche machine, widget « Prédictif ».

**Architecture:** `monitoring/services/predictive.py` (pandas et scikit-learn importés dans les fonctions) : `daily_frame`, `detect_anomalies`, `estimate_rul`, `run_point`, `run_machines`, `machine_predictions` ; modèles `MlModel`, `Prediction` ; tâche `monitoring.run_predictions` (4 h 30) ; vues `AssetPredictionsView`, `RefreshPredictionsView`, `MlModelListView` ; widget `predictive` ; jeu `monitoring/seed_predictive.py` ; front `features/predictive/`.

**Tech Stack:** Django, DRF, Celery, pandas 3.1, scikit-learn 1.9, numpy, pytest ; React, TanStack Query, Recharts, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-24-lot29-predictif-weibull-design.md` (choix 1 à 9, 18).

## Global Constraints

- Jours au fuseau de l'organisation ; variables : moyenne et écart-type du jour.
- Isolation Forest : 200 arbres, `contamination=0.02`, `random_state=29` ; entraînement sur les jours de plus de 30 jours (180 au plus), 30 jours au moins ; notation des 60 derniers jours ; point en anomalie si ≥ 3 des 7 derniers jours relevés sont anormaux.
- RUL : 21 derniers jours, 10 jours relevés au moins ; linéaire ou exponentielle (R² sur les valeurs d'origine) ; R² < 0,5 → stable ; > 365 j → stable ; intervalle pente ± 1,96 erreur type, au plus tôt ≥ 0, au plus tard `null` = « au-delà d'un an ».
- États RUL : `ESTIMATED`, `REACHED`, `STABLE`, `NO_THRESHOLD`, `INSUFFICIENT_DATA` ; anomalie : `NORMAL`, `ANOMALY`, `INSUFFICIENT_DATA`.
- Droits : lecture `monitoring.view_measurementpoint` sur le site (404 sinon) ; recalcul `monitoring.change_measurementpoint`.
- Le score de santé ne change pas.
- Ne pas tester des scores exacts d'Isolation Forest (dépendent de la version) : tester les comportements.

## Review Focus

1. Point sans aucun relevé ou relevé une seule fois : états « données insuffisantes », pas d'erreur ni de NaN dans la réponse JSON.
2. Valeurs constantes (écart-type nul, pente nulle) : pas de division par zéro ; RUL « stable ».
3. Exponentielle avec une moyenne nulle ou négative : non tentée.
4. Deux passages le même jour : mêmes lignes `Prediction` (réécrites), version du modèle + 1.
5. Point d'un composant : compté pour sa machine (résumé, widget).

### Task 1: Dépendances, modèles et calcul

**Files:** `pyproject.toml`, `uv.lock` (pandas, scikit-learn — fait au lancement), `monitoring/models.py` (`MlModel` : `organisation, point, asset, model_type ISOLATION_FOREST|RUL, version, features JSON, params JSON, metrics JSON, artifact_path (vide), trained_at, is_active` ; unique `(point, model_type)` ; `Prediction` : `model, point, asset, day, computed_at, value_mean, anomaly_score, is_anomaly, rul_days, rul_low, rul_high, details JSON` ; unique `(model, day)`), migration `monitoring 0004`, `monitoring/services/predictive.py`
**Test:** `monitoring/tests/test_predictive.py`

- [ ] Tests (rouges) : `test_daily_frame_groups_by_local_day`, `test_drift_is_flagged_and_flat_series_is_not`, `test_isolated_anomalous_day_does_not_flag_the_point`, `test_less_than_30_training_days_is_insufficient`, `test_rul_linear_trend_reaches_alarm` (pente 1/jour, seuil à 20 au-dessus → ≈ 20 j, intervalle autour), `test_rul_exponential_kept_only_on_positive_values`, `test_rul_latest_bound_beyond_a_year_is_null`, `test_rul_reached_when_last_value_in_alarm`, `test_rul_stable_when_flat_or_moving_away`, `test_rul_without_alarm_threshold`, `test_constant_values_do_not_crash`, `test_run_point_twice_same_day_rewrites_predictions`, `test_machine_predictions_include_component_points`.
- [ ] Implémenter ; verts.

### Task 2: Tâche, API, widget

**Files:** `monitoring/tasks.py` (`run_predictions`), `config/settings/base.py` (beat 4:30), `monitoring/api.py` (`GET /assets/{id}/predictions/` → `{computed_at, summary: {anomalous_points, points, shortest_rul: {point, code, days, low, high} | null}, points: [{point: {id, code, name, unit, alarm_low, alarm_high, asset_code}, anomaly: {status, since, score, threshold, train_from, train_to, train_days}, rul: {status, days, low, high, threshold, model, r2}, series: [{day, mean, score, is_anomaly}], projection: [{day, value}]}]}` ; `POST /assets/{id}/predictions/refresh/` ; `GET /ml/models/?asset=&site=`), `monitoring/urls`, `analytics/widgets_phase4.py` (`predictive`) + registre + rôles `maintenance_manager`, `planner` + tests figés, `schema.yml`, `frontend/src/lib/api/schema.d.ts`
**Test:** `monitoring/tests/test_predictions_api.py`, `analytics/tests/test_widgets_phase4.py`

- [ ] Tests (rouges) : `test_asset_predictions_endpoint`, `test_predictions_of_a_component_are_its_machine`, `test_requester_has_no_predictions`, `test_refresh_needs_change_right_and_recomputes`, `test_ml_models_list_filters`, `test_run_predictions_task_counts_points`, `test_predictive_widget_lists_anomalies_and_short_rul`.
- [ ] Implémenter ; verts ; schéma ; types.

### Task 3: Jeu

**Files:** `monitoring/seed_predictive.py` (repère `demo_predictive` ; CP-01 TEMP-1 : 30 derniers jours réécrits de 86 à 97 °C, état recalculé, `last_*` du point ; pas d'alerte créée ; puis `run_machines` de l'organisation), enregistrement après le jeu de santé, test
- [ ] Test (rouge) `test_seed_predictive_twice` : dérive appliquée une fois, prédictions présentes, rejouable.
- [ ] Implémenter ; essai à blanc sur la base de développement : CP-01 RUL « estimée » ≈ 3 semaines, PR-400 VIB-1 « seuil atteint » et en anomalie, nombre de points sains signalés ; ajuster et consigner.

### Task 4: Section « Prédictif » de l'onglet Santé

**Files:** `frontend/src/features/predictive/api.ts` (`AssetPredictions`, `useAssetPredictions(assetId, enabled)`, `useRefreshPredictions(assetId)`), `PredictiveSection.tsx` (résumé, tableau, graphique du point choisi), `features/health/HealthTab.tsx` (section sous la tendance), `locales/{fr,en}/common.json`, libellé du widget
**Test:** `frontend/src/features/predictive/predictive-section.test.tsx`

- [ ] Tests (rouges) : `summarises anomalies and the shortest residual life`, `lists each point with its states` (anomalie depuis le …, « ≈ 18 j (12 – 27 j) », « au-delà d'un an », « Seuil d'alarme atteint », « Données insuffisantes »), `draws the chosen point with anomalous days and the projection`, `offers Recalculer only with the right`, `says when nothing has been computed yet`.
- [ ] Implémenter ; verts ; tsc, eslint, prettier.
