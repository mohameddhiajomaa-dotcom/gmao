# Phase 2B — Lot 14.1 : Compétences et formation machine — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Lot 14 lancé le 2026-11-17 (« lancer lot 14 ») ; conception écrite au lancement : [lot 14](../specs/2026-11-17-lot14-competences-habilitations-design.md) (décisions 1 à 4, 9). Deux plans : 14.1 (ce plan), puis 14.2 « Habilitations, aptitude et règle 13 ».

**Goal:** Référentiel de compétences par métier, niveaux 1 à 4 par personne avec cible par fonction, matrice de polyvalence colorée avec écarts et alerte « compétence critique détenue par une seule personne », et formation des intervenants sur les machines.

**Architecture:** Modèles `people/models/skills.py` (`Skill`, `EmployeeSkill`, `TargetSkillLevel`, `MachineQualification`), écritures par `people/services/skills.py`, lectures calculées par `people/selectors/skills.py` (`matrix`, `gaps`, `single_holders`, `qualified_on`). API `people/api/skills.py`. `MachineQualification` pointe vers `assets.Asset` par chaîne (sens `people → assets` déjà accepté : `Employee` n'en dépend pas, `assets` non plus).

**Tech Stack:** existant.

**Spec:** [conception du lot 14](../specs/2026-11-17-lot14-competences-habilitations-design.md) ; SPEC 9.4 ; conception 02 § 11 (`Skill`, `EmployeeSkill`, `TargetSkillLevel`, `MachineQualification`), 03 (`/skills/`, `/employee-skills/`, `/target-skill-levels/`, `/machine-qualifications/`, `/skills/matrix/`, `/skills/gaps/`, `/skills/single-holder/`), 04 § 3.8 (onglet Compétences, matrice de polyvalence).

## Global Constraints

- SPEC 9.4 : niveaux « 1 = notions ; 2 = autonome avec aide ; 3 = autonome ; 4 = expert / formateur » ; « Compétences par machine : qui est formé et autorisé sur quelle machine » ; « Comparaison avec un niveau cible par poste : les écarts deviennent des besoins de formation » ; « Alerte sur les compétences critiques détenues par une seule personne ».
- Lecture des niveaux d'une personne = droits de lecture de sa fiche (`visible_employees`) ; référentiel lisible par tous les rôles du personnel.
- Conventions des lots précédents (voir plan 13.1).

## Décisions du plan

1. Code de compétence unique dans l'organisation (sans casse) ; métier facultatif ; `is_critical`.
2. Un seul niveau par personne et compétence (`EmployeeSkill` unique) ; `level` 1–4 ; `assessed_on` (défaut aujourd'hui), `assessed_by` (utilisateur) ; supprimer = « non évalué ».
3. Écriture des niveaux : `people.change_employeeskill` sur le site de la personne (responsable maintenance, RH en lecture) ou chef de son équipe (`people.manage_team_skill`).
4. Détenteur unique : compétence critique avec au plus une personne active de niveau ≥ 3 (organisation, ou site filtré) ; zéro détenteur compte aussi (risque maximal).
5. Matrice : lignes = personnes actives visibles (filtres `site`, `team`, `trade` = métier de la compétence), colonnes = compétences (filtre `trade`), cellule = niveau ou vide, cible de la fonction de la personne ; écart si niveau < cible.
6. Formation machine : machine = nœud `MACHINE` (pas un composant), même site que la personne ; niveau `TRAINED` « Formé » ou `AUTHORIZED` « Autorisé » ; `valid_until` facultative ; unique par personne et machine ; `qualified_on(employee, machine, on)` vrai si `AUTHORIZED` (ou `TRAINED` si `allow_trained=True`) et valide à la date.

## Review Focus

- **Personne inactive** : absente de la matrice et du comptage des détenteurs → test tâche 2 `test_single_holder_ignores_inactive_people`.
- **Fonction sans cible** : pas d'écart, cellule sans cible → test tâche 2.
- **Formation machine expirée** : `qualified_on` faux après `valid_until` → test tâche 1.
- **Chef d'équipe sur un autre membre** : refus → test tâche 3.
- **Composant au lieu d'une machine** : refus → test tâche 1.

---

### Task 1: Modèles, droits et services

**Files:** Create `people/models/skills.py`, migration, `people/services/skills.py`, `people/tests/test_skills.py` ; Modify `people/models/__init__.py`, `people/apps.py` (audit), `core/system_roles.py`.

**Interfaces:**
- `Skill(BaseModel, SoftDeleteModel)` : `organisation`, `trade` (FK `Trade`, nullable), `code`, `name`, `is_critical`.
- `EmployeeSkill(BaseModel)` : `employee` (`related_name="skills"`), `skill`, `level` (1–4, `SkillLevel` IntegerChoices : 1 « Notions », 2 « Autonome avec aide », 3 « Autonome », 4 « Expert / formateur »), `assessed_on`, `assessed_by` (user) ; unique `(employee, skill)` ; permission `manage_team_skill`.
- `TargetSkillLevel(BaseModel)` : `job_title`, `skill`, `target_level` ; unique `(job_title, skill)`.
- `MachineQualification(BaseModel)` : `employee` (`related_name="machine_qualifications"`), `asset` (FK `"assets.Asset"`, `related_name="qualifications"`), `level` (`TRAINED`, `AUTHORIZED`), `trained_on`, `authorized_by` (user, nullable), `valid_until` (nullable) ; unique `(employee, asset)` ; permission `manage_team_qualification`.
- Services : `save_skill`, `delete_skill` (refus si des niveaux existent : « Compétence évaluée : désactivez-la… » → suppression logique autorisée seulement sans niveau), `set_level(employee, skill, level, *, actor, assessed_on=None) -> EmployeeSkill` (droits décision 3 ; `level=None` supprime), `save_target(job_title, skill, target_level, *, actor)` (`None` supprime), `save_qualification(q, *, actor)` (décision 6 ; droits : `people.change_machinequalification` sur le site ou `manage_team_qualification` chef de l'équipe), `delete_qualification`.
- Rôles : `SKILL_READ` (`view_skill`, `view_employeeskill`, `view_targetskilllevel`, `view_machinequalification`) pour responsable, méthodes, chef d'équipe, technicien, RH, (Direction via VIEW_ALL) ; `SKILL_ALL` (add/change/delete des quatre) pour le responsable ; chef d'équipe : `manage_team_skill`, `manage_team_qualification` ; RH : `SKILL_READ` + add/change/delete `skill` et `targetskilllevel` (référentiel et cibles).

- [ ] Tests `test_skills.py` : `test_skill_code_unique_in_organisation` ; `test_set_level_creates_updates_and_clears` (date, évaluateur) ; `test_level_range` (0 et 5 refusés) ; `test_team_leader_rates_only_his_team` ; `test_technician_cannot_rate` ; `test_target_per_job_title` ; `test_qualification_requires_a_machine_of_the_site` (composant, autre site refusés) ; `test_qualified_on_respects_level_and_validity` ; `test_roles_hold_the_skill_permissions`.
- [ ] Les voir échouer ; écrire ; les voir passer ; suite `apps/people` ; ruff ; `makemigrations --check`.

---

### Task 2: Matrice, écarts et détenteurs uniques

**Files:** Create `people/selectors/__init__.py`, `people/selectors/skills.py`, `people/tests/test_skill_matrix.py`.

**Interfaces:**
- `matrix(employees: QuerySet, skills: QuerySet) -> dict` : `{"skills": [{id, code, name, trade_code, is_critical}], "rows": [{"employee": {id, full_name, employee_number, team_name, job_title_name}, "cells": [{"skill", "level", "target"}]}]}` (2 requêtes pour les niveaux et cibles, quel que soit le nombre de personnes).
- `gaps(employees, skills) -> list[dict]` : `{employee, skill, level, target, gap}` triés par écart décroissant.
- `single_holders(organisation, *, site=None) -> list[dict]` : `{skill, holders: [employee…]}` (0 ou 1 détenteur actif de niveau ≥ 3).

- [ ] Tests : `test_matrix_cells_and_targets` ; `test_matrix_query_count` (≤ 6 requêtes pour 10 personnes) ; `test_gaps_sorted_by_size` ; `test_function_without_target_has_no_gap` ; `test_single_holder_ignores_inactive_people` ; `test_single_holder_by_site`.
- [ ] Rouge, vert ; ruff.

---

### Task 3: API

**Files:** Create `people/api/skills.py`, `people/tests/test_skills_api.py` ; Modify `config/api_v1.py`, `backend/schema.yml`.

**Interfaces:**
- `/skills/` (OrganisationScoped : écriture avec un rôle valable sur tous les sites ou RH ; filtres `trade`, `is_critical`) ; `GET /skills/matrix/?site&team&trade` ; `GET /skills/gaps/?site&team&trade` ; `GET /skills/single-holder/?site`.
- `/employee-skills/` : lecture des personnes visibles (filtre `employee`) ; `PUT /employee-skills/set/` `{employee, skill, level|null, assessed_on?}` → la ligne ou `204` ; droits du service.
- `/target-skill-levels/` : CRUD (référentiel, filtre `job_title`).
- `/machine-qualifications/` : CRUD (filtres `employee`, `asset`) ; lecture selon la fiche de la personne.
- Fiche machine : `GET /assets/{id}/qualifications/` (personnes formées ou autorisées sur la machine, droit de lecture de la machine).

- [ ] Tests : `test_manager_rates_and_reads_the_matrix` ; `test_team_leader_sees_his_team_matrix_only` ; `test_requester_has_no_access` ; `test_single_holder_endpoint` ; `test_qualification_crud_and_machine_list` ; `test_reference_needs_all_sites_or_hr`.
- [ ] Rouge, vert ; suite complète ; spectacular.

---

### Task 4: Écrans

**Files:** Create `frontend/src/features/skills/{api.ts,SkillsMatrixPage.tsx,EmployeeSkillsTab.tsx,SkillsReference.tsx,QualificationDialog.tsx,AssetQualificationsSection.tsx,skills.test.tsx}` ; Modify `PeopleTabs.tsx` (onglet « Compétences » → `/skills`), `router.tsx`, `EmployeePage.tsx` (onglet « Compétences »), `PeopleSettingsPage.tsx` (onglet « Compétences » : référentiel et cibles par fonction), `AssetPage.tsx` (section « Intervenants formés » dans l'onglet Général ou un onglet « Intervenants formés »), locales, `schema.ts`.

**Interfaces:**
- **Matrice de polyvalence** (`/skills`) : filtres site, équipe, métier ; tableau personnes × compétences, cellule colorée par niveau (1 rouge clair, 2 orange, 3 vert clair, 4 vert foncé), cible en petit, écart souligné ; en-tête des compétences critiques marqué ; encart « Compétences critiques à risque » (détenteur unique ou aucun) ; un clic sur une cellule ouvre la saisie du niveau pour qui peut évaluer.
- **Fiche personnel › Compétences** : niveau par compétence avec la cible de la fonction, écart ; « Évaluer » ; machines sur lesquelles la personne est formée ou autorisée, « Ajouter une machine ».
- **Paramètres du personnel › Compétences** : référentiel (code, nom, métier, critique) et cibles par fonction.
- **Fiche machine** : onglet « Intervenants formés ».

- [ ] Tests (MSW) : la matrice affiche les niveaux, la cible et l'alerte détenteur unique ; un clic sur une cellule envoie `PUT /employee-skills/set/` ; la fiche liste les compétences et les machines ; la fiche machine liste les intervenants formés ; le technicien ne voit pas « Évaluer ».
- [ ] Rouge, vert ; `test`, `lint`, `typecheck`, `format:check`, `build`.

---

### Task 5: Jeu, documentation, vérifications

**Files:** Create `people/seed_skills.py`, `people/tests/test_seed_skills.py` ; Modify registre des seeders (après `seed_calendars`), docs (00-synthese E48 et § 5.4, 02, 03, 04, README, CLAUDE.md, graphe).

- Jeu : ~20 compétences sur MEC, ELE, AUT, HYD, UTI (dont « Variateurs » et « Soudure TIG » critiques à détenteur unique), niveaux des techniciens et chefs (cohérents avec leurs métiers), cibles des fonctions TECH et CHEF, formations machine (« Autorisé » sur les machines critiques A pour 2 à 3 personnes, « Formé » pour d'autres, une formation expirée) ; idempotent.
- [ ] Test : deux passages identiques ; une compétence critique à détenteur unique ; matrice non vide pour EQ-MEC.
- [ ] Vérifications finales (suite, ruff, migrations, schéma, frontend, `seed_demo` ×2, redémarrage, essai de bout en bout).
