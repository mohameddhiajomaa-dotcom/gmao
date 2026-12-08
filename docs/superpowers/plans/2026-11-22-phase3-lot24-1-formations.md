# Lot 24.1 « Formations et règle 20 » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** plan de formation annuel alimenté par les écarts de la matrice, historique des formations, règle 20 (une formation réussie met à jour la compétence ou crée l'habilitation).

**Architecture:** app `people` : modèles `Training`, `TrainingParticipation`, `TrainingBudget` ; services `people/services/trainings.py` (règle 20 via `skills.set_level` et `certifications.save_certification`) ; fonction partagée des écarts `skills.skill_gaps(employees)` réutilisée par le widget `training_needs` ; API DRF ; écran « Formations » (onglets Plan et Formations) et section « Formations » de l'onglet Compétences de la fiche.

**Tech Stack:** Django 5 + DRF, pytest ; React + TS, TanStack Query, Vitest + MSW.

**Spec:** `docs/superpowers/specs/2026-11-22-lot24-formations-temps-espace-personnel-design.md` (choix 1 à 5, 19, 20).

## Global Constraints

- Code en anglais, interface FR/EN, échanges en français ; aucun commit Git.
- Commandes backend : `docker compose run --rm -e RUN_MIGRATIONS=0 backend <commande>` ; base de test `postgres`.
- Montants en TND, `Decimal` à 3 décimales ; dates dans le fuseau du site.
- Droits contrôlés dans l'API (règle 18) ; portée par site (`SiteScopedViewSet`, `visible_employees`).

## Review Focus

- Validation « réussi » d'une personne déjà au-dessus du niveau visé : le niveau ne baisse pas.
- Validation d'une participation d'une formation prévue ou annulée : refusée.
- Personne d'un autre site ajoutée à une formation : refusée.
- Technicien : ne voit que ses participations ; chef d'équipe : celles de son équipe.
- Budget : les formations annulées ne comptent pas.

---

### Task 1: Modèles et droits

**Files:** Create `backend/apps/people/models/trainings.py` ; Modify `backend/apps/people/models/__init__.py`, `backend/apps/core/system_roles.py`, `backend/apps/people/apps.py` (audit) ; migration `people 0011_lot24_trainings` ; Test `backend/apps/people/tests/test_trainings_models.py`.

**Interfaces — Produces:** `TrainingStatus` (PLANNED, DONE, CANCELLED), `TrainingResult` (PENDING, PASSED, FAILED, ATTENDED) ; `Training(organisation, site, title, provider→Company null, provider_name, plan_year, starts_on, ends_on null, duration_hours, cost, status, skill null, target_level null, certification_type null, notes)` ; `TrainingParticipation(training, employee, result, evaluation null 1..5, comment, validated_by, validated_at, applied: str)` unique (training, employee) ; `TrainingBudget(organisation, site, year, amount)` unique (site, year). Droits : `TRAINING_READ`/`TRAINING_ALL` alignés sur les compétences ; `people.validate_trainingparticipation`.

- [ ] Test : contraintes (évaluation 1..5, niveau visé 1..4 si compétence, fin ≥ début, unicité participation et budget) et droits (RH et responsable : ajout ; technicien : lecture ; magasinier : rien ; Direction : lecture).
- [ ] Lancer : échec (ImportError).
- [ ] Modèles, migration, rôles.
- [ ] Lancer : vert.

### Task 2: Services et règle 20

**Files:** Create `backend/apps/people/services/trainings.py` ; Modify `backend/apps/people/services/skills.py` (`skill_gaps`), `backend/apps/analytics/widgets_2b.py` (`training_needs` utilise `skill_gaps`) ; Test `backend/apps/people/tests/test_trainings_services.py`.

**Interfaces — Produces:** `save_training(training, *, actor)`, `cancel(training, *, actor)`, `complete(training, *, actor)` (→ DONE), `add_participants(training, employees, *, actor) -> list`, `remove_participant(participation, *, actor)`, `validate(participation, *, actor, result, evaluation=None, comment="") -> TrainingParticipation`, `plan(user, *, site_ids, year) -> dict` (`needs`, `trainings`, `budget`, `committed`), `skills.skill_gaps(employees) -> list[dict(employee, skill, level, target)]`.

- [ ] Tests : réussi → compétence max(actuel, visé) ; réussi au-dessus → inchangé ; échoué → rien ; réussi avec habilitation → habilitation créée (expiration selon validité) même si une valide existe ; formation non réalisée → refus ; deuxième validation → refus ; participant d'un autre site → refus ; plan : besoins couverts / non couverts, budget hors annulées ; widget `training_needs` inchangé.
- [ ] Lancer : échec.
- [ ] Services.
- [ ] Lancer : vert (+ tests du widget du lot 14.1).

### Task 3: API

**Files:** Create `backend/apps/people/api/trainings.py` ; Modify `backend/config/api_v1.py`, `backend/config/settings/base.py` (énumérations) ; Test `backend/apps/people/tests/test_trainings_api.py`.

**Interfaces — Produces:** `/trainings/` (filtres `site`, `year`, `status`, `employee`, `skill`) + `POST /trainings/{id}/complete/`, `/cancel/` ; `GET|POST /trainings/{id}/participants/` (POST `{"employees": [...]}`), `DELETE /trainings/{id}/participants/{pid}/`, `POST /trainings/{id}/participants/{pid}/validate/` ; `/training-budgets/` ; `GET /training-plan/?year=&site=` ; `GET /training-participations/?employee=` (historique d'une personne).

- [ ] Tests : RH crée, inscrit, termine, valide (règle 20 visible dans `applied`) ; technicien 403 en écriture et ne lit que les siennes ; plan avec budget.
- [ ] Lancer : échec. Code. Vert ; `spectacular --validate --fail-on-warn`.

### Task 4: Écrans

**Files:** Create `frontend/src/features/trainings/{api.ts, TrainingsPage.tsx, TrainingPlanTab.tsx, TrainingDialog.tsx, EmployeeTrainings.tsx, trainings.test.tsx}` ; Modify `router.tsx` (`/trainings`), `Sidebar.tsx` (« Formations »), onglet Compétences de la fiche, locales, fixtures.

- [ ] Tests Vitest : plan (besoin non couvert, budget) ; fiche formation : inscrire, valider « Réussi » → POST validate.
- [ ] Code ; tsc, eslint, vitest du dossier.

### Task 5: Widget et jeu

**Files:** Modify `backend/apps/analytics/widgets_2b.py` (`upcoming_trainings`), `ROLE_DEFAULTS["hr"]` (+ tests de listes exactes) ; Create `backend/apps/people/seed_trainings.py` (enregistré à la fin) ; Test `backend/apps/people/tests/test_seed_trainings.py`.

- [ ] Tests : widget ; jeu rejouable ; besoins de formation inchangés par le jeu.
- [ ] Code ; vert.
