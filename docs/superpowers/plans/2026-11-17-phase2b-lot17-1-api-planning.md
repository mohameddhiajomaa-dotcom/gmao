# Lot 17.1 « API du planning » — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (exécution native). Pas de commit (le dossier n'est pas un dépôt Git).

**Goal:** exposer le backlog, les événements du planning, l'affectation par glisser-déposer, les candidats (affectation intelligente), la charge et la capacité et la liste « à réaffecter ».

**Architecture:** `work/services/planning.py` (calculs, lecture) et `work/api/planning.py` (vues `APIView` sous `/planning/`) ; écriture toujours par `labor.save_assignment` ; capacité et disponibilité par `people.services.availability`.

**Tech Stack:** Django 5/DRF, PostgreSQL, pytest.

**Spec:** `docs/superpowers/specs/2026-11-17-lot17-planning-affectation-design.md` ; SPEC § 8, § 9.9 ; 03 § 12.

## Global Constraints

- Code en anglais, messages en français (gettext) ; commandes `docker compose run --rm -e RUN_MIGRATIONS=0 backend …` ; aucun commit ; écart E53.

## Review Focus

1. Chef d'équipe : ni événements, ni candidats, ni affectation hors de son équipe (404/403).
2. Créneau à cheval sur deux jours ou poste de nuit : disponibilité calculée sur les postes qui chevauchent.
3. Fenêtre trop longue (> 62 jours pour les événements, > 8 semaines pour la charge) : 400.
4. Glisser un OT clôturé ou annulé : refusé (`ensure_editable`).
5. Personne absente sur le créneau : affectation enregistrée avec avertissement, candidat marqué indisponible.

---

### Task 1: Backlog, événements et à réaffecter

**Files:** Create `work/services/planning.py`, `work/api/planning.py`, `work/tests/test_planning.py` ; Modify `config/api_v1.py`.

**Interfaces — Produces:**
- `planner_scope(user, site_id) -> tuple[bool, set]` (planificateur du site ? équipes menées)
- `backlog(user, *, site_id, team_id=None, trade_id=None) -> list[dict]` (`id, code, title, priority, wo_type_label, asset_code, site, team, team_name, due_date, base_state, hours_to_plan, trades: [{trade, code, name, hours}]`)
- `events(user, *, site_id, start: date, end: date, team_id=None) -> dict` (`resources`, `assignments`, `absences`, `on_call`, `holidays`, `overloads`)
- `to_reassign(user, *, site_id) -> list[dict]`
- `GET /planning/backlog/`, `GET /planning/events/`, `GET /planning/to-reassign/`

- [ ] Tests : backlog = OT approuvé sans créneau (heures estimées), affectation sans créneau (ses heures), OT entièrement planifié absent, OT clôturé absent ; événements : affectation planifiée, absence, astreinte, jour férié, ressources du site ; chef d'équipe limité à son équipe ; technicien refusé (403) ; fenêtre > 62 jours → 400.
- [ ] Échouer, implémenter, passer.

### Task 2: Affectation par glisser-déposer

**Interfaces — Produces:** `schedule(work_order, *, user, employee, start, end, assignment=None, override_reason="") -> tuple[WorkOrderAssignment, list[str]]` ; `POST /planning/assignments/` `{work_order, employee, start, end, override_reason?}` ; `PATCH /planning/assignments/{id}/` `{employee?, start, end, override_reason?}` → `{assignment, warnings}`.

- [ ] Tests : dépôt remplit l'affectation sans créneau du métier de la personne ; sinon crée (métier principal, heures = durée) ; OT « Approuvé » → « Planifié » et `planned_start`/`planned_end` ; déplacement d'un événement ; règle 13 en blocage → 400 avec les manques, puis forçage motivé ; personne absente → avertissement ; OT clôturé → refus ; chef d'équipe : OT d'une autre équipe → 403.
- [ ] Échouer, implémenter, passer.

### Task 3: Candidats et charge / capacité

**Interfaces — Produces:** `candidates(work_order, *, user, start, end, trade=None) -> list[dict]` (`employee, name, team_name, ok, issues: [{kind, message}], load_hours, capacity_hours`) ; `load_capacity(user, *, site_id, start, weeks, team_id=None) -> dict` (`weeks`, `rows: [{week, trade, code, name, load, capacity}]`, `backlog: [{trade, code, name, hours}]`) ; `GET /planning/candidates/`, `GET /planning/load-capacity/`.

- [ ] Tests : candidat qui remplit tout en tête ; absent → `AVAILABILITY` ; déjà affecté sur un créneau qui chevauche → `AVAILABILITY` ; hors poste → `AVAILABILITY` ; habilitation exigée manquante → `CERTIFICATION` ; tri par charge ; charge et capacité d'une semaine pour un métier ; > 8 semaines → 400.
- [ ] Échouer, implémenter, passer ; ruff, schéma, suite complète du module `work`.
