# Lot 27.1 « Points de mesure, relevés et alertes » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** points de mesure par machine avec seuils, relevés (saisie, tournée, CSV), courbes, alertes uniques par point avec DI automatique en alarme, écrans et widget.

**Architecture:** nouvelle app `monitoring` (modèles, `services/points.py`, `services/measurements.py`, `services/alerts.py`, `api.py`) ; registre de crochets `alerts.register_hook(fn)` appelé à l'ouverture ou à l'aggravation d'une alerte (le préventif conditionnel s'y inscrira en 27.2) ; front `features/monitoring/` (onglet de la fiche machine, page « Surveillance », widget).

**Tech Stack:** Django 5, DRF, PostgreSQL (`date_trunc`, BRIN), React, TanStack Query, Recharts, Vitest + MSW.

**Spec:** `docs/superpowers/specs/2026-11-22-lot27-mesures-alertes-design.md` (choix 1 à 8, 12).

## Global Constraints

- Seuils : `alarm_low ≤ warning_low ≤ warning_high ≤ alarm_high`, chacun facultatif ; état : ALARM si hors [alarm_low, alarm_high], sinon WARNING si hors [warning_low, warning_high], sinon NORMAL.
- Relevé dans le futur (> 5 min) refusé ; fenêtre d'alerte : relevé de moins de 24 h.
- Une seule alerte non close par point (contrainte partielle `monitoring_alert_one_open_per_point`).
- Courbes : 500 points au plus, agrégat heure (≤ 2 j), jour (≤ 180 j), semaine au-delà.
- Chaque nouvelle valeur d'énumération : choix des sérialiseurs, types régénérés, libellés FR/EN.
- Tests d'écran écrits **avant** les écrans.

## Review Focus

1. Import de 100 jours d'historique avec une alarme au milieu : aucune alerte, dernier état = dernière valeur.
2. Deux relevés en alarme presque simultanés : une seule alerte, une seule DI.
3. Alerte « alerte » puis relevé en « alarme » : même alerte aggravée, DI créée à ce moment.
4. Relevé plus ancien que la dernière valeur : la dernière valeur ne recule pas.
5. Technicien d'un autre site : ni points, ni relevés, ni alertes visibles.

---

### Task 1: App, modèles, droits

**Files:** `backend/apps/monitoring/{__init__,apps,models}.py`, migration `monitoring/0001_initial`, `config/settings/base.py` (INSTALLED_APPS, ENUM overrides), `apps/core/system_roles.py` (MANAGED_APPS + rôles), `apps/work/models/requests.py` (`RequestSource.SENSOR` « Surveillance ») + migration work
**Test:** `backend/apps/monitoring/tests/test_models.py`

**Interfaces:**
- `MeasurementPoint(BaseModel, SoftDeleteModel)` : `organisation, site, asset, code, name, measure_type (LookupValue « measure_type »), unit (UnitOfMeasure, null), warning_low, warning_high, alarm_low, alarm_high (Decimal 14,4 null), alarm_action (ALERT, ALERT_AND_WR), external_tag (blank), last_value, last_status (NORMAL, WARNING, ALARM, blank), last_measured_at, is_active` ; uniques partielles (asset, code) et (organisation, external_tag non vide) parmi les vivants.
- `Measurement` : `id BigAutoField, point, value (14,4), measured_at, source (MANUAL, ROUND, CSV, API), status, recorded_by (null), created_at` ; unique (point, measured_at) ; BRIN `measured_at`.
- `MeasurementAlert(BaseModel)` : `organisation, site, point, level (WARNING, ALARM), status (OPEN, ACKNOWLEDGED, CLOSED), raised_at, raised_value, peak_value, last_value, cleared_at, work_request (null), request_note, acknowledged_by/at, closed_by/at, close_comment` ; unique partielle (point) si statut ≠ CLOSED.
- Droits : technicien et chef d'équipe `view_measurementpoint`, `view_measurement`, `add_measurement`, `view_measurementalert` ; responsable maintenance, méthodes, administrateur : tout ; Direction et HSE : lecture.

- [ ] Tests (rouges) : `test_point_code_unique_per_machine`, `test_external_tag_unique_in_organisation`, `test_one_open_alert_per_point`, `test_measurement_unique_per_instant`, `test_roles_receive_monitoring_permissions`.
- [ ] Implémenter ; verts ; `makemigrations --check`.

### Task 2: Services

**Files:** `backend/apps/monitoring/services/{points,measurements,alerts}.py`
**Test:** `backend/apps/monitoring/tests/test_measurements.py`, `test_alerts.py`

**Interfaces:**
- `points.save_point(point, *, user) -> MeasurementPoint` (seuils ordonnés, unicités, site = celui de la machine) ; `points.status_for(point, value) -> str`.
- `measurements.record(point, value, *, user, measured_at=None, source="MANUAL") -> Measurement` ; `record_round(user, rows: list[{point, value}]) -> list[Measurement]` (tout ou rien) ; `import_csv(site, content, *, user) -> {created, skipped, errors}` ; `series(point, start, end) -> {bucket, points: [{at, avg, min, max}], alarms: [...]}`.
- `alerts.raise_or_update(point, measurement, *, requester) -> MeasurementAlert | None` ; `acknowledge(alert, *, user)`, `close(alert, *, user, comment)` ; `register_hook(fn: Callable[[MeasurementAlert, str], None])` (appelé avec le niveau atteint, à l'ouverture et à l'aggravation).

- [ ] Tests (rouges) : `test_status_from_thresholds` (bornes incluses), `test_future_measurement_refused`, `test_history_import_opens_no_alert_and_keeps_latest_value`, `test_older_measurement_does_not_move_last_value`, `test_warning_then_alarm_escalates_the_same_alert_and_creates_one_request`, `test_concurrent_alarms_share_one_alert` (deux `record` successifs, contrainte vérifiée par `IntegrityError` rattrapée), `test_request_only_with_alert_and_wr_and_a_requester_allowed`, `test_return_to_normal_is_noted_not_closed`, `test_acknowledge_then_close_with_comment`, `test_round_is_all_or_nothing`, `test_csv_reports_bad_lines`, `test_series_aggregates_and_caps_points`, `test_hook_called_on_open_and_escalation`.
- [ ] Implémenter ; verts.

### Task 3: API et widget

**Files:** `backend/apps/monitoring/api.py`, `config/api_v1.py`, `apps/analytics/widgets_phase4.py` + registre et `ROLE_DEFAULTS` (+ mise à jour des tests qui figent les listes par rôle), `apps/analytics/api/dashboard.py` (type d'élément `measurement_alert`), `schema.yml`
**Test:** `backend/apps/monitoring/tests/test_api.py`, `backend/apps/analytics/tests/test_widgets_phase4.py`

**Interfaces:**
- `/measurement-points/` (CRUD, filtres `asset`, `site`, `location`, `status`) ; `GET /measurement-points/{id}/series/?from=&to=` ; `GET/POST /measurement-points/{id}/measurements/` ; `POST /measurements/round/` `{site, rows: [{point, value}]}` ; `POST /measurements/import/` (multipart `site`, `file`) ; `/measurement-alerts/` (liste, filtres `status`, `site`, `asset`) + `POST …/{id}/acknowledge/`, `…/{id}/close/` `{comment}`.
- Widget `open_alerts` « Alertes ouvertes » (alarme d'abord) : responsable maintenance, méthodes, chef d'équipe.

- [ ] Tests (rouges) : `test_points_are_site_scoped`, `test_technician_records_but_cannot_edit_points`, `test_series_endpoint`, `test_round_endpoint`, `test_import_endpoint`, `test_alert_workflow_endpoints`, `test_open_alerts_widget`.
- [ ] Implémenter ; verts ; schéma sans avertissement ; types régénérés.

### Task 4: Écrans

**Files:** `frontend/src/features/monitoring/{api.ts, MonitoringTab.tsx, PointDialog.tsx, SeriesChart.tsx, ReadingForm.tsx, MonitoringPage.tsx, AlertsTab.tsx, RoundTab.tsx, ImportTab.tsx}`, `features/assets/AssetPage.tsx` (onglet « Surveillance »), `router.tsx` (`/monitoring`), `Sidebar.tsx`, `home/WidgetCard.tsx`, locales
**Test:** `frontend/src/features/monitoring/{monitoring-tab,monitoring-page}.test.tsx`, `home/home-4.test.tsx` — **écrits et vus rouges avant les écrans**

- [ ] Tests (rouges) : onglet : points avec dernière valeur et état coloré, « Saisir un relevé » envoie la valeur, « Nouveau point » refuse des seuils mal ordonnés, la courbe reçoit la série ; page : alertes ouvertes (Acquitter, Clore avec commentaire), tournée (une valeur par ligne, envoi unique), import CSV (rapport des lignes) ; accueil : la carte « Alertes ouvertes » mène à la page.
- [ ] Implémenter ; verts ; `tsc`, `eslint`, `prettier`.
