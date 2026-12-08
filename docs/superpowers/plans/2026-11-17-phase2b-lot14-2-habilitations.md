# Phase 2B — Lot 14.2 : Habilitations, aptitude et règle 13 — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Lot 14 lancé le 2026-11-17 (« lancer lot 14 ») ; conception : [lot 14](../specs/2026-11-17-lot14-competences-habilitations-design.md) (décisions 5 à 9). Second plan du lot, après 14.1.

**Goal:** Types d'habilitation paramétrables, habilitations des personnes avec justificatif, aptitude médicale (statut et validité, accès journalisé), alertes à 60 et 30 jours, exigences d'un OT (habilitations, compétences, formation machine) et contrôle de l'affectation (règle 13) en blocage ou avertissement avec forçage justifié et historisé.

**Architecture:** `people/models/certifications.py` (`CertificationType`, `Certification`, `MedicalFitness`), services `people/services/certifications.py` (enregistrement, `valid_on`, alertes), tâche quotidienne `people.tasks.certification_alerts`. Exigences sur l'OT dans `work` (`WorkOrder.required_certifications` M2M, `requires_machine_qualification`, `WorkOrderRequiredSkill`), contrôle dans `work/services/requirements.py` (`check_assignment`) appelé par `labor.save_assignment`.

**Spec:** conception du lot 14 ; SPEC 9.5, règle 13 ; conception 02 § 11 et OT (`WorkOrderRequiredSkill`, habilitations requises, `requires_machine_qualification`, `WorkOrderAssignment.checks`, `check_result`, `override_reason`, `overridden_by`), table des règles (« Mode `BLOCK` (défaut) : affectation refusée. Mode `WARN` : acceptée avec avertissement, forçage justifié et historisé »), 03 (`/certification-types/`, `/certifications/?expiring_within=`, `/employees/{id}/medical-fitness/`, `/work-orders/{id}/required-skills/` · `/required-certifications/`), 04 (onglet Habilitations, « Habilitations à renouveler », accueil du technicien et du chef d'équipe).

## Global Constraints

- SPEC 9.5 : « Pour chaque habilitation : date d'obtention, date d'expiration, organisme, justificatif scanné. Aptitude médicale : uniquement le statut et sa date de validité, sans aucune donnée médicale. Alertes 60 et 30 jours avant expiration, envoyées à la personne et à son responsable. »
- Règle 13 : « Une habilitation absente ou expirée retire automatiquement la personne de la liste des intervenants possibles pour les OT qui l'exigent. Le contrôle est paramétrable (blocage ou avertissement) ; tout forçage est justifié et historisé. »
- Conventions des lots précédents.

## Décisions du plan

1. Types : `code` unique dans l'organisation, `category` (`ELECTRICAL`, `VEHICLE`, `HEIGHT`, `ATEX`, `FIRST_AID`, `HOT_WORK`, `OTHER`), `standard_ref`, `validity_months` (expiration proposée à la saisie), `alert_days` (défaut `[60, 30]`). Jeu de base créé à la demande (`POST /certification-types/defaults/`) et par le jeu de démonstration : B0, B1V, B2V, BR, BC, H0 (NF C 18-510), CACES R489, travail en hauteur, ATEX, SST, permis de feu.
2. `Certification` : `number`, `obtained_on`, `expires_on` (nullable = sans fin), `issuing_body`, suppression logique ; justificatif = documents joints (cible `people.certification`, droits de la fiche) ; `alerts_sent` (liste des seuils déjà notifiés, remise à zéro si `expires_on` change).
3. `MedicalFitness` (une par personne) : `FIT` / `FIT_WITH_RESTRICTIONS` / `UNFIT`, `valid_until` ; lecture `people.view_medicalfitness` (RH, responsable), écriture RH ; chaque lecture et écriture va au journal des accès aux données personnelles ; hors du journal d'audit général ; hors règle 13 (la règle parle d'habilitations) ; dans la liste à renouveler et les alertes.
4. Alertes : tâche quotidienne 7 h 15 ; pour chaque habilitation de personne active dont l'expiration est dans `alert_days` jours (ou passée le jour même), notification `CERT_EXPIRING` à la personne et à son responsable hiérarchique (comptes liés), une fois par seuil.
5. Exigences d'un OT : `GET/PUT /work-orders/{id}/requirements/` `{certification_types: [uuid], skills: [{skill, min_level}], machine_qualification: bool}` (droit de modifier l'OT).
6. Contrôle à l'affectation d'un intervenant (création ou changement d'intervenant ou de créneau) : habilitation valide à la date du créneau (sinon aujourd'hui) pour chaque type exigé ; niveau ≥ minimum pour chaque compétence exigée ; si exigé, formation « Autorisé » valide sur la machine racine de l'OT. Mode `Organisation.settings["certification_control"]` : `BLOCK` (défaut) → `ValidationError({"employee": [messages…]})` avec le code `requirements_not_met`, sauf si la requête porte `override_reason` (non vide) et que l'utilisateur a `work.plan_workorder` sur le site → enregistré `OVERRIDDEN` ; `WARN` → enregistré `WARNING` avec les messages en avertissements (le motif est facultatif, gardé s'il est donné). Champs `checks` (liste des manques), `check_result` (`OK`, `WARNING`, `OVERRIDDEN`), `override_reason`, `overridden_by` ; historisés par le journal d'audit de l'affectation.
7. Mode lisible et modifiable par `GET/PUT /certification-types/control/` (écriture : rôle valable sur tous les sites).
8. Widgets : `expiring_certifications` « Habilitations à renouveler » : 60 jours et expirées ; le technicien voit les siennes, le chef d'équipe son équipe, le responsable et les RH leur(s) site(s) ; ajouté aux modèles technicien, chef d'équipe, responsable maintenance et RH.

## Review Focus

- **Habilitation qui expire pendant le créneau** : le contrôle prend la date du créneau, pas aujourd'hui → test tâche 3.
- **Changement d'intervenant sur une affectation forcée** : le forçage ne se reporte pas, le contrôle reprend → test tâche 3.
- **Alerte envoyée deux fois le même jour ou au même seuil** : une seule → test tâche 2.
- **Personne sans compte ou sans responsable** : pas d'erreur, notification aux comptes existants → test tâche 2.
- **Aptitude médicale lue par un chef d'équipe** : 403, aucune ligne de journal → test tâche 4.

---

### Task 1: Modèles, droits, services des habilitations et de l'aptitude

**Files:** Create `people/models/certifications.py`, migration, `people/services/certifications.py`, `work/tests/test_certifications.py` ; Modify `people/models/__init__.py`, `people/apps.py` (audit sauf `MedicalFitness`, cible de documents `Certification`), `core/system_roles.py`.

**Interfaces:** `CertificationType`, `Certification`, `MedicalFitness` (décisions 1 à 3) ; services `save_type`, `default_types(organisation, *, actor)` (idempotent), `save_certification(c, *, actor)` (droits : `people.add/change_certification` sur le site de la personne ; expiration proposée = obtention + `validity_months` si vide ; `alerts_sent` remis à zéro si l'expiration change), `delete_certification`, `valid_on(employee, cert_type, on) -> bool`, `set_fitness(employee, *, status, valid_until, viewer, remote_addr)` (journal), `read_fitness(employee, *, viewer, remote_addr)`.
- Rôles : `CERT_READ` (`view_certificationtype`, `view_certification`) pour responsable, méthodes, chef d'équipe, technicien, RH ; `CERT_ALL` (add/change/delete `certificationtype`, `certification`) pour responsable et RH ; `view_medicalfitness` responsable et RH, `change_medicalfitness` RH ; exclues de `VIEW_ALL` comme les autres données sensibles.

- [ ] Tests : `test_default_types_are_idempotent` ; `test_expiry_defaults_from_validity` ; `test_valid_on_dates` ; `test_alerts_reset_when_expiry_changes` ; `test_only_managers_and_hr_write` ; `test_fitness_is_logged` ; `test_roles`.

### Task 2: Alertes 60 et 30 jours

**Files:** Create `people/tasks.py` (ou complète), `work/tests/test_certification_alerts.py` ; Modify `config/settings/base.py` (beat 7 h 15).

**Interfaces:** `certifications.send_alerts(today=None) -> int` ; tâche `people.tasks.certification_alerts`.

- [ ] Tests : `test_alert_at_60_then_30_once_each` ; `test_alert_goes_to_person_and_manager` ; `test_inactive_or_deleted_are_skipped` ; `test_missing_accounts_do_not_fail` ; `test_fitness_alert`.

### Task 3: Exigences d'un OT et règle 13

**Files:** Modify `work/models/orders.py` (+ M2M, booléen), `work/models/execution.py` (`WorkOrderRequiredSkill`, champs de contrôle sur l'affectation), migration ; Create `work/services/requirements.py`, `work/tests/test_rule_13_requirements.py` ; Modify `work/services/labor.py`.

**Interfaces:** `requirements.set_requirements(wo, *, user, certification_types, skills, machine_qualification)` ; `requirements.check_assignment(work_order, employee, on) -> list[str]` ; `labor.save_assignment(assignment, *, user, override_reason="")` (décision 6) ; `control_mode(organisation) -> str`.

- [ ] Tests : `test_rule_13_blocks_without_certification` ; `test_rule_13_expired_on_slot_date` ; `test_rule_13_override_needs_reason_and_planner` (motif vide refusé ; technicien refusé ; responsable accepté → `OVERRIDDEN`, motif et auteur gardés) ; `test_rule_13_warn_mode_saves_with_warning` ; `test_rule_13_skill_and_machine_requirements` ; `test_rule_13_new_employee_rechecks` ; `test_no_requirement_is_ok`.

### Task 4: API

**Files:** Create `people/api/certifications.py`, `work/api/requirements.py`, `work/tests/test_certifications_api.py` ; Modify `config/api_v1.py`, `work/api/labor.py` (`override_reason` en écriture, `checks`, `check_result`, `override_reason`, `overridden_by_name` en lecture), `work/api/orders.py` (action `requirements`), `schema.yml`.

**Interfaces:** `/certification-types/` (+ `defaults`, `control`) ; `/certifications/` (personnes visibles ; filtres `employee`, `certification_type`, `expiring_within`, `expired`) ; `GET /certifications/renewals/?within=60` (habilitations et aptitudes à renouveler, triées par échéance, export CSV par `?format=csv`… non : liste JSON, export repoussé) ; `GET/PUT /employees/{id}/medical-fitness/` ; `GET/PUT /work-orders/{id}/requirements/`.

- [ ] Tests : `test_hr_records_a_certification_and_lists_renewals` ; `test_technician_sees_his_own` ; `test_medical_fitness_restricted_and_logged` ; `test_requirements_endpoint` ; `test_assignment_refused_then_forced_via_api` ; `test_control_mode_endpoint`.

### Task 5: Widget « Habilitations à renouveler »

**Files:** Modify `analytics/widgets.py`, `analytics/api/dashboard.py` (`kind` `certification`), `analytics/tests/test_dashboard.py` ; Create `work/tests/test_certification_widget.py`.

- [ ] Tests : technicien (les siennes), chef d'équipe (son équipe), RH (son périmètre) ; modèles par rôle.

### Task 6: Écrans

**Files:** Create `frontend/src/features/certifications/{api.ts,CertificationsPage.tsx,EmployeeCertificationsTab.tsx,CertificationDialog.tsx,CertificationTypesTab.tsx,MedicalFitnessSection.tsx,RequirementsSection.tsx,OverrideDialog.tsx,certifications.test.tsx}` ; Modify `PeopleTabs.tsx` (« Habilitations » → `/certifications`), `router.tsx`, `EmployeePage.tsx` (onglet « Habilitations »), `SensitiveTab.tsx` (aptitude médicale), `PeopleSettingsPage.tsx` (onglet « Habilitations » : types, mode de contrôle), `work-orders/ResourcesTab.tsx` (section « Exigences » et forçage à l'affectation), `home/WidgetCard.tsx`, locales.

- [ ] Tests : liste à renouveler (expirée en rouge, sous 30 j en orange) ; ajout d'une habilitation (expiration proposée) ; exigences de l'OT enregistrées ; affectation refusée → fenêtre « Forcer » avec motif → renvoi avec `override_reason` ; aptitude dans Données sensibles.

### Task 7: Jeu, documentation, vérifications

**Files:** Create `people/seed_certifications.py`, `people/tests/test_seed_certifications.py` ; Modify registre des seeders, docs (E49, § 5.4 lot 14 livré, 02, 03, 04, README, CLAUDE.md, graphe).

- Jeu : types de base ; habilitations électriques (B1V/B2V/BR) des électriciens et automaticiens, H0 des mécaniciens, CACES R489 pour deux personnes, SST pour quelques-uns ; trois qui expirent sous 30 jours, trois sous 60, une expirée ; aptitudes médicales (une à renouveler) ; exigences sur trois OT ouverts (B2V, compétence « Variateurs » ≥ 3, formation machine) ; idempotent.
- [ ] Vérifications finales et essai de bout en bout.
