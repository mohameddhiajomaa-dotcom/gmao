# Lot 26.1 « API mobile : instantané, synchronisation, photos » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** le téléphone du technicien reçoit ses données (`GET /mobile/bootstrap/`) et renvoie ses saisies hors-ligne par lots idempotents (`POST /mobile/sync/`, `POST /mobile/photos/`), datées de l'heure de saisie, avec conflits et refus détaillés.

**Architecture:** app `work` : modèle `SyncOperation` (résultat gardé par utilisateur et clé), service `mobile_sync` (un gestionnaire par type d'opération, un point de sauvegarde par opération, mise en attente des suivantes d'un même OT ou d'une même DI), service `mobile_bootstrap` (instantané complet), service `mobile_photos`. Heure de saisie : `apps.common.clock` (variable de contexte) lue par les services qui datent une saisie.

**Tech Stack:** Django 5, DRF, drf-spectacular, pytest.

**Spec:** `docs/superpowers/specs/2026-11-22-lot26-pwa-hors-ligne-livraison-3-design.md` (choix 1 à 9, 15).

## Global Constraints

- Commandes : `docker compose run --rm -e RUN_MIGRATIONS=0 backend <commande>` ; tests : `sh -c 'export DATABASE_URL=$(echo "$DATABASE_URL" | sed "s#/gmao\$#/postgres#"); pytest …'`.
- Aucun commit Git.
- Statuts renvoyés : `APPLIED`, `CONFLICT`, `REJECTED`, `HELD` ; seuls les trois premiers sont gardés.
- Heure de saisie dans le futur → heure du serveur ; plus de 7 jours → `REJECTED` code `too_old`.
- Lots de 50 opérations au plus (400 au-delà).
- Aucun montant dans l'instantané.
- Schéma : `python manage.py spectacular --file schema.yml --validate --fail-on-warn` sans avertissement.

## Review Focus

1. Le même lot renvoyé deux fois (ou deux requêtes simultanées avec la même clé) : aucun second effet, même réponse.
2. Une opération refusée au milieu du lot n'annule pas les précédentes et met en attente les suivantes du même OT, pas celles des autres OT.
3. Chronomètre arrêté hors-ligne : les heures sont la durée réelle entre les deux saisies, pas l'heure de synchro.
4. Clôture envoyée après un démarrage fait sur le même téléphone : aucun faux conflit.
5. Clé d'un autre utilisateur : traitée comme une clé neuve pour celui-ci, jamais le résultat de l'autre.

---

### Task 1: Heure de saisie (`clock`)

**Files:**
- Create: `backend/apps/common/clock.py`
- Modify: `backend/apps/work/services/labor.py` (`start_timer`, `stop_timer`), `tasks.py` (`record_result`), `safety.py` (`complete_loto_step`), `orders.py` (`on_in_progress`, `on_completed`), `closure.py` (`sign`), `requests.py` (`create_request`)
- Test: `backend/apps/work/tests/test_mobile_clock.py`

**Interfaces:**
- Produces: `clock.now() -> datetime` (heure imposée sinon `timezone.now()`), `clock.at(moment)` (gestionnaire de contexte, emboîtable).

- [ ] **Step 1: tests (rouges)** :
  - `test_clock_defaults_to_now_and_restores` : hors contexte ≈ `timezone.now()` ; dans `clock.at(t)` → `t` ; après → heure courante.
  - `test_timer_hours_follow_the_entry_times` : OT en cours ; `with clock.at(t0): start_timer` ; `with clock.at(t0 + 2 h 30): stop_timer` → `started_at == t0`, `hours == Decimal("2.50")`.
  - `test_task_result_and_loto_step_are_dated_at_entry` : `done_at == t`.
  - `test_start_and_completion_dates_follow_the_entry` : transition vers « En cours » dans `clock.at(t1)` → `actual_start == t1` ; « Terminé » dans `clock.at(t2)` → `actual_end == t2`.
  - `test_request_and_signature_are_dated_at_entry` : `requested_at == t` ; `signed_at == t`.
  - `test_locked_week_checks_the_entry_time` : feuille de la semaine de `t` soumise → `start_timer` dans `clock.at(t)` refusé.
- [ ] **Step 2:** lancer `pytest apps/work/tests/test_mobile_clock.py` → FAIL (module absent).
- [ ] **Step 3:** `clock.py` avec `contextvars.ContextVar` ; remplacer `timezone.now()` par `clock.now()` aux seuls endroits listés (y compris `_check_week` de `start_timer`, date du code de la DI).
- [ ] **Step 4:** tests verts, puis `pytest apps/work` vert.

### Task 2: Modèles et types

**Files:**
- Create: `backend/apps/work/models/mobile.py` ; migrations `work/0026_lot26_mobile`, `core/0034_lot26_photo_kinds`
- Modify: `backend/apps/work/models/__init__.py`, `models/requests.py` (`RequestSource.MOBILE` « Application terrain »), `core/models/documents.py` (`PHOTO_BEFORE` « Photo avant », `PHOTO_AFTER` « Photo après »), `work/services/requests.py` (`create_request(..., pk=None)`)
- Test: dans `test_mobile_sync.py` (task 3)

**Interfaces:**
- Produces: `SyncStatus` (`APPLIED`, `CONFLICT`, `REJECTED`) ; `SyncOperation(organisation, user, key: UUID, kind: str, entity: UUID|None, status, result: JSON, message: str, errors: JSON, detail: JSON, client_at, created_at)` ; contrainte unique `(user, key)` nommée `work_syncop_user_key_uniq` ; index `(created_at)`.
- `create_request(..., pk=None)` : `pk` imposé (UUID venu du téléphone) ; un `pk` déjà pris → `ValidationError({"id": …})`.

- [ ] **Step 1:** modèles, choix, migrations (`makemigrations work core`), `pk` de `create_request`.
- [ ] **Step 2:** `python manage.py makemigrations --check` → aucun changement.

### Task 3: Moteur de synchronisation

**Files:**
- Create: `backend/apps/work/services/mobile_sync.py`
- Test: `backend/apps/work/tests/test_mobile_sync.py`

**Interfaces:**
- Produces: `apply_batch(user, operations: list[dict]) -> list[dict]` ; chaque opération `{key: UUID, kind: str, at: datetime, payload: dict}` ; chaque résultat `{key, status, entity, message, errors, detail, result}`.
- `KINDS = ("work_order.start", "work_order.complete", "timer.start", "timer.stop", "loto.complete", "task.result", "part.issue", "closure.save", "closure.sign", "request.create")`.
- Flux (`entity`) : l'OT pour toutes les opérations d'OT (`payload.work_order`) ; la DI (`payload.id`) pour `request.create`.
- Charges utiles :
  - `work_order.start|complete` : `{work_order}` ; `timer.start|stop` : `{work_order}` ; `loto.complete` : `{work_order, step}` ;
  - `task.result` : `{work_order, task, result, measured_value, comment, original: {result, measured_value, comment}, force}` ;
  - `part.issue` : `{work_order, part?: id existant, new_part?: uuid, item?, warehouse?, quantity, allow_partial}` ;
  - `closure.save` : `{work_order, fields: {…champs de ClosureSerializer…}, original: {…mêmes champs…}, force}` ;
  - `closure.sign` : `{work_order, name, image}` (PNG en base64, `SignatureImageField`) ;
  - `request.create` : `{id, asset, title, description, urgency, production_stopped, symptom?}`.

Règles :
- Clé déjà connue pour cet utilisateur → résultat gardé, rien d'exécuté. Insertion concurrente (`IntegrityError`) → relire le résultat gardé.
- Flux déjà bloqué dans ce lot → `HELD` (non gardé).
- Chaque opération : `transaction.atomic()` (point de sauvegarde), `clock.at(min(at, maintenant))` ; `at` < maintenant − 7 jours → `REJECTED too_old`.
- OT : visible seulement dans l'organisation et avec `work.view_workorder` sur son site, sinon `REJECTED not_found` « OT inconnu » ; puis les contrôles des écrans : `can_execute` (chronomètre, tâche, sortie de pièce ou `inventory.issue_stock`), `can_change or can_execute` (consignation, clôture, signature), `has_wo_perm` de la transition (via `apply_transition`).
- Démarrer/Terminer : OT déjà dans l'état visé → `APPLIED` avec `result.already = true` ; sinon la première transition active de l'état actuel vers un statut de base `IN_PROGRESS` (resp. `COMPLETED`) dont l'utilisateur a la permission ; aucune → `REJECTED invalid_transition`.
- Champs (tâche, clôture) : conflit si la valeur actuelle ≠ `original` et ≠ la nouvelle, sauf `force` ; `detail = {"fields": [{"field", "label", "mine", "server"}]}`. La clôture passe `expected_version = version actuelle` à `save_closure`.
- Pièce : disponible du magasin < quantité et pas `allow_partial` → `CONFLICT` code `stock_short`, `detail = {"available", "requested"}` ; ligne `new_part` créée par `save_part` avant la sortie (id imposé). Article sérialisé → `REJECTED serialized_online`.
- Exceptions → statut : `BusinessRuleError` → `REJECTED` (son code et message) ; `ValidationError` Django ou DRF → `REJECTED validation` avec `errors` ; `PermissionDenied` → `REJECTED forbidden` ; objet introuvable → `REJECTED not_found`.

- [ ] **Step 1: tests (rouges)** :
  - `test_a_batch_replayed_has_no_second_effect` : start + timer.start + timer.stop + task.result ; `apply_batch` deux fois → un seul `TimeEntry`, mêmes résultats ; `SyncOperation.objects.count() == 4`.
  - `test_another_users_key_is_a_new_operation` : même clé envoyée par un autre utilisateur (sans droit sur l'OT) → `REJECTED not_found`, pas le résultat du premier.
  - `test_a_rejected_operation_holds_the_rest_of_its_work_order_only` : OT A : complete (refusé : chronomètre en cours) puis task.result → `REJECTED`, `HELD` ; OT B : timer.start → `APPLIED` ; le `HELD` n'est pas gardé.
  - `test_offline_timer_hours_are_the_entry_duration` : start à t0, stop à t0+1 h 45 envoyés 3 h plus tard → `hours == 1.75`.
  - `test_entries_older_than_seven_days_are_rejected` ; `test_future_entry_time_is_brought_back_to_now`.
  - `test_closure_after_my_own_start_is_not_a_conflict` : start puis closure.save avec `original` = valeurs de l'instantané → `APPLIED`.
  - `test_closure_changed_on_the_server_is_a_field_conflict` : rapport modifié au bureau → `CONFLICT`, `detail.fields[0] == {"field": "completion_report", "label": …, "mine": "…", "server": "…"}` ; renvoyé avec `force` → `APPLIED`.
  - `test_task_result_conflict_and_same_value_is_not_a_conflict`.
  - `test_short_stock_is_a_conflict_then_partial_issue` : disponible 2, demandé 5 → `CONFLICT stock_short {available: "2.000", requested: "5.000"}` ; `allow_partial` → `APPLIED`, sortie de 2 et rupture enregistrée.
  - `test_part_added_on_site_is_created_then_issued` (`new_part` → ligne créée avec cet id).
  - `test_start_requires_lockout_and_offline_lockout_unblocks_it` : OT avec consignation ; start seul → `REJECTED conditions_missing` ; loto.complete puis start → `APPLIED`, `actual_start == at` du start.
  - `test_start_already_started_is_applied_without_effect`.
  - `test_request_created_offline_keeps_its_id_and_time` : source `MOBILE`, `requested_at == at`.
  - `test_sign_after_complete_in_same_batch`.
  - `test_unknown_work_order_and_missing_right_are_rejected`.
- [ ] **Step 2:** `pytest apps/work/tests/test_mobile_sync.py` → FAIL.
- [ ] **Step 3:** implémenter `mobile_sync.py` (registre `HANDLERS: dict[str, Callable[[user, payload], dict]]`, `_run(user, op, blocked)`).
- [ ] **Step 4:** tests verts.

### Task 4: Instantané

**Files:**
- Create: `backend/apps/work/services/mobile_bootstrap.py`
- Test: `backend/apps/work/tests/test_mobile_bootstrap.py`

**Interfaces:**
- Produces: `snapshot(user) -> dict` :
  - `generated_at` ; `profile {user_id, full_name, employee_id, site_ids}` ;
  - `work_orders` : mes OT (chef d'intervention, affecté, ou mon chronomètre en cours ; états `APPROVED`, `PLANNED`, `WAITING_PARTS`, `IN_PROGRESS`, `COMPLETED` ; début prévu ≤ fin de J+7, sans date, ou en cours ; 100 au plus, triés par début prévu puis priorité). Chacun : `id, code, title, description, priority, work_type, base_state, status_label, site_id, asset {id, code, name, asset_class_id} | null, place, planned_start, planned_end, due_date, actual_start, actual_end, requires_loto, permit_ok, can_execute, can_start, can_complete, my_timer_started_at, loto_steps [{id, phase, sequence, isolation_point, instruction, done_at}], tasks [{id, sequence, description, result_type, unit, expected_min, expected_max, result, measured_value, comment, done_at}], parts [{id, item_id, item_code, item_name, unit, stocked, serialized, warehouse_id, quantity_planned, quantity_used, available}], closure {failure_class, failure_problem, failure_cause, failure_remedy, failure_to_classify, failure_observed, completion_report, signed_at, signed_by_name}, is_corrective` ;
  - `machines` : machines actives de mes sites `{id, code, name, site_id, asset_class_id, place}` ;
  - `items` : articles stockés présents dans les magasins de mes sites `{id, code, name, unit, serialized, warehouses [{id, code, name, site_id, available}]}` ;
  - `failure_codes` actifs `{id, level, code, label, parent_id, asset_class_ids}` ; `symptoms` `{id, label}`.
- `can_start` / `can_complete` : une transition existe et l'utilisateur en a la permission (même recherche que la task 3, sans conditions).

- [ ] **Step 1: tests (rouges)** :
  - `test_snapshot_lists_my_open_work_orders_only` (affecté, chef, chronomètre ; pas ceux des autres, pas les clos, pas au-delà de J+7).
  - `test_snapshot_work_order_carries_tasks_parts_lockout_and_closure`.
  - `test_snapshot_has_no_amount` : aucune clé contenant `cost`, `rate`, `price`, `amount` dans tout l'instantané (parcours récursif).
  - `test_snapshot_machines_and_items_are_limited_to_my_sites`.
  - `test_snapshot_query_count_is_bounded` (`django_assert_max_num_queries(40)` avec 10 OT).
- [ ] **Step 2:** FAIL ; **Step 3:** implémenter ; **Step 4:** verts.

### Task 5: Photos, API, purge, schéma

**Files:**
- Create: `backend/apps/work/services/mobile_photos.py`, `backend/apps/work/api/mobile.py`
- Modify: `backend/config/api_v1.py` (chemins explicites `mobile/bootstrap/`, `mobile/sync/`, `mobile/photos/` avant le routeur), `backend/apps/work/tasks.py` (`work.purge_sync_operations`), `config/settings` (beat 3:40), `backend/schema.yml`
- Test: `backend/apps/work/tests/test_mobile_api.py`

**Interfaces:**
- `upload_photo(user, *, key, target: "work_order"|"work_request", target_id, phase: "BEFORE"|"AFTER"|None, file, at) -> dict` : clé gardée comme `SyncOperation(kind="photo.upload")` ; rejouée → même document ; OT : `can_change or can_execute`, type `PHOTO_BEFORE`/`PHOTO_AFTER` ; DI : son demandeur ou `work.change_workrequest`, type `PHOTO` ; titre « Photo avant — OT-… » etc.
- `POST /api/v1/mobile/sync/` `{operations: [...]}` (1 à 50) → 200 `{results: [...]}` ; `GET /api/v1/mobile/bootstrap/` → 200 ; `POST /api/v1/mobile/photos/` multipart → 201 (200 si rejouée) `{key, status, document}` ; non connecté → 401.
- Sérialiseurs nommés `Mobile…` (types du front) ; `purge(days=30)`.

- [ ] **Step 1: tests (rouges)** : `test_sync_endpoint_returns_one_result_per_operation`, `test_sync_refuses_more_than_fifty`, `test_bootstrap_endpoint_requires_login`, `test_photo_upload_is_idempotent_and_typed_before_after`, `test_photo_of_a_request_created_offline`, `test_purge_removes_operations_older_than_30_days`.
- [ ] **Step 2:** FAIL ; **Step 3:** implémenter ; **Step 4:** verts ; schéma régénéré sans avertissement ; `ruff check` et `ruff format --check` propres.
