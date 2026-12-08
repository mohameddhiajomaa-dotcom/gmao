# Lot 23.1 « EPI, accueils sécurité et intervenants externes » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task (exécution native ; aucun commit).

**Goal:** Dotations EPI et accueils sécurité avec alertes, profils des intervenants externes, règle 14 à l'affectation, écrans de la fiche personnel et du tiers, accueils dans « Habilitations à renouveler » avec export, widgets RH et HSE, jeu.

**Architecture:** modèles `apps/people/models/safety.py` ; services `apps/people/services/safety.py` (dotations, renouvellement, accueils, profils, alertes, validité) ; règle 14 dans `apps/work/services/requirements.py` et `labor._apply_requirements` ; API `apps/people/api/safety.py` ; front `features/safety/`.

**Tech Stack:** Django 5 + DRF, Celery beat, pytest ; React + TypeScript, TanStack Query, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-21-lot23-securite-intervenants-design.md` (choix 1 à 4, 6 à 9).

## Global Constraints

- Règle 14 : externe sans accueil valide sur le site de l'OT à la date du créneau → refus dans les modes BLOCK et WARN, aucun forçage.
- Alertes : 30 jours et jour J, une fois chacune (`alerts_sent`), à la personne et à son responsable, par la tâche quotidienne existante.
- Données sensibles et coûts : jamais exposés au rôle HSE.
- i18n FR/EN ; aucun commit ; pytest et Vitest jamais en même temps.

## Review Focus

1. Accueil valide sur un autre site que celui de l'OT : refusé.
2. Accueil qui expire entre aujourd'hui et la date du créneau : contrôle à la date du créneau.
3. Forçage motivé d'un planificateur en mode BLOCK : la règle 14 reste un refus.
4. « Renouveler » deux fois de suite : pas de doublon ouvert.
5. HSE : lit la fiche professionnelle, jamais les données sensibles.

---

### Task 1: Modèles, droits, migrations

**Files:** Create `apps/people/models/safety.py`, `apps/people/tests/test_safety_models.py` ; Modify `models/__init__.py`, `apps/core/system_roles.py`, migration `people/00xx_lot23_safety`.

**Interfaces — Produces:** `PpeIssue(employee, ppe_type → LookupValue, size, quantity=1, issued_on, renewal_due_on, returned_on null, replaced_by null, notes, alerts_sent)` ; `SafetyInduction(employee, site, completed_on, valid_until, conducted_by → Employee null, notes, alerts_sent)` ; `ExternalWorkerProfile(employee OneToOne, prevention_plan_ref, prevention_plan_valid_until, intervention_start, intervention_end, access_badge, notes)`. Droits : `SAFETY_PEOPLE_READ` (view ppeissue, safetyinduction, externalworkerprofile), `SAFETY_PEOPLE_ALL` ; responsable maintenance, RH, HSE : ALL ; méthodes, chef d'équipe, technicien : READ ; HSE : `people.view_employee` en plus.

- [ ] **Step 1 (RED)** `test_permissions_by_role` (RH et HSE : add_ppeissue ; technicien : view sans add ; magasinier : rien ; HSE : view_employee mais pas view_sensitive…).
- [ ] **Step 2–4:** FAIL → modèles et droits → PASS.

### Task 2: Services (dotations, renouvellement, accueils, profils, validité, alertes)

**Files:** Create `apps/people/services/safety.py`, `tests/test_safety_services.py` ; Modify `apps/people/tasks.py` (la tâche quotidienne appelle aussi `safety.send_alerts`), `apps/core/models/notifications.py` (`EventType.SAFETY_EXPIRING`).

**Interfaces — Produces:** `issue_ppe(employee, *, ppe_type, size="", quantity=1, issued_on=None, renewal_due_on=None, notes="", actor) -> PpeIssue` ; `renew_ppe(issue, *, actor, issued_on=None, renewal_due_on=None) -> PpeIssue` (refus si déjà rendue) ; `return_ppe(issue, *, actor, returned_on=None)` ; `save_induction(induction, *, actor) -> SafetyInduction` (valable jusqu'au ≥ fait le ; défaut + 12 mois) ; `induction_valid(employee, site_id, on) -> bool` ; `save_external_profile(employee, *, actor, **fields)` (sous-traitant seulement ; fin ≥ début) ; `send_alerts(today=None) -> int`.

- [ ] **Step 1 (RED)** : `test_issue_defaults_renewal_to_twelve_months` ; `test_renew_closes_previous_and_refuses_twice` ; `test_induction_valid_on_its_site_and_dates` ; `test_external_profile_only_for_subcontractors` ; `test_alerts_sent_once_per_threshold`.
- [ ] **Step 2–4:** FAIL → implémentation → PASS.

### Task 3: Règle 14 et manques des externes

**Files:** Modify `apps/work/services/requirements.py`, `apps/work/services/labor.py` ; Create `apps/work/tests/test_rule_14.py`.

**Interfaces — Produces:** `requirements.check_assignment_detailed` ajoute `("INDUCTION", …)` (règle 14), `("PERIOD", …)`, `("PREVENTION_PLAN", …)` pour un sous-traitant ; `requirements.BLOCKING_KINDS = ("INDUCTION",)` ; `labor._apply_requirements` refuse tout manque bloquant quel que soit le mode et le motif.

- [ ] **Step 1 (RED)** : `test_external_without_induction_refused_in_block_and_warn` ; `test_override_reason_does_not_unlock_rule_14` ; `test_induction_on_another_site_refused` ; `test_induction_checked_at_slot_date` ; `test_internal_staff_not_concerned` ; `test_period_and_plan_are_mode_controlled` ; `test_candidates_flag_missing_induction`.
- [ ] **Step 2–4:** FAIL → implémentation → PASS ; tests existants du planning et des affectations verts.

### Task 4: API

**Files:** Create `apps/people/api/safety.py`, `tests/test_safety_api.py` ; Modify `config/api_v1.py`, `apps/people/api/certifications.py` (export de la liste à renouveler avec les accueils), serializer des employés (`external_profile`, `induction_ok`).

**Routes :** `/ppe-issues/` (filtres `employee`, `due_within`, `open`) + `POST /ppe-issues/{id}/renew/`, `/return/` ; `/safety-inductions/` (filtres `employee`, `site`, `expiring_within`) ; `GET/PUT /employees/{id}/external-profile/` ; `GET /companies/{id}/external-workers/` ; `GET /certifications/to-renew/` (habilitations, aptitudes, accueils ; `?format=xlsx` export).

- [ ] **Step 1 (RED)** : `test_hr_issues_and_renews_ppe` ; `test_technician_reads_own_only` ; `test_hse_reads_professional_sheet_not_sensitive` ; `test_external_profile_endpoint` ; `test_company_external_workers` ; `test_to_renew_lists_inductions_and_exports`.
- [ ] **Step 2–4:** FAIL → implémentation, schéma sans avertissement → PASS.

### Task 5: Widgets

**Files:** Modify `apps/analytics/widgets.py` (accueils dans `expiring_certifications`, widget `ppe_renewals`, modèles `hr` et `hse`), `api/dashboard.py` (types `employee` déjà présent), tests de référence (`test_dashboard`).

- [ ] **Step 1 (RED)** `test_ppe_renewals_widget`, `test_expiring_certifications_counts_inductions`, mises à jour des modèles RH et HSE → FAIL → implémentation → PASS.

### Task 6: Écrans

**Files:** Create `frontend/src/features/safety/{api.ts,labels.tsx,EmployeeSafetyTab.tsx,ExternalProfileTab.tsx,CompanyWorkersTab.tsx,safety.test.tsx}` ; Modify `EmployeePage.tsx`, `CompanyPage.tsx`, `CertificationsPage.tsx` (accueils et export), `WidgetCard.tsx`, locales, `test/fixtures.ts`.

- [ ] Tests : `remet un EPI et le renouvelle`, `enregistre un accueil sécurité`, `montre le profil externe et les intervenants du tiers`, `refus de la règle 14 affiché tel quel` (boîte d'affectation existante).

### Task 7: Jeu de démonstration

**Files:** Create `apps/people/seed_safety.py` (`seed_safety_inductions` avant le planning, `seed_safety` à la fin), test ; Modify `apps/purchasing/apps.py` (enregistrements).

- [ ] `test_seed_safety_twice` ; `seed_demo` ×2.
