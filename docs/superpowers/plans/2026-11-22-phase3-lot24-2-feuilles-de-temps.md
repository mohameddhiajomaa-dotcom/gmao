# Lot 24.2 « Feuilles de temps et indicateurs d'équipe » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** feuille de temps hebdomadaire validée par le chef d'équipe, verrouillage des pointages, indicateurs d'équipe et individuels (responsable seulement).

**Architecture:** app `work` : `Timesheet`, `TimesheetLine` ; services `work/services/timesheets.py` (semaine calculée à partir des `TimeEntry`, capacité du lot 13.1, `Overtime` approuvées) ; garde `week_locked` dans `labor` ; `analytics/team_indicators.py` ; API ; écrans « Feuilles de temps », section « Indicateurs » de l'onglet Activité, page Indicateurs › « Équipes ».

**Tech Stack:** Django 5 + DRF, pytest ; React + TS, Vitest + MSW.

**Spec:** `docs/superpowers/specs/2026-11-22-lot24-formations-temps-espace-personnel-design.md` (choix 6 à 13, 19, 20).

## Global Constraints

- Aucun coût dans les réponses des feuilles ; semaine du lundi au dimanche dans le fuseau du site de la personne.
- Une seule source des heures d'OT : `TimeEntry` ; la feuille ne recopie pas les pointages.
- Aucun commit Git ; commandes backend dans Docker.

## Review Focus

- Pointage qui chevauche minuit le dimanche : compté dans la semaine de son début.
- Chronomètre en cours au moment de la soumission : refus.
- Revalorisation des coûts sur une semaine validée : toujours possible.
- Chef d'équipe qui tente de valider la feuille d'une autre équipe : 403/refus.
- Direction : pas d'accès aux feuilles ni aux indicateurs individuels.

---

### Task 1: Modèles, droits, semaine calculée

**Files:** Create `backend/apps/work/models/timesheets.py`, `backend/apps/work/services/timesheets.py` ; Modify `models/__init__.py`, `core/system_roles.py` (`TIMESHEET_*`, exclusion du « tout lire »), migration `work 0025_lot24_timesheets` ; Test `backend/apps/work/tests/test_timesheets.py`.

**Interfaces — Produces:** `TimesheetStatus` (DRAFT, SUBMITTED, VALIDATED, REJECTED) ; `Timesheet(employee, week_start, status, total_hours, overtime_hours, submitted_at, validated_by, validated_at, comment)` unique (employee, week_start) ; `TimesheetLine(timesheet, day, kind[TRAINING, MEETING, TRAVEL, OTHER], hours, comment)` ; `timesheets.week_start_of(employee, day) -> date` ; `timesheets.sheet_for(employee, week_start, *, create=False)` ; `timesheets.week(employee, week_start) -> dict(days[{day, entries[{work_order, code, title, hours}], other[{kind, hours}], total, capacity, excess}], total, wo_hours, other_hours, capacity, excess, approved_overtime, uncovered)`. Droits : `work.view_timesheet` (site), `work.view_team_timesheet`, `work.fill_own_timesheet`, `work.validate_timesheet` (site), `work.validate_team_timesheet`.

- [ ] Tests : semaine calculée (pointages, lignes, capacité, dépassement, heures approuvées) ; droits (Direction sans lecture).
- [ ] Échec → code → vert.

### Task 2: Workflow et verrouillage

**Files:** Modify `backend/apps/work/services/timesheets.py`, `backend/apps/work/services/labor.py` ; Test `backend/apps/work/tests/test_timesheets_workflow.py`.

**Interfaces — Produces:** `save_line(sheet, *, actor, day, kind, hours, comment)`, `delete_line(line, *, actor)`, `submit(sheet, *, actor)`, `validate(sheet, *, actor)`, `reject(sheet, *, actor, comment)`, `reopen(sheet, *, actor)` ; `timesheets.locked(employee, at: datetime) -> bool` appelé par `start_timer`, `add_time_entry`, `update_time_entry`, `delete_time_entry` (code `week_locked`).

- [ ] Tests : soumission avant vendredi refusée ; chronomètre en cours refusé ; total et dépassement figés ; pointage refusé dans une semaine soumise, accepté après refus ; chef d'équipe valide son équipe, pas une autre ; responsable rouvre ; `revalue_labor_costs` inchangé sur une semaine validée.
- [ ] Échec → code → vert (+ tests existants de `labor`).

### Task 3: API et widget

**Files:** Create `backend/apps/work/api/timesheets.py` ; Modify `config/api_v1.py`, `analytics/widgets.py` (`timesheets_to_validate`, `my_time` + état), `ROLE_DEFAULTS["team_leader"]` (+ tests de listes exactes) ; Test `backend/apps/work/tests/test_timesheets_api.py`.

**Interfaces — Produces:** `GET /timesheets/?employee=&status=&week=&to_validate=true` ; `GET /timesheets/week/?employee=&week=` (feuille + semaine calculée, crée le brouillon à l'écriture seulement) ; `POST /timesheets/{id}/lines/`, `DELETE /timesheets/{id}/lines/{lid}/` ; `POST /timesheets/{id}/submit|validate|reject|reopen/` ; `POST /timesheets/open/` `{employee, week}` → feuille brouillon.

- [ ] Tests : technicien lit et saisit la sienne ; aucune clé `cost`/`rate` dans les réponses ; chef d'équipe valide ; Direction 403.
- [ ] Échec → code → vert ; schéma validé.

### Task 4: Indicateurs d'équipe et individuels

**Files:** Create `backend/apps/analytics/team_indicators.py`, `backend/apps/analytics/api/team_indicators.py` ; Modify `core/system_roles.py` (`analytics.view_individual_indicators`, exclu du « tout lire ») ; Test `backend/apps/analytics/tests/test_team_indicators.py`.

**Interfaces — Produces:** `team_indicators(user, *, site_id, start, end) -> list[{team, name, occupancy, preventive_share, corrective_share, actual_hours, planned_hours, actual_vs_planned}]` ; `individual_indicators(employee, *, start, end) -> dict` (mêmes mesures) ; `GET /team-indicators/?site=&from=&to=` ; `GET /employees/{id}/indicators/?from=&to=`.

- [ ] Tests : chiffres sur un jeu réduit ; chef d'équipe ne voit que son équipe ; indicateurs individuels refusés au chef d'équipe et à la Direction.
- [ ] Échec → code → vert.

### Task 5: Écrans

**Files:** Create `frontend/src/features/timesheets/{api.ts, TimesheetsPage.tsx, WeekSheet.tsx, timesheets.test.tsx}`, `frontend/src/features/kpis/TeamIndicators.tsx`, `frontend/src/features/employees/IndividualIndicators.tsx` ; Modify router (`/timesheets`), Sidebar, ActivityTab, KpiPage, WidgetCard, locales, fixtures.

- [ ] Tests Vitest : saisir une ligne hors OT et soumettre ; chef d'équipe refuse avec motif ; indicateurs individuels absents sans droit.
- [ ] Code ; tsc, eslint, vitest du dossier.

### Task 6: Jeu

**Files:** Create `backend/apps/work/seed_timesheets.py` (enregistré à la fin) ; Test `backend/apps/work/tests/test_seed_timesheets.py`.

- [ ] Tests : quatre dernières semaines, validées sauf une refusée et une soumise ; rejouable.
- [ ] Code ; vert.
