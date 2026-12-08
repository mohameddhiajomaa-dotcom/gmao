# Lot 24.3 « Espace personnel, données personnelles et API ERP » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mon espace (SPEC 9.11), export et anonymisation d'une personne (SPEC 9.12, règle 17), clés d'API et réception des coûts horaires de l'ERP.

**Architecture:** `GET /me/space/` (app `work`, lit `people`) ; `people/services/privacy.py` (export JSON, anonymisation) ; `core` : `IntegrationClient`, `IntegrationKeyAuthentication` (seulement sur les routes d'intégration), `HasIntegrationScope` ; `people/api/erp.py` ; écrans Mon espace, boutons de la fiche (onglet Données sensibles), Administration › Clés d'API.

**Tech Stack:** Django 5 + DRF, pytest ; React + TS, Vitest + MSW.

**Spec:** `docs/superpowers/specs/2026-11-22-lot24-formations-temps-espace-personnel-design.md` (choix 14 à 18).

## Global Constraints

- Mon espace et l'export ne montrent aucun coût d'OT ; l'export contient les données sensibles et est journalisé.
- Une clé d'API n'ouvre que les routes d'intégration de sa portée ; seule l'empreinte est stockée.
- Aucun commit Git ; commandes backend dans Docker.

## Review Focus

- Compte sans fiche du personnel : Mon espace vide, pas d'erreur.
- Clé révoquée, clé fausse, clé d'une autre portée, clé utilisée sur `/employees/` : refus.
- Même envoi ERP deux fois : aucun changement au second.
- Anonymisation d'une personne active ou chef d'équipe : refusée ; matricule mal retapé : refusé.
- Revalorisation après anonymisation : coûts passés inchangés.

---

### Task 1: Mon espace

**Files:** Create `backend/apps/work/api/me_space.py`, `frontend/src/features/me/{api.ts, MySpacePage.tsx, my-space.test.tsx}` ; Modify `config/api_v1.py`, router (`/me`), Sidebar (« Mon espace »), locales ; Test `backend/apps/work/tests/test_me_space.py`.

**Interfaces — Produces:** `GET /me/space/` → `{employee: {...}|null, work_orders[], assignments[], on_call[], week: {week_start, hours, timesheet_status}, skills[], certifications[], trainings[], ppe[]}`.

- [ ] Tests : technicien voit ses données, aucune clé de coût ; compte sans fiche → `employee: null`.
- [ ] Échec → code → vert ; Vitest.

### Task 2: Export et anonymisation

**Files:** Create `backend/apps/people/services/privacy.py` ; Modify `people/api/employees.py` (actions `export`, `anonymize`), `people/models/employees.py` (`anonymized_at`, migration people 0012), `core/system_roles.py` (`people.export_employee_data`, `people.anonymize_employee` : RH), `work/management/commands/revalue_labor_costs.py` (ignore les anonymisés), front (onglet Données sensibles : « Exporter les données », « Anonymiser ») ; Test `backend/apps/people/tests/test_privacy.py`.

**Interfaces — Produces:** `privacy.export(employee, *, viewer, remote_addr=None) -> dict` ; `privacy.anonymize(employee, *, actor, confirmation, remote_addr=None) -> Employee` ; `GET /employees/{id}/export/` (fichier JSON) ; `POST /employees/{id}/anonymize/` `{confirmation}`.

- [ ] Tests : export complet et journalisé, refusé au responsable méthodes ; anonymisation : préconditions, effets (fiche, compte, sensibles, documents, commentaires, EPI, badge, numéros d'habilitation, « signé par », audit), gardés (pointages, compétences), journal ; revalorisation ignorée.
- [ ] Échec → code → vert ; Vitest.

### Task 3: Clés d'API et ERP

**Files:** Create `backend/apps/core/models/integrations.py`, `backend/apps/core/integration_auth.py`, `backend/apps/core/api/integrations.py`, `backend/apps/people/api/erp.py`, `frontend/src/features/integrations/{api.ts, IntegrationClientsPage.tsx, integrations.test.tsx}` ; Modify `core/models/__init__.py` (migration core 0032), `config/api_v1.py`, `config/settings/base.py` (débit `integration`), router (`/administration/integrations`), menu Administration ; Test `backend/apps/core/tests/test_integration_clients.py`, `backend/apps/people/tests/test_erp_rates.py`.

**Interfaces — Produces:** `IntegrationClient(organisation, name, key_prefix, key_hash, scopes, last_used_at, is_active, revoked_at)` ; `integrations.create_client(organisation, *, name, scopes, actor) -> (client, key)` ; `integrations.revoke(client, *, actor)` ; `/integration-clients/` (liste, création → `key` une fois, `POST {id}/revoke/`) ; `PUT /integrations/erp/labor-rates/` `{labor_rates: [{trade, category, hourly_cost, valid_from}], employee_rates: [{employee, hourly_cost, valid_from}]}` → `{created, updated, unchanged}`.

- [ ] Tests : clé affichée une fois, empreinte seule ; refus (fausse, révoquée, mauvaise portée, autre route) ; envoi appliqué puis rejoué sans changement ; ligne en erreur → 400, rien appliqué ; personne retrouvée par `external_ref` puis matricule.
- [ ] Échec → code → vert ; Vitest.

### Task 4: Livraison du lot 24

- [ ] E79 dans `00-synthese.md`, § 5.5 lot 24 « Livré », notes « Livré au lot 24 » dans 02, 03, 04 ; README (lot 24, parcours) ; CLAUDE.md.
- [ ] Vérification complète : ruff, format, makemigrations --check, spectacular, pytest complet seul ; tsc, eslint, prettier, build, Vitest complet seul ; seed_demo ×2 ; essai à blanc (formation réussie, feuille soumise et validée puis pointage refusé, deux envois ERP, une anonymisation).
