# Phase 2B — Lot 13.1 : Calendriers, absences et capacité — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit** (le dossier n'est pas un dépôt Git ; aucune étape « Commit »). Phase 2B en sept lots, socle d'abord (2026-11-16). Lot 13 en deux plans : 13.1 « Calendriers, absences et capacité » (ce plan), puis 13.2 « Astreintes » (règle 16).

**Goal:** Donner à l'application le temps de travail du personnel : postes et calendriers par site (journée, 2×8, 3×8, cycle libre) affectés aux équipes ou aux personnes, jours fériés, absences (règle 15), heures supplémentaires approuvées, et le calcul de la capacité d'une personne ou d'une équipe sur une période.

**Architecture:** Modèles dans `people/models/calendars.py`, écritures par les services `people/services/calendars.py` et `people/services/absences.py`, calcul **à la lecture** dans `people/services/availability.py` (aucune capacité stockée). La règle 15 touche les affectations d'OT (`work`) : `people` publie un registre d'écouteurs d'absence (comme `register_history_check`), `work` s'y inscrit dans `WorkConfig.ready` ; `people` n'importe jamais `work`.

**Tech Stack:** existant ; aucune dépendance nouvelle (`zoneinfo` de la bibliothèque standard).

**Spec:** [conception du lot 13](../specs/2026-11-16-lot13-calendriers-absences-astreintes-design.md) (validée le 2026-11-16) ; [docs/SPEC.md](../../SPEC.md) § 9.2, 9.3, règles 15 et 17 ; conception [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § personnel (`ShiftType`, `WorkCalendar`, `CalendarAssignment`, `Holiday`, `Absence`, `Overtime`, notes « Capacité », « Absence déclarée », « Statut absent ») ; [03-api](../../conception/03-api.md) (routes 2B du personnel) ; [04-ecrans](../../conception/04-ecrans.md) § 3.8.

## Global Constraints

- SPEC 9.3 : « Calendrier de travail individuel : horaires, jours fériés (paramétrables par pays et par site). Absences et congés : type générique (congé, formation, absence), sans aucun détail médical. Heures supplémentaires. La capacité de chaque équipe est recalculée automatiquement à partir de ces données et alimente le planning. »
- SPEC 9.2 : « Régimes de travail : journée, 2×8, 3×8, avec rotation des équipes. »
- Règle 15 : « Une absence déclarée recalcule la capacité et signale les OT déjà planifiés sur la période, à réaffecter. »
- Conception 02 : « Capacité d'une personne sur un créneau = postes de son calendrier (individuel, sinon celui de son équipe) − jours fériés − absences + heures supplémentaires. Celle d'une équipe est la somme de ses membres. » « Statut « absent » affiché quand une absence couvre l'instant présent ; il n'est pas stocké. »
- Données personnelles (SPEC 9.12, règle 18) : lecture des calendriers, absences et heures supplémentaires d'une personne = droits de lecture de sa fiche (`visible_employees`, lot 5.1) ; aucune information médicale (aide sous la remarque d'absence : « Aucune information médicale »).
- Heures en fuseau du **site** (`Site.timezone`, `Africa/Tunis` par défaut) ; un poste dont la fin ≤ le début finit le lendemain et appartient au jour où il commence.
- Conventions des lots précédents : services seuls à écrire ; droits par site (`SiteScopedViewSet`) ; référentiel de l'organisation écrit avec un rôle valable sur tous les sites (`HasOrganisationPermission`, E24) ; tests de règle nommés `test_rule_15_…` ; ruff + format ; `makemigrations --check` ; spectacular `--validate --fail-on-warn` ; `npm run api:types` ; i18n FR/EN ; jeu idempotent sans e-mail (`suppressed()`) ; journal d'audit général pour tous les nouveaux modèles ; `docker compose restart backend worker beat` ; ne jamais modifier le code ni ajouter de fichier de test pendant qu'une suite tourne.

## Décisions du plan (issues de la conception validée)

1. Pas de circuit de demande de congé : absences déclarées par les RH et le responsable maintenance (site de la personne), ou par le chef d'équipe pour les membres de son équipe (droit d'objet `people.manage_team_absence`).
2. Heures supplémentaires saisies par le chef d'équipe (son équipe, `people.manage_team_overtime`) ou le responsable ; elles comptent seulement une fois approuvées (`people.approve_overtime`, responsable maintenance).
3. Une personne sans calendrier (ni individuel ni d'équipe) a une capacité nulle ; l'API la signale (`has_calendar: false`).
4. Jours fériés : `POST /holidays/fixed/` pré-remplit les fêtes fixes tunisiennes d'une année ; les fêtes religieuses se saisissent.
5. Règle 15 : marque `to_reassign` sur l'affectation d'OT (effacée quand l'intervenant ou le créneau change, ou quand l'absence disparaît) + notification aux planificateurs du site ; la liste globale « À réaffecter » est au lot 17.
6. Calendrier d'une affectation : une nouvelle affectation d'une équipe ou d'une personne ferme la précédente la veille de sa date d'effet ; tout autre chevauchement est refusé (comme les taux, E31).

## Review Focus

- **Poste de nuit qui passe minuit, et jour férié** : le poste N du 31 décembre (21 h → 5 h) compte pour le 31 ; le 1er janvier férié supprime le poste qui commence le 1er, pas celui de la veille → test tâche 2 `test_night_shift_belongs_to_its_start_day`.
- **Absence partielle d'une journée** (rendez-vous de 10 h à 12 h sur un poste de 8 h à 16 h) : capacité réduite au prorata (8 h payées → 6 h), pas annulée → test tâche 2 `test_partial_absence_reduces_the_shift`.
- **Rotation 3×8 avec décalage** : trois équipes sur le même calendrier, `cycle_start` décalés, donnent chaque jour M, AM, N une fois chacun → test tâche 2 `test_three_teams_rotate_on_one_calendar`.
- **Affectation individuelle prioritaire sur celle de l'équipe**, et période fermée → test tâche 2 `test_individual_calendar_overrides_the_team_one`.
- **Absence sur un OT clôturé ou annulé, ou affectation sans créneau** : rien n'est marqué ; absence supprimée → marques effacées → tests tâche 3.

## Hors périmètre

- Astreintes, règle 16, encart d'astreinte : plan 13.2.
- Vues planning, liste globale « À réaffecter », affectation intelligente : lot 17. Relances en jours ouvrés du lot 10.1 : inchangées (elles pourront lire les calendriers au lot 17).

## Structure des fichiers

```text
backend/apps/people/
├── models/calendars.py            # ShiftType, WorkCalendar, CalendarAssignment, Holiday, Absence, Overtime
├── services/calendars.py          # save/delete des postes, calendriers, affectations, fériés ; fixed_holidays
├── services/absences.py           # absences, heures sup., registre d'écouteurs (règle 15)
├── services/availability.py       # calendar_of, shifts, capacity, on_shift, is_absent, absent_now
├── api/calendars.py · api/absences.py
├── seed_calendars.py
└── tests/{test_calendars,test_availability,test_rule_15_absences,test_calendars_api,test_absences_api,test_seed_calendars}.py
backend/apps/work/services/reassign.py    # écouteur de la règle 15 sur les affectations
frontend/src/features/calendars/          # ShiftCalendarsPage, EmployeeCalendarTab, HolidaysPage, AbsenceDialog, OvertimeDialog, api.ts, tests
```

---

### Task 1: Modèles, droits et enregistrement des calendriers

**Files:**
- Create: `backend/apps/people/models/calendars.py`, migrations `people/00NN_calendars` et `work/00NN_assignment_to_reassign`, `backend/apps/people/services/calendars.py`, `backend/apps/people/tests/test_calendars.py`
- Modify: `people/models/__init__.py`, `people/apps.py` (audit), `work/models/execution.py` (`WorkOrderAssignment`), `core/models/notifications.py` (`EventType`), `core/system_roles.py`, migration de données des rôles si le projet en utilise une (comme aux lots précédents)

**Interfaces:**
- Produces (modèles, tous `BaseModel` ; suppression logique pour `WorkCalendar`, `ShiftType`, `Absence`) :
  - `ShiftType` : `site` (FK `core.Site`, `related_name="shift_types"`), `code` (≤ 10, unique sur le site parmi les non supprimés, insensible à la casse), `label`, `start_time`, `end_time`, `paid_hours` (Decimal 4,2, > 0). Propriété `crosses_midnight` (`end_time <= start_time`).
  - `WorkCalendar` : `site`, `name`, `regime` (`Regime` : `DAY`, `TWO_SHIFTS`, `THREE_SHIFTS`, `CUSTOM`), `cycle_days` (1 à 56), `pattern` (JSON : liste de codes de poste du site ou `"OFF"`).
  - `CalendarAssignment` : `work_calendar` (FK, `related_name="assignments"`), `team` (FK `Team`, nullable), `employee` (FK `Employee`, nullable), `cycle_start` (date), `valid_from`, `valid_to` (nullable). Contraintes : exactement une cible (`CheckConstraint`), période ordonnée.
  - `Holiday` : `organisation`, `country` (`CountryField`), `site` (nullable), `day`, `name` ; unique `(organisation, country, site, day)` (site nul compris : `nulls_distinct=False`).
  - `Absence` : `employee` (`related_name="absences"`), `starts_at`, `ends_at` (> début), `absence_type` (`AbsenceType` : `LEAVE` « Congé », `TRAINING` « Formation », `ABSENCE` « Absence », `OTHER` « Autre »), `comment`. Permission d'objet `manage_team_absence` (« Gérer les absences de son équipe »).
  - `Overtime` : `employee` (`related_name="overtime"`), `starts_at`, `ends_at`, `reason`, `status` (`OvertimeStatus` : `PENDING`, `APPROVED`, `REJECTED`, défaut `PENDING`), `decided_by` (FK user, nullable), `decided_at`. Permissions `approve_overtime` (« Approuver les heures supplémentaires »), `manage_team_overtime`.
  - `WorkOrderAssignment` + `to_reassign` (bool, défaut faux), `to_reassign_reason` (≤ 200, vide).
  - `EventType.ABSENCE_REASSIGN` = « Affectation à revoir (absence) ».
  - Services `people/services/calendars.py` : `save_shift_type(shift, *, actor)`, `save_calendar(calendar, *, actor)` (pattern : longueur = `cycle_days`, codes de poste du site ou `OFF`, sinon `ValidationError({"pattern": …})`), `save_calendar_assignment(assignment, *, actor)` (cible sur le site du calendrier ; décision 6), `delete_calendar(...)` (refus si une affectation est en cours), `save_holiday(holiday, *, actor)`, `fixed_holidays(organisation, *, country="TN", year, actor) -> list[Holiday]` (idempotent ; 1er janvier « Jour de l'an », 14 janvier « Fête de la Révolution et de la Jeunesse », 20 mars « Fête de l'Indépendance », 9 avril « Journée des Martyrs », 1er mai « Fête du Travail », 25 juillet « Fête de la République », 13 août « Fête de la Femme », 15 octobre « Fête de l'Évacuation »).
  - Rôles (`system_roles.py`) : `CALENDAR_READ` (`view_shifttype`, `view_workcalendar`, `view_calendarassignment`, `view_holiday`), `CALENDAR_ALL` (+ add/change/delete des trois premiers), `HOLIDAY_ALL`, `ABSENCE_ALL` (`view/add/change/delete_absence`), `OVERTIME_ALL` (+ `approve_overtime`). Responsable maintenance : `CALENDAR_ALL + HOLIDAY_ALL + ABSENCE_ALL + OVERTIME_ALL`. Méthodes : `CALENDAR_READ` + `view_absence`, `view_overtime`. Chef d'équipe : `CALENDAR_READ` + `manage_team_absence`, `manage_team_overtime`. Technicien : `CALENDAR_READ`. RH : `CALENDAR_READ + HOLIDAY_ALL + ABSENCE_ALL` + `view_overtime`. Direction : `VIEW_ALL` (inchangé).

- [ ] **Step 1: Écrire les tests** — `test_calendars.py` : `test_pattern_must_match_cycle_and_site_shifts` (longueur fausse → erreur `pattern` ; code d'un autre site → erreur) ; `test_shift_code_unique_on_site` ; `test_assignment_targets_exactly_one` (équipe et personne → refus ; aucune → refus) ; `test_new_assignment_closes_the_previous_one` (`valid_to` = veille) ; `test_overlapping_assignment_is_refused` (date d'effet antérieure à la période en cours) ; `test_assignment_target_on_calendar_site` ; `test_fixed_holidays_are_idempotent` (8 jours en 2026, deux appels → 8) ; `test_roles_hold_the_calendar_permissions` (responsable : `people.approve_overtime` ; chef d'équipe : `people.manage_team_absence` ; technicien : `people.view_workcalendar`, pas `people.add_absence`).
- [ ] **Step 2: Les voir échouer** — `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/people/tests/test_calendars.py -q` → erreurs d'import.
- [ ] **Step 3: Écrire modèles, migrations (`makemigrations people work core`), services, rôles, audit.**
- [ ] **Step 4: Les voir passer ; suite `apps/people apps/core apps/work` ; ruff ; `makemigrations --check`.**

---

### Task 2: Calcul des créneaux et de la capacité

**Files:**
- Create: `backend/apps/people/services/availability.py`, `backend/apps/people/tests/test_availability.py`

**Interfaces:**
- Consumes: tâche 1.
- Produces (`people/services/availability.py`) :
  - `Slot` (dataclass figée) : `day: date`, `code: str` (code du poste, ou `"HS"` pour des heures supplémentaires), `starts_at: datetime`, `ends_at: datetime` (conscients du fuseau), `hours: Decimal` (2 décimales).
  - `calendar_of(employee, day) -> tuple[WorkCalendar, CalendarAssignment] | None` : affectation individuelle couvrant `day`, sinon celle de `employee.team`, sinon `None`.
  - `shifts(employee, start: date, end: date) -> list[Slot]` (bornes incluses, triés) : pour chaque jour, poste `pattern[(day − cycle_start).days % cycle_days]` ; `OFF` = rien ; férié (pays du site de la personne, `site` nul ou égal) = rien ; créneau en fuseau du site ; absences retranchées : heures = `paid_hours × durée restante ÷ durée du poste`, créneau supprimé s'il ne reste rien (un créneau coupé en deux par une absence garde ses deux morceaux comme deux `Slot`) ; heures supplémentaires `APPROVED` qui commencent dans la période ajoutées (`code="HS"`, heures = durée). Personne inactive ou supprimée → `[]`. Lectures groupées (une requête par type de donnée, pas par jour).
  - `capacity(employee, start, end) -> dict` : `{"has_calendar": bool, "days": [{"day", "hours"}], "total": Decimal}`.
  - `team_capacity(team, start, end) -> dict` : `{"members": [{"employee", "total"}], "days": [...], "total"}` sur les membres actifs.
  - `on_shift(site, at: datetime) -> list[Employee]` : personnes actives du site, catégories `TECHNICIAN` et `SUPERVISOR`, dont un `Slot` (y compris `HS`) couvre `at` (sert au plan 13.2).
  - `is_absent(employee, at=None) -> bool` et `absent_now(queryset) -> QuerySet` (annotation `is_absent` par `Exists`, pour les listes).
  - `PERIOD_MAX_DAYS = 62` (les API refusent au-delà).

- [ ] **Step 1: Écrire les tests** — `test_availability.py` (site en `Africa/Tunis`, postes J 08:00–16:00 8 h, M 05:00–13:00, AM 13:00–21:00, N 21:00–05:00, 8 h chacun) :
  - `test_day_calendar_gives_weekdays` : calendrier `DAY` de 7 jours `J,J,J,J,J,OFF,OFF` commencé un lundi → 5 créneaux de 8 h sur la semaine, total 40.
  - `test_night_shift_belongs_to_its_start_day` : N le 31/12 finit le 1/1 à 05:00 et compte pour le 31 ; 1/1 férié → pas de poste commençant le 1/1.
  - `test_site_holiday_only_applies_to_its_site`.
  - `test_partial_absence_reduces_the_shift` : absence 10:00–12:00 sur J → deux créneaux (08–10, 12–16), 6 h au total.
  - `test_full_day_absence_removes_the_shift`.
  - `test_approved_overtime_adds_hours_pending_does_not`.
  - `test_three_teams_rotate_on_one_calendar` : `THREE_SHIFTS` cycle 21 jours (M×5, OFF×2, AM×5, OFF×2, N×5, OFF×2) ; équipes avec `cycle_start` décalés de 7 et 14 jours → un lundi donné, les trois codes M, AM, N présents une fois.
  - `test_individual_calendar_overrides_the_team_one` ; période d'affectation fermée → plus de poste après `valid_to`.
  - `test_no_calendar_means_no_capacity` (`has_calendar` faux, total 0).
  - `test_team_capacity_sums_active_members` (un membre inactif exclu).
  - `test_on_shift_at_night_and_sunday` : équipe de nuit en poste mardi 02:10 → présente ; dimanche 10:00 sans poste → liste vide ; magasinier (`OPERATOR`) jamais compté.
  - `test_is_absent_now_and_annotation`.
  - `test_shifts_query_count` (`django_assert_max_num_queries(8)` sur 31 jours).
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire le service.**
- [ ] **Step 4: Les voir passer ; ruff.**

---

### Task 3: Absences, heures supplémentaires et règle 15

**Files:**
- Create: `backend/apps/people/services/absences.py`, `backend/apps/work/services/reassign.py`, `backend/apps/people/tests/test_rule_15_absences.py`
- Modify: `backend/apps/work/apps.py` (inscription de l'écouteur), `backend/apps/work/services/labor.py` (`save_assignment`)

**Interfaces:**
- Consumes: tâches 1 et 2.
- Produces:
  - `absences.save_absence(absence, *, actor) -> tuple[Absence, list]` : contrôles (fin > début ; pas de chevauchement avec une autre absence de la personne, erreur `starts_at` « Une absence couvre déjà cette période. » ; droit : `people.add_absence`/`change_absence` sur le site de la personne, ou `manage_team_absence` et la personne dans une équipe dirigée par `actor`, sinon `PermissionDenied`) ; enregistrement ; `on_commit` → écouteurs. Retourne la liste des affectations touchées que renvoient les écouteurs (identifiants, code d'OT, créneau).
  - `absences.delete_absence(absence, *, actor)` (suppression logique ; écouteurs appelés avec l'absence retirée).
  - `absences.register_absence_listener(fn: Callable[[Absence, bool], list])` (`bool` = absence retirée) — même forme que `register_history_check`.
  - `absences.save_overtime(overtime, *, actor)` (statut forcé `PENDING` à la création ; droits `add_overtime` ou `manage_team_overtime`) ; `decide_overtime(overtime, *, actor, approve: bool)` (droit `approve_overtime` sur le site ; seulement depuis `PENDING`, sinon `ValidationError({"status": …})` ; renseigne `decided_by`, `decided_at`).
  - `work/services/reassign.py` : `flag_assignments(absence, removed: bool) -> list[WorkOrderAssignment]` : affectations de la personne dont `[scheduled_start, scheduled_end]` chevauche l'absence, sur un OT d'état de base différent de `COMPLETED`, `CLOSED`, `CANCELLED` → `to_reassign=True`, `to_reassign_reason` = « Absence du jj/mm au jj/mm » ; si `removed` (ou absence modifiée), les marques de cette personne qui ne chevauchent plus aucune absence sont effacées ; notification `ABSENCE_REASSIGN` aux utilisateurs actifs ayant `work.plan_workorder` sur le site de l'OT (titre « %(code)s : intervenant absent », lien vers l'OT).
  - `labor.save_assignment` : efface `to_reassign` quand l'intervenant ou le créneau change ; avertissement « Cette personne est absente sur ce créneau. » si le nouveau créneau chevauche une absence.

- [ ] **Step 1: Écrire les tests** — `test_rule_15_absences.py` :
  - `test_rule_15_absence_flags_planned_assignments_and_notifies_planners` : OT approuvé, affectation de la personne le 20 (08–12) ; absence du 19 au 21 → `to_reassign` vrai, raison « Absence du 19/11 au 21/11 », une notification `ABSENCE_REASSIGN` au planificateur du site, aucune au planificateur d'un autre site ; la valeur retournée liste l'affectation.
  - `test_rule_15_closed_cancelled_or_unscheduled_are_left_alone`.
  - `test_rule_15_removing_the_absence_clears_the_flag`.
  - `test_rule_15_capacity_drops_with_the_absence` (`capacity` avant / après).
  - `test_rescheduling_clears_the_flag_and_warns_when_still_absent` (`save_assignment`).
  - `test_absences_cannot_overlap` ; `test_team_leader_manages_only_his_team` (membre d'une autre équipe → `PermissionDenied`) ; `test_technician_cannot_declare`.
  - `test_overtime_counts_once_approved` ; `test_overtime_decided_once` (deuxième décision → erreur) ; `test_only_approvers_decide`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire les services et l'inscription.**
- [ ] **Step 4: Les voir passer ; suite `apps/people apps/work` ; ruff.**

---

### Task 4: API

**Files:**
- Create: `backend/apps/people/api/calendars.py`, `backend/apps/people/api/absences.py`, `backend/apps/people/tests/test_calendars_api.py`, `backend/apps/people/tests/test_absences_api.py`
- Modify: `config/urls.py` ou le routeur de `people`, `people/api/employees.py` (`is_absent`, filtre `absent`, action `schedule`), `people/api/organisation.py` (action `capacity` des équipes), `work/api/labor.py` (`to_reassign`, `to_reassign_reason` en lecture), `backend/schema.yml`

**Interfaces:**
- Consumes: tâches 1 à 3.
- Produces:
  - `/shift-types/`, `/work-calendars/`, `/calendar-assignments/` : `SiteScopedViewSet` (site du calendrier pour les affectations), lecture `view_*`, écriture `add/change/delete_*`. Champs lisibles en plus : `work_calendar_name`, `team_name`, `employee_name`, `is_current`.
  - `GET /work-calendars/{id}/preview/?from&to` → `{"days": [date…], "rows": [{"target": "team"|"employee", "id", "name", "codes": [code|"OFF"|"HOLIDAY" par jour]}]}` pour les affectations actives sur la période.
  - `/holidays/` : `OrganisationScopedViewSet` + `HasOrganisationPermission`, filtres `year`, `country`, `site` ; `POST /holidays/fixed/` `{country, year}` → `201` liste.
  - `/absences/` : liste = absences des personnes de `visible_employees(user)` ; filtres `employee`, `team`, `from`, `to`, `absence_type` ; création → `201` `{...absence, "to_reassign": [{"assignment", "work_order", "work_order_code", "scheduled_start", "scheduled_end"}]}` ; droits du service (403 sinon).
  - `/overtime/` : même lecture ; `POST /overtime/{id}/approve/`, `POST /overtime/{id}/reject/`.
  - `GET /employees/{id}/schedule/?from&to` → `{has_calendar, days: [{day, hours}], total, slots: [{day, code, starts_at, ends_at, hours}], absences: [...], overtime: [...], holidays: [...]}` ; `GET /teams/{id}/capacity/?from&to` → `team_capacity`. Période > `PERIOD_MAX_DAYS` ou `to < from` → `400` sur `to`.
  - `EmployeeSerializer.is_absent` (annotation, pas de requête par ligne) ; filtre `absent=true`.
  - Affectations d'OT : `to_reassign`, `to_reassign_reason` en lecture seule.

- [ ] **Step 1: Écrire les tests** — `test_calendars_api.py` : `test_manager_creates_a_calendar_and_assigns_a_team` ; `test_technician_reads_but_cannot_write` (403) ; `test_other_site_is_hidden` (404) ; `test_preview_gives_the_code_of_each_team_each_day` ; `test_holidays_need_an_all_sites_role` (responsable d'un seul site → 403 en écriture, 200 en lecture) ; `test_fixed_holidays_endpoint` ; `test_schedule_and_capacity` (totaux attendus) ; `test_period_too_long_is_refused` (63 jours → 400). `test_absences_api.py` : `test_creation_returns_the_assignments_to_reassign` ; `test_team_leader_sees_and_declares_for_his_team_only` ; `test_technician_sees_only_his_own` ; `test_requester_sees_nothing` (403) ; `test_overtime_approve_and_reject` ; `test_employee_list_shows_absent_now` (et `django_assert_max_num_queries` inchangé par rapport à la liste actuelle).
- [ ] **Step 2: Les voir échouer** (404 sur les routes).
- [ ] **Step 3: Écrire sérialiseurs, vues, routes ; régénérer `schema.yml`.**
- [ ] **Step 4: Les voir passer ; suite backend complète ; ruff ; spectacular.**

---

### Task 5: Écrans

**Files:**
- Create: `frontend/src/features/calendars/{api.ts,ShiftCalendarsPage.tsx,CalendarDialog.tsx,EmployeeCalendarTab.tsx,AbsenceDialog.tsx,OvertimeDialog.tsx,HolidaysPage.tsx,fixtures.ts,calendars.test.tsx,employee-calendar.test.tsx,holidays.test.tsx}`
- Modify: `frontend/src/router.tsx` (`/teams/schedules`, `/administration/holidays`), `features/employees/PeopleTabs.tsx` (onglet « Équipes et régimes » après « Équipes », droit `people.view_workcalendar`), `features/employees/EmployeePage.tsx` (onglet « Calendrier » après « Général », pour qui lit la fiche), `features/employees/EmployeesPage.tsx` et `labels.tsx` (statut « Absent » si `is_absent`), `features/work-orders/` (badge « À réaffecter » sur la ligne d'affectation, raison en info-bulle), menu Administration (« Jours fériés »), locales FR/EN, `src/lib/api/schema.ts` (`npm run api:types`)

**Interfaces:**
- Consumes: routes de la tâche 4.
- Produces:
  - **Équipes et régimes** (`/teams/schedules`) : filtre de site ; section « Postes » (tableau code, libellé, horaires, heures payées ; ajout et modification pour qui a le droit) ; section « Calendriers » (nom, régime, cycle ; fenêtre d'édition avec le motif du cycle saisi jour par jour par listes de postes, « Repos » pour `OFF`) ; vue du mois : une ligne par équipe ou personne affectée, une case par jour avec le code du poste (couleur par poste, fériés grisés), mois précédent / suivant.
  - **Fiche personnel › Calendrier** : mois avec, par jour, le poste et ses heures, fériés, absences (type), heures supplémentaires (statut) ; total du mois ; message « Aucun calendrier de travail affecté » si `has_calendar` faux. Boutons « Déclarer une absence » et « Saisir des heures supplémentaires » selon les droits ; « Approuver » / « Refuser » sur une ligne en attente pour l'approbateur. Après une absence, un encart liste les OT à réaffecter (codes en liens).
  - **Fenêtre Absence** : type, début, fin (date et heure, journée entière par défaut), remarque avec l'aide « Aucune information médicale ».
  - **Jours fériés** (`/administration/holidays`) : année, liste (date, nom, pays, site), ajout, suppression, bouton « Pré-remplir les fêtes fixes ».

- [ ] **Step 1: Écrire les tests** (MSW) — `calendars.test.tsx` : la vue du mois montre « N » pour l'équipe de nuit au jour attendu ; la fenêtre de calendrier envoie `pattern` de longueur `cycle_days` ; le technicien ne voit pas les boutons d'écriture. `employee-calendar.test.tsx` : le mois affiche poste, férié, absence ; « Déclarer une absence » envoie `{employee, absence_type, starts_at, ends_at, comment}` et l'encart affiche le code d'OT renvoyé dans `to_reassign` ; message sans calendrier ; « Approuver » appelle `/overtime/{id}/approve/`. `holidays.test.tsx` : « Pré-remplir les fêtes fixes » appelle `/holidays/fixed/` avec l'année affichée. Liste du personnel : statut « Absent ».
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire les écrans, les traductions ; `npm run api:types`.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `format:check`, `build`.**

---

### Task 6: Jeu de démonstration, documentation et vérifications

**Files:**
- Create: `backend/apps/people/seed_calendars.py`, `backend/apps/people/tests/test_seed_calendars.py`
- Modify: registre des seeders (dernier inscrit, après `seed_components` dans `purchasing/apps.py`, parce qu'il a besoin des OT planifiés) ; `docs/conception/00-synthese.md` (écart E46, ligne du lot 13 au § 5.4), `02-modele-de-donnees.md` (§ personnel : livré au lot 13.1, règle 15), `03-api.md`, `04-ecrans.md`, `README.md` (état, parcours responsable et chef d'équipe), `CLAUDE.md`, `tools/obsidian/build_graph.py` (lot 13.1)

**Interfaces:**
- Produces: `seed_calendars(org) -> str`, idempotent (rien si un `WorkCalendar` existe dans l'organisation), sous `suppressed()` :
  - postes J, M, AM, N sur SFX et SOU ;
  - SFX : calendrier `TWO_SHIFTS` cycle 14 jours (M×5, OFF×2, AM×5, OFF×2), affecté à EQ-MEC (`cycle_start` un lundi) et EQ-ELA (décalé de 7 jours) ; calendrier `DAY` (J du lundi au vendredi) affecté individuellement au responsable, aux méthodes et aux magasiniers ; calendrier `THREE_SHIFTS` cycle 21 jours affecté à deux techniciens de EQ-ELA (couverture de nuit) ;
  - SOU : calendrier `DAY` affecté à EQ-SOU ;
  - affectations valides depuis 18 mois ;
  - fériés : fêtes fixes 2025 à 2027 + fêtes religieuses 2025 à 2027 (Aïd el-Fitr, Aïd el-Idha, Ras el-Am el-Hijri, Mouled, dates officielles tunisiennes connues ou annoncées, une ligne par jour chômé) ;
  - une douzaine d'absences sur 18 mois (congés, formations), dont une à venir sur un technicien ayant une affectation d'OT planifiée (marque `to_reassign` visible ; si aucune affectation planifiée n'existe, le jeu planifie un créneau sur un OT approuvé de la personne avant de créer l'absence) ;
  - heures supplémentaires : quatre approuvées, deux en attente ;
  - résumé « calendriers : N calendriers, N affectations, N fériés, N absences, N heures sup. ».

- [ ] **Step 1: Écrire `test_seed_calendars.py`** : deux passages identiques ; chaque technicien actif a un calendrier ; un lundi ordinaire, `on_shift(SFX, 06:00)` non vide ; au moins une affectation `to_reassign` ; aucun e-mail.
- [ ] **Step 2: Le voir échouer.**
- [ ] **Step 3: Écrire le jeu et la documentation** (E46 : décisions 1 à 6, registre d'écouteurs, `PERIOD_MAX_DAYS`, `ABSENCE_REASSIGN` ; `CLAUDE.md` : lot 13.1 exécuté).
- [ ] **Step 4: Vérifications finales** : `pytest` complet ; ruff check et format ; `makemigrations --check` ; spectacular ; frontend `test`, `lint`, `typecheck`, `format:check`, `build` ; `migrate`, `seed_demo` deux fois ; `docker compose restart backend worker beat` ; essai de bout en bout par l'API et par Vite : le responsable voit la rotation du mois sur « Équipes et régimes » ; le chef d'équipe déclare une absence pour un membre de son équipe, l'OT planifié est signalé et le planificateur notifié ; la capacité de l'équipe baisse ; le technicien voit son calendrier et ne peut rien saisir ; le demandeur reçoit `403`.
