# Lot 23.2 « Incidents et presque-accidents » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task (exécution native ; aucun commit).

**Goal:** Déclarer un incident ou un presque-accident (depuis un OT ou hors OT), l'analyser et le clore, le retrouver sur l'OT, la personne concernée et une page dédiée.

**Architecture:** modèle `apps/work/models/incidents.py` ; service `apps/work/services/incidents.py` ; API `apps/work/api/incidents.py` ; front `features/safety/incidents/`.

**Tech Stack:** Django 5 + DRF, pytest ; React + TypeScript, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-21-lot23-securite-intervenants-design.md` (choix 5 à 7, 9).

## Global Constraints

- Aucun champ médical ni de blessure ; rappel à la saisie.
- Analyse : causes et actions correctives exigées ; clôture depuis « analysé ».
- Déclarer : `work.add_safetyincident` ; analyser et clore : `work.change_safetyincident` ; périmètre par site.

## Review Focus

1. Un technicien déclare sur son OT mais ne peut ni analyser ni clore.
2. Incident hors OT : site obligatoire, équipement du site.
3. Personnes concernées d'un autre site : refusées.
4. Clôture sans analyse : refusée.
5. L'incident apparaît sur l'OT et sur la fiche de chaque personne concernée.

---

### Task 1: Modèle, numérotation, droits

**Files:** Create `apps/work/models/incidents.py`, `apps/work/tests/test_incidents.py` ; Modify `models/__init__.py`, `apps/core/models/numbering.py` (`INCIDENT`), `reference_data.py` (`INC-{YYYY}-{SEQ:5}`), `system_roles.py` (`INCIDENT_DECLARE`, `INCIDENT_MANAGE`), migrations work et core.

**Interfaces — Produces:** `SafetyIncident(organisation, site, code, work_order null, asset null, incident_type NEAR_MISS/INCIDENT, severity LOW/MEDIUM/HIGH, occurred_at, declared_by → User, involved M2M Employee, description, immediate_actions, status OPEN/ANALYSED/CLOSED, causes, corrective_actions, analysed_at, analysed_by, closed_at, closed_by)`.

### Task 2: Service

**Interfaces — Produces:** `incidents.declare(*, user, site=None, work_order=None, asset=None, incident_type, severity, occurred_at, description, immediate_actions="", involved=()) -> SafetyIncident` ; `incidents.analyse(incident, *, user, causes, corrective_actions)` ; `incidents.close(incident, *, user)` ; `incidents.reopen(incident, *, user)`.

- [ ] **Step 1 (RED)** : `test_declare_from_work_order_takes_site_and_asset` ; `test_declare_without_work_order_needs_site` ; `test_involved_people_must_be_of_the_site` ; `test_close_needs_analysis` ; `test_rights_declare_vs_manage`.

### Task 3: API et écrans

Routes `/safety-incidents/` (filtres `status`, `work_order`, `employee`, `site`, `incident_type`), `POST /safety-incidents/{id}/analyse/`, `/close/`, `/reopen/`. Front : section « Incidents » de l'onglet Sécurité de l'OT (déclarer, liste), page « Incidents » (menu), fiche (analyse, clôture), incidents de la personne dans l'onglet « EPI et sécurité ». Tests API et Vitest.

### Task 4: Jeu et livraison

Trois incidents liés à des OT (presque-accident ouvert, incident analysé, incident clos) ; E78, README, CLAUDE.md, notes 02/03/04 ; vérification complète.
