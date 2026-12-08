# Bloc 6.2 « Déplacements contrôlés et onglet Gamme » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (exécution native, choix de l'utilisateur). Étapes en cases à cocher.

**Goal:** aucun déplacement du planning ne fausse la méthode. Un préventif sorti de sa semaine d'échéance, ou un OT passé d'une équipe à une autre, ouvre une fiche de confirmation (motif obligatoire hors semaine), et le déplacement est tracé. L'onglet « Gamme de maintenance » devient un tableau à colonnes (échéancier, gamme, actions, pièces, métiers, outillage, marge avant).

**Architecture:**
- `planning.move_checks` calcule les contrôles, et `planning.schedule(confirm_reason=…, confirmed=…)` lève `ScheduleConfirmationRequired`, que l'API traduit en 409.
- Le modèle immuable `WorkOrderScheduleChange` trace les déplacements confirmés.
- Côté écran, `useAssign` intercepte le 409 et ouvre `MoveConfirmDialog`, puis renvoie la demande avec la confirmation, en chaînant la règle 13.
- Le sélecteur `machine_maintenance` ajoute `parts`.

**Tech Stack:** Django 5/DRF, pytest ; React/TS, TanStack Query, Vitest + MSW.

**Spec:** `docs/superpowers/specs/2026-11-18-bloc6-2-planning-filtres-design.md` (§ A, B, choix 1 à 4).

## Global Constraints

- Interface en français avec i18n FR/EN ; code en anglais ; aucun commit Git.
- Commandes backend : `docker compose run --rm -e RUN_MIGRATIONS=0 backend <commande>` ; schéma : `python manage.py spectacular --file schema.yml --validate --fail-on-warn` ; puis `npm run api:types` (dans `frontend`).
- Semaine d'échéance : du lundi au dimanche de la semaine ISO de `WorkOrder.pm_due_date`, au jour local du site (`availability.site_zone`).
- La confirmation hors semaine exige `planner_scope(user, site)[0] is True` (droit de planifier ou de modifier les OT du site). Sinon, 403 « Hors semaine d'échéance : à faire confirmer par le planificateur. »
- Motif obligatoire hors semaine (400 `{confirm_reason: [...]}`) ; facultatif pour un changement d'équipe seul.
- Vitest avec `--maxWorkers=2` ; ne pas modifier le code pendant qu'une suite tourne.

## Review Focus

1. Un préventif déplacé à l'intérieur de sa semaine (du lundi au dimanche, même à 23 h 30 heure de Tunis le dimanche) ne demande rien.
2. Un préventif sans équipe déposé sur une personne d'équipe ne déclenche pas de « changement d'équipe » : il n'y a pas d'équipe d'avant.
3. L'enchaînement 409 (confirmation) puis 400 de la règle 13 (forçage) aboutit à un seul enregistrement, qui porte le motif de confirmation et le motif de forçage.
4. Annuler la fiche remet l'événement à sa place d'origine dans le Gantt (`info.revert()`), sans requête d'écriture.
5. Une gamme sans pièce, sans outil ou sans métier affiche « — » dans la colonne, sans ligne vide.

---

### Task 1: Contrôles de déplacement, confirmation et trace (backend)

**Files:**
- Modify: `backend/apps/work/models/orders.py`, avec un nouveau modèle `WorkOrderScheduleChange` dans `models/__init__.py`, sa migration `work/00xx_schedule_change.py` et son admin s'il y a un précédent.
- Modify: `backend/apps/work/services/planning.py` : `move_checks`, `ScheduleConfirmationRequired`, `schedule(...)`.
- Modify: `backend/apps/work/api/planning.py` : champs `confirm_reason` et `confirmed` dans `PlanningScheduleSerializer`, réponse 409.
- Modify: `backend/apps/work/api/orders.py` : action `schedule-changes`.
- Test: `backend/apps/work/tests/test_planning_moves.py`

**Interfaces:**
- Produces :
  - `WorkOrderScheduleChange` :
    - `id` BigAuto ;
    - `work_order` FK, avec `related_name="schedule_changes"` ;
    - `assignment` FK SET_NULL ;
    - `from_employee` et `to_employee` FK Employee SET_NULL ;
    - `from_team` et `to_team` FK Team SET_NULL ;
    - `from_start`, `from_end`, `to_start`, `to_end` (DateTime null) ;
    - `due_date` (Date null) ;
    - `out_of_week` et `team_changed` (bool) ;
    - `reason` (Text vide permis) ;
    - `changed_by` FK user SET_NULL ;
    - `changed_at` (auto_now_add) ;
    - `save()` refuse toute modification, comme `WorkOrderStatusHistory` ; `default_permissions=("view",)`.
  - `planning.move_checks(work_order, employee, start: datetime, assignment=None) -> dict` renvoie `{"out_of_week": dict|None, "team_change": dict|None, "load": {"day": date, "before": Decimal, "after": Decimal, "capacity": Decimal}}` :
    - `out_of_week` : `{due_date, week_start, week_end, week_number, placed_on, gap_days}`. `gap_days` vaut `placed_on - due_date` en jours, avec son signe.
    - `team_change` : `{from_team, from_team_name, to_team, to_team_name, from_employee_name, to_employee_name}`.
  - `class ScheduleConfirmationRequired(Exception)` avec `.checks` (le dict précédent) et `.reason_required: bool`.
  - `schedule(..., confirm_reason: str | None = None)` : `None` signifie non confirmé, une chaîne (même vide) signifie confirmé.
  - API : 409 `{"detail": "Confirmation requise.", "confirmation": {out_of_week, team_change, load, reason_required}}`. `GET /work-orders/{id}/schedule-changes/` renvoie `[{id, changed_at, changed_by_name, from_employee_name, to_employee_name, from_team_name, to_team_name, from_start, to_start, due_date, out_of_week, team_changed, reason}]`, avec le droit `work.view_workorder`.

- [ ] **Step 1 : tests** (`test_planning_moves.py`, fixtures `make_wo`, `move`, `planner_user`, `team_leader_user`, `technician`, `other_technician`, `team`, `day_shifts`, `site`). L'OT préventif est un OT approuvé avec `pm_due_date=date(2026, 11, 24)` (mardi, semaine 48).
  - `test_inside_due_week_needs_nothing` : le dépôt du dimanche 29/11 à 14 h est accepté sans confirmation.
  - `test_out_of_week_requires_confirmation` : le dépôt du 03/12 lève `ScheduleConfirmationRequired`, avec `checks["out_of_week"]["gap_days"] == 9`, `week_number == 48` et `reason_required is True`.
  - `test_out_of_week_needs_reason` : `confirm_reason=""` lève `ValidationError` (clé `confirm_reason`).
  - `test_out_of_week_confirmed_is_traced` : `confirm_reason="Machine indisponible"` enregistre l'affectation et une `WorkOrderScheduleChange`, avec `out_of_week=True`, `reason="Machine indisponible"` et `due_date=24/11`. `pm_due_date` reste inchangée.
  - `test_team_leader_cannot_confirm_out_of_week` : le chef d'équipe, sur un OT de son équipe, reçoit `PermissionDenied`.
  - `test_team_change_requires_confirmation_then_moves_team` : `technician` est dans `team` et `other_technician` dans une seconde équipe « Électricité » créée dans le test. On déplace l'affectation de `technician` vers `other_technician`. Sans confirmation, on obtient `team_change` avec `from_team_name="Mécanique"`. Avec `confirm_reason=""`, l'enregistrement passe, `work_order.team` devient l'équipe Électricité et la trace porte `team_changed=True`.
  - `test_no_previous_team_no_team_change` : un OT sans équipe déposé sur `technician` ne demande rien.
  - `test_api_409_then_confirm` : un `POST /api/v1/planning/assignments/` hors semaine renvoie 409 avec `confirmation.out_of_week.week_number == 48`. Le même avec `confirm_reason` renvoie 201, puis `GET /api/v1/work-orders/{id}/schedule-changes/` renvoie une ligne contenant ce motif.
  - `test_confirm_then_rule_13_override` : une habilitation exigée et manquante (comme dans `test_rule_13_blocks_then_override`) combinée à un dépôt hors semaine avec `confirm_reason` lève l'erreur de la règle 13. Avec en plus `override_reason`, on obtient un enregistrement et une trace.
- [ ] **Step 2 :** lancer `pytest apps/work/tests/test_planning_moves.py`. Résultat attendu : ÉCHEC (import).
- [ ] **Step 3 :** écrire le modèle, la migration (`makemigrations work`), `move_checks` et `schedule`. L'équipe d'avant est `assignment.employee.team` s'il y a déjà une personne, sinon `work_order.team`. Il y a changement si elle existe et diffère de `employee.team_id`. Les contrôles sont faits avant `save_assignment`, dans la transaction. Après l'enregistrement : l'équipe de l'OT devient `employee.team` si toutes ses affectations planifiées ont un `employee.team_id` égal ; une trace est créée si l'un des contrôles était présent. `load.before` = heures déjà réservées ce jour-là (via `_booked`, hors cette affectation), `after` = `before` + durée, `capacity` = `availability.capacity(employee, day, day)`.
- [ ] **Step 4 :** API. `ScheduleConfirmationRequired` est traduite en `Response(status=409)` dans `_ScheduleMixin._run`, avec un sérialiseur `ScheduleConfirmationSerializer` documenté (`extend_schema` `responses={201|200: …, 409: …}`). `PlanningScheduleSerializer.confirm_reason = CharField(required=False, allow_null=True, allow_blank=True)`. L'action `schedule_changes` va dans `WorkOrderViewSet` (`permission_map`), avec `pagination_class=None`.
- [ ] **Step 5 :** `pytest apps/work/tests/test_planning_moves.py apps/work/tests/test_planning_schedule.py`. Résultat attendu : tout passe. Puis lancer ruff, `spectacular`, `npm run api:types` et `tsc`.

### Task 2: Fiche « Confirmer le déplacement » et historique (frontend)

**Files:**
- Create: `frontend/src/features/planning/MoveConfirmDialog.tsx`
- Modify: `frontend/src/features/planning/useAssign.tsx`, `frontend/src/features/planning/api.ts` (`ScheduleInput.confirm_reason?: string | null`), `frontend/src/features/work-orders/WorkOrderPage.tsx` (section `ScheduleChanges` de l'onglet Historique), `frontend/src/features/work-orders/sheet-api.ts` (`useScheduleChanges`), i18n `fr` et `en` (`planning.confirm.*`, `workOrders.scheduleChanges.*`).
- Test: `frontend/src/features/planning/move-confirm.test.tsx`

**Interfaces:**
- Consumes : la 409 de la tâche 1 (`error.status === 409`, avec `error.body.confirmation` ou son équivalent dans `isApiError`). Vérifier dans `lib/api/errors.ts` comment le corps est exposé, et y ajouter `confirmation` si besoin.
- Produces : `useAssign` garde la même signature. `assign(input)` renvoie `true` seulement après la confirmation et l'enregistrement, `false` en cas d'annulation (l'appelant fait `info.revert()`).

- [ ] **Step 1 : tests** (MSW).
  - `confirm dialog shows out-of-week and team change` : un `PATCH` qui répond 409 avec les deux contrôles affiche la fiche, avec « Hors de la semaine d'échéance », « Échéance : mar. 24/11 (sem. 48) », « +9 jours », « l'ancrage reste le 24/11 », « Changement d'équipe », « Mécanique → Électricité » et la charge « 6 h / 8 h → 8 h / 8 h ».
  - `reason required out of week` : « Confirmer » reste désactivé tant que le motif est vide.
  - `confirm resends with reason` : le second `PATCH` reçoit `confirm_reason: "Machine indisponible"`, et `assign` se résout à `true`.
  - `team change only: empty reason allowed` : « Confirmer » est actif sans motif et envoie `confirm_reason: ""`.
  - `cancel resolves false without write` : aucun second appel.
  - `history shows schedule changes` : la fiche de l'OT, onglet Historique, affiche « Déplacements dans le planning » avec le motif.
- [ ] **Step 2 :** lancer vitest sur ce fichier. Résultat attendu : ÉCHEC.
- [ ] **Step 3 :** dans `useAssign`, ajouter un état `pendingConfirm: {input, confirmation, resolve}`. Un 409 ouvre `MoveConfirmDialog`. Confirmer appelle `assign({...input, confirm_reason: reason})` sous forme récursive : si la règle 13 suit, le forçage garde `confirm_reason`. `MoveConfirmDialog` reprend la maquette validée : titre « Confirmer le déplacement », code et titre de l'OT (pris dans `input`, ou dans l'événement passé à `assign` par une option `label`), blocs ⚠, champ « Motif * » ou « Motif (facultatif) ».
- [ ] **Step 4 :** relancer vitest (fichier et `src/features/planning`), puis eslint, tsc et prettier. Résultat attendu : tout passe.

### Task 3: Onglet « Gamme de maintenance » en colonnes

**Files:**
- Modify: `backend/apps/preventive/selectors.py` (`machine_maintenance` : `parts`, prefetch `job_plan__parts__item__stock_unit`), `backend/apps/preventive/api.py` (`MaintenancePartSerializer`, `parts`), schéma et types.
- Modify: `frontend/src/features/assets/MaintenanceTab.tsx` (un seul tableau à 7 colonnes) et i18n.
- Test: `backend/apps/preventive/tests/test_maintenance_tab.py` (ajout) et `frontend/src/features/assets/maintenance.test.tsx` (mise à jour).

**Interfaces:**
- Produces : `plans[].parts: [{item_code: str, item_name: str, quantity: Decimal, unit: str}]`. `unit` est le code de l'unité de stock de l'article, ou `""`. Vérifier le nom du champ unité de `JobPlanPart` et de `Item`.

- [ ] **Step 1 : tests.**
  - Backend : `test_tab_lists_job_plan_parts`. Une gamme avec un article de quantité 2 renvoie `parts == [{"item_code": …, "item_name": …, "quantity": Decimal("2.000"), "unit": …}]`.
  - Frontend : le tableau « Échéancier » a les en-têtes « Échéancier », « Gamme », « Actions », « Pièces de rechange », « Métiers », « Outillage », « Marge avant échéance ». La ligne d'un plan montre « 1. Graisser… », « ROUL-6204 × 2 », « Mécanicien × 2 · 1,5 h », la clé dynamométrique, et la marge modifiable (PATCH conservé). Une gamme sans pièce affiche « — ».
- [ ] **Step 2 :** lancer les tests. Résultat attendu : ÉCHEC.
- [ ] **Step 3 :**
  - Sélecteur et sérialiseur.
  - Écran : supprimer `Actions` et le dépliage.
  - Cellules :
    - Échéancier : prochaine en gras, en rouge si `< aujourd'hui` ; « Dernière : … » ; périodicité.
    - Métiers : chaque métier une fois, avec l'effectif maximal et la somme des durées.
    - Outillage : chaque outil une fois.
  - L'aide de la marge devient « Maintenance opportuniste : nombre de jours avant l'échéance où le préventif peut être fait pendant une panne de la machine. »
- [ ] **Step 4 :** pytest sur `apps/preventive/tests/test_maintenance_tab.py`, vitest sur `src/features/assets`, puis eslint et tsc. Résultat attendu : tout passe.

### Task 4: Jeu, documentation, vérifications

**Files:** `backend/apps/work/seed_planning.py` (rien à ajouter si le jeu reste valide), `README.md` (section bloc 6.2), `docs/conception/00-synthese.md` (E61), `CLAUDE.md` (état), registre `.superpowers/sdd/2026-11-18-bloc6-2-deplacements-gamme/progress.md`.

- [ ] **Step 1 :** E61 dans la synthèse : contrôles, droits, trace, gamme en colonnes, mes choix 1 à 4 de la conception.
- [ ] **Step 2 :** ruff (check et format), `makemigrations --check`, pytest sur `apps/work apps/preventive` (puis la suite complète à la fin du bloc, au plan 6.4), et vitest sur `src/features/planning src/features/assets src/features/work-orders`. Résultat attendu : tout passe.
