# Lot 27.2 « Capteurs, préventif conditionnel, modèles et jeu » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** les capteurs envoient leurs relevés par clé d'API ; un plan préventif peut être déclenché par une alerte ; les modèles de machine portent des points de mesure ; le jeu de démonstration a des séries de mesures et une machine qui dérive.

**Architecture:** vue d'intégration dans `monitoring` (authentification par clé du lot 24.3) ; `PMTrigger` conditionnel dans `preventive`, inscrit comme crochet d'alerte auprès de `monitoring` ; extension de création depuis un modèle (`register_instantiation_extension`) ; jeu `monitoring/seed.py`.

**Tech Stack:** Django, DRF, React, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-22-lot27-mesures-alertes-design.md` (choix 9 à 11, 13).

## Global Constraints

- Clé de portée `iot.measurements` ; 500 relevés au plus par envoi ; capteur cherché dans l'organisation de la clé, points supprimés ignorés ; relevé déjà reçu (même point et même instant) → « déjà reçu ».
- `TriggerType.CONDITION` (champ élargi) : point de mesure et niveau (WARNING ou ALARM) ; ignoré par la génération de nuit, le prévisionnel et la fenêtre d'opportunité ; OT de type « Préventif conditionnel ».
- Jeu rejouable, séries écrites en masse (sans alertes), quelques alertes actuelles par le service.

## Review Focus

1. Clé d'une autre organisation avec le même `tag` : relevé inconnu.
2. Plan conditionnel avec un OT ouvert : aucune nouvelle génération.
3. Génération de nuit avec un plan conditionnel actif : aucune erreur.
4. Machine créée depuis un modèle : ses points avec les seuils du modèle.
5. `seed_demo` deux fois : aucune donnée en plus.

---

### Task 1: API des capteurs

**Files:** `apps/core/models/integrations.py` (portée `iot.measurements` « Relevés des capteurs »), `apps/monitoring/api.py` (`IotMeasurementsView`), `config/api_v1.py`, réglages (débit), front : libellé de la portée dans l'écran des clés
**Test:** `apps/monitoring/tests/test_iot.py`

- [ ] Tests (rouges) : `test_iot_batch_creates_and_reports_each_row`, `test_iot_replay_is_already_received`, `test_iot_unknown_tag_and_other_organisation`, `test_iot_needs_scope`, `test_iot_alarm_creates_request_in_the_key_creators_name`, `test_iot_batch_limit`.
- [ ] Implémenter ; verts.

### Task 2: Préventif conditionnel

**Files:** `apps/preventive/models.py` (+ migration), `services/{plans,generation,forecast,opportunity,schedule}.py`, `api` des plans, `apps.py` (crochet), front formulaire des déclencheurs
**Test:** `apps/preventive/tests/test_condition_trigger.py`, front `preventive/condition-trigger.test.tsx`

- [ ] Tests (rouges) : `test_condition_trigger_needs_point_and_level`, `test_alarm_generates_a_condition_order_once`, `test_warning_level_plan_starts_on_warning`, `test_nightly_generation_forecast_and_opportunity_ignore_condition`, front : choisir « Condition », un point et un niveau.
- [ ] Implémenter ; verts.

### Task 3: Points de mesure des modèles

**Files:** `apps/monitoring/models.py` (`TemplateMeasurementPoint`), services et API (`/machine-templates/{id}/measurement-points/`), extension d'instanciation et de nouvelle version, front : section « Points de mesure » de la fiche modèle
**Test:** `apps/monitoring/tests/test_templates.py`, front `machine-templates/measurement-points.test.tsx`

- [ ] Tests (rouges) : `test_template_points_copied_on_instantiation`, `test_template_points_copied_to_new_version`, front : ajouter un point au modèle.
- [ ] Implémenter ; verts.

### Task 4: Jeu et livraison du lot

**Files:** `apps/monitoring/seed.py` (+ enregistrement), test de jeu, README, `00-synthese` (E82), `01`, `02`, `03`, `04`, CLAUDE.md
- [ ] Test (rouge) `test_seed_monitoring_twice` ; jeu ; `seed_demo` ×2.
- [ ] Documentation ; vérification complète (pytest, Vitest, statiques, build, migrate, essai à blanc).
