# Phase 1 — Lot 5.1 : Organisation du personnel et fiches — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit** (l'utilisateur commite lui-même). Lot 4 validé le 2026-11-09 (« passer au lots 5 »). Le lot 5 est découpé en deux plans : ce plan (5.1), puis le lot 5.2 « Coûts horaires et données sensibles » (`2026-11-09-phase1-lot5-2-couts-donnees-sensibles.md`).

**Goal:** Le personnel de maintenance : services (organigramme), fonctions, métiers, équipes par site et par spécialité, fiches du personnel (internes et intervenants externes, compte utilisateur facultatif, désactivation plutôt que suppression), droits qui dépendent de la personne (le chef d'équipe voit son équipe, le technicien sa fiche), organigramme, import du personnel et jeu de démonstration de 25 personnes.

**Architecture:** Nouvelle app `people` (au-dessus de `core`, sous `work` : 01-architecture § 2.3) ; `assets` et `inventory` ne la connaissent pas. Services, fonctions et métiers sont des référentiels de l'organisation (`OrganisationScopedViewSet`) ; équipes et fiches sont rattachées à un site (`SiteScopedViewSet`), avec deux permissions d'objet (`view_own_employee`, `view_team_employee`). Les apps suivantes (OT au lot 6) enregistrent leurs contrôles d'historique (règle 17) comme les emplacements l'ont fait au lot 3.

**Tech Stack:** existant ; aucune nouvelle dépendance.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 9.1, 9.2, 9.12, règles 17 et 18, phase 1 (« fiche personnel, services, équipes, métiers, coûts horaires ») ; conception : [00-synthese](../../conception/00-synthese.md) D2, D23, D24 ; [01-architecture](../../conception/01-architecture.md) § 2.3 et 3.1 ; [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 10 ; [03-api](../../conception/03-api.md) § 13 ; [04-ecrans](../../conception/04-ecrans.md) § 3.8.

## Global Constraints

- SPEC 9.1 : « matricule, nom, prénom, photo ; fonction / poste, service, site de rattachement, responsable hiérarchique ; date d'embauche ; type de contrat : CDI, CDD, intérim, stagiaire, sous-traitant ; statut : actif, absent, inactif. » ; « Coordonnées professionnelles : téléphone, e-mail. » ; « Lien optionnel avec un compte utilisateur : un membre du personnel peut exister sans compte. »
- SPEC 9.2 : « Organigramme visuel du service maintenance : responsable, méthodes, chefs d'équipe, techniciens, magasiniers. » ; « Équipes par spécialité : mécanique, électrique, automatisme, utilités, etc. »
- SPEC règle 17 : « On ne supprime jamais une personne qui a un historique : on la désactive. »
- SPEC règle 18 : « Les permissions sont contrôlées dans l'API […]. Un utilisateur ne voit que les données de ses sites. »
- SPEC 9.12 : « Collecte limitée au strict nécessaire. »
- Matrice des rôles, ligne « Personnel : fiche professionnelle » : Admin, Resp. maint., RH : Tout ; Méthodes, Direction : L ; Chef d'équipe : L (son équipe) ; Technicien : L (sa fiche) ; Magasinier, Acheteur, Demandeur : – . « Son équipe » = les membres des équipes dont la personne est chef (`Team.leader`).
- Seed SPEC : « 25 personnes (techniciens, chefs d'équipe, magasiniers) » (compétences et habilitations : phase 2B).
- Conventions des lots précédents (erreurs de champ en `ValidationError`, audit, suppression logique, i18n FR/EN, commandes Docker, régénération du schéma et des types, « Écrire dans un référentiel de l'organisation exige un rôle valable sur tous les sites »).

## Review Focus

- **Cloisonnement par personne** : un chef d'équipe ne voit que les membres de ses équipes et sa propre fiche ; un technicien ne voit que la sienne ; un magasinier ne voit aucune fiche ; un responsable limité à SFX ne voit pas le personnel de SOU → tests tâche 3.
- **Hiérarchie** : une personne ne peut pas être son propre responsable ni le responsable de son responsable (boucle) ; un service ne peut pas être placé sous lui-même → tests tâches 1 et 2.
- **Règle 17** : une personne responsable d'autres personnes, chef d'équipe, responsable de service, liée à un compte ou portant un historique enregistré ne se supprime pas (message « Désactivez-la ») ; désactivée, elle ne figure plus dans les listes de choix → tests tâche 2.
- **Compte utilisateur** : un compte ne se lie qu'à une seule fiche, de la même organisation → test tâche 2.
- **Externe** : un sous-traitant est rattaché à sa société ; un interne ne l'est pas → test tâche 2.

## Hors périmètre de ce lot

- **Lot 5.2** : coûts horaires standard et taux individuels, contact d'urgence, journal d'accès aux données personnelles, imports `labor_rates` et `employee_rates`.
- **Phase 2B** : calendriers, régimes et rotations, jours fériés, absences (statut « absent »), heures supplémentaires, astreintes, compétences, habilitations, aptitude médicale, affectation intelligente.
- **Phase 3** : formations, EPI, profil externe (plan de prévention, badge), feuilles de temps, indicateurs, export et anonymisation d'une personne.
- **Lot 6** : OT et heures d'une personne (onglet Activité).

## Écarts à la conception (consignés à la tâche 10, écart E30)

1. Droits dépendant de la personne (D2) : deux permissions d'objet, `people.view_own_employee` (« Voir sa fiche ») et `people.view_team_employee` (« Voir les fiches de son équipe »), en plus de `people.view_employee` (toutes les fiches de ses sites).
2. La fiche liée à l'utilisateur connecté est servie par `GET /employees/me/` (404 sans fiche) plutôt que par `/me/` : `core` n'importe pas `people`.
3. Statut stocké : actif ou inactif ; « absent » sera calculé à partir des absences (phase 2B).
4. Une fiche sans historique (saisie par erreur) peut être supprimée ; avec un historique, la suppression est refusée et la fiche se désactive (règle 17).
5. Le matricule est saisi (pas de numérotation automatique) ; unique dans l'organisation.

## Structure des fichiers

```text
backend/apps/people/
├── apps.py · seed.py
├── models/{__init__,organisation,employees}.py      # Department, JobTitle, Trade, Team, Employee, EmployeeTrade
├── services/{__init__,organisation,employees,org_chart}.py
├── api/{__init__,organisation,employees,org_chart}.py
├── importers/employees.py
└── tests/{test_organisation,test_employees,test_employees_api,test_org_chart,test_importer,test_seed}.py
frontend/src/features/
├── people-settings/            # Administration › Organisation du personnel (services, fonctions, métiers)
├── teams/                      # équipes par site
└── employees/                  # liste, création, fiche, organigramme
```

---

### Task 1: Services, fonctions et métiers (API)

**Files:**
- Create: `backend/apps/people/{__init__,apps}.py`, `backend/apps/people/models/{__init__,organisation}.py`, `backend/apps/people/services/{__init__,organisation}.py`, `backend/apps/people/api/{__init__,organisation}.py`, `backend/apps/people/migrations/0001_initial.py`, `backend/apps/people/tests/{__init__,test_organisation}.py`
- Modify: `backend/config/settings/base.py` (`INSTALLED_APPS` : `apps.people` après `apps.assets`), `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `Department(BaseModel, SoftDeleteModel)` : `organisation`, `site` (FK, nullable : service commun aux sites), `parent` (FK `self`, PROTECT, nullable), `code` (`CharField(20)`), `name`, `head` (FK `people.Employee`, SET_NULL, nullable ; ajouté à la tâche 2). Unicité `(organisation, Upper(code))` vivante.
  - `EmployeeCategory(TextChoices)` : `OPERATOR` « Opérateur », `TECHNICIAN` « Technicien », `SUPERVISOR` « Agent de maîtrise », `EXECUTIVE` « Cadre ».
  - `JobTitle(BaseModel, SoftDeleteModel)` : `organisation`, `code`, `name`, `default_category` (défaut `TECHNICIAN`). `Trade(BaseModel, SoftDeleteModel)` : `organisation`, `code`, `name`. Unicité du code dans l'organisation pour chacun.
  - `services.organisation` : `save_department(department, *, user=None)` (pas de boucle : `parent` « Un service ne peut pas être placé sous lui-même ou sous l'un de ses sous-services. » ; parent et site de l'organisation ; code en double « Ce code existe déjà. ») ; `delete_department` (refus `has_children` « Supprimez d'abord les sous-services. », `in_use` « %(count)s personne(s) y sont rattachées. » à la tâche 2) ; `save_job_title`, `delete_job_title` (refus si utilisée) ; `save_trade`, `delete_trade` (refus si utilisé, équipes comprises).
  - API (`OrganisationScopedViewSet`) : `/departments/?site=&parent=&search=` (ordre de l'arbre : parent puis code ; `DepartmentSerializer = {id, site, site_code, parent, code, name, head, head_name, employee_count}`) ; `/job-titles/` (`{id, code, name, default_category}`) ; `/trades/` (`{id, code, name}`) ; `/history/` pour chacun. Droits : `people.<action>_department|jobtitle|trade`.
  - `system_roles` : `MANAGED_APPS` + `people` ; `PEOPLE_REFERENCE_READ = (view_department, view_jobtitle, view_trade, view_team)` ; `PEOPLE_REFERENCE_ALL` = lecture + add/change/delete des quatre ; Resp. maint., RH : `PEOPLE_REFERENCE_ALL` ; Méthodes : `PEOPLE_REFERENCE_READ` ; Chef d'équipe : `people.view_team` ; Direction : `VIEW_ALL`.

- [ ] **Step 1: Écrire les tests** — `test_organisation.py` : un sous-service sous un service ; un service placé sous son propre sous-service refusé (`parent`) ; code en double refusé (sans casse) ; service avec sous-services non supprimable (`has_children`) ; une fonction propose la catégorie « Technicien » par défaut ; RH « tous sites » crée un métier (201) ; un RH limité à un site lit, ne crée pas (403) ; un technicien reçoit 403 en lecture des services ; historique d'un service.

- [ ] **Step 2: Lancer les tests et les voir échouer** — `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/people -q` → erreur de collecte (`apps.people` absente).

- [ ] **Step 3: Créer l'app `people` (modèles, services, vues, rôles) ; migration ; schéma.**

- [ ] **Step 4: Lancer les tests** — `pytest -q`, `ruff`, `makemigrations --check`, `spectacular --fail-on-warn` : tout vert.

---

### Task 2: Équipes et fiches du personnel (modèle et services)

**Files:**
- Create: `backend/apps/people/models/employees.py`, `backend/apps/people/services/employees.py`, `backend/apps/people/migrations/0002_employees.py`, `backend/apps/people/tests/test_employees.py`
- Modify: `backend/apps/people/models/organisation.py` (`Department.head`), `backend/apps/people/services/organisation.py` (refus « utilisé »), `backend/apps/people/apps.py` (audit)

**Interfaces:**
- Produces:
  - `ContractType` : `PERMANENT` « CDI », `FIXED_TERM` « CDD », `TEMPORARY` « Intérim », `INTERN` « Stagiaire », `SUBCONTRACTOR` « Sous-traitant ». `EmployeeStatus` : `ACTIVE` « Actif », `INACTIVE` « Inactif ».
  - `Team(BaseModel, SoftDeleteModel)` : `site`, `code`, `name`, `specialty` (FK `Trade`, PROTECT, nullable), `leader` (FK `Employee`, SET_NULL, nullable). Unicité `(site, Upper(code))` vivante.
  - `Employee(BaseModel, SoftDeleteModel)` : `site` (rattachement), `employee_number` (`CharField(30)`, matricule), `first_name`, `last_name`, `job_title` (FK, PROTECT, nullable), `department` (FK, PROTECT, nullable), `manager` (FK `self`, PROTECT, nullable), `team` (FK `Team`, SET_NULL, nullable), `hire_date`, `contract_type` (défaut `PERMANENT`), `category` (`EmployeeCategory`, défaut : celle de la fonction), `status` (défaut `ACTIVE`), `status_changed_at`, `work_phone`, `work_email`, `user` (OneToOne `core.User`, SET_NULL, nullable), `employer_company` (FK `core.Company`, PROTECT, nullable), `external_ref` (`CharField(50)`). Unicité `(site__organisation, Upper(employee_number))` via un champ `organisation` dénormalisé (FK, rempli par le service). Propriétés `full_name` (« Prénom Nom »), `is_external` (contrat sous-traitant). Méta : permissions `view_own_employee` « Voir sa fiche », `view_team_employee` « Voir les fiches de son équipe ».
  - `EmployeeTrade(BaseModel)` : `employee` (CASCADE, `related_name="trades"`), `trade` (PROTECT), `is_primary`. Unicité `(employee, trade)`. `default_permissions = ()`.
  - `services.employees` : `create_employee(*, site, employee_number, first_name, last_name, user=None, trades=(), primary_trade=None, **fields) -> Employee`, `update_employee(employee, *, user=None, trades=None, primary_trade=None, **changes)`, `deactivate(employee, *, user=None)`, `reactivate(employee, *, user=None)`, `link_user(employee, account, *, user=None)` (`account=None` délie), `delete_employee(employee, *, user=None)`, `register_history_check(check)` (contrôles des apps suivantes, ex. OT au lot 6).
  - Règles : matricule unique dans l'organisation (`employee_number` « Ce matricule existe déjà. ») ; responsable de la même organisation, pas soi-même ni un subordonné (`manager` « Une personne ne peut pas être sous sa propre responsabilité. ») ; équipe du même site (`team` « L'équipe doit être sur le site de rattachement. ») ; service et fonction de l'organisation ; sous-traitant ⇒ société obligatoire (`employer_company` « Indiquez la société du sous-traitant. ») ; interne ⇒ pas de société (`employer_company` « Seul un sous-traitant est rattaché à une société. ») ; compte de la même organisation et non lié ailleurs (`user` « Ce compte est déjà lié à une autre fiche. ») ; un seul métier principal, parmi les métiers de la personne (le premier par défaut) ; chef d'équipe = une personne active du site de l'équipe (`leader`).
  - `delete_employee` refuse (`BusinessRuleError`, `code="has_history"`, « Cette personne a un historique : désactivez-la. ») si elle est responsable d'autres personnes, chef d'équipe, responsable de service, liée à un compte, ou si un contrôle enregistré répond ; sinon suppression logique.
  - `deactivate` : statut inactif, date ; refus si déjà inactive (`code="already_inactive"`). Une personne inactive n'est plus proposée comme responsable, chef d'équipe ni dans les listes de choix (filtre `?status=ACTIVE` côté API).
  - Audit : `Department`, `JobTitle`, `Trade`, `Team`, `Employee`.

- [ ] **Step 1: Écrire les tests** — `test_employees.py` : création avec deux métiers (le premier principal) ; matricule en double refusé (sans casse, même sur un autre site) ; responsable = soi-même, puis boucle A→B→A refusés ; équipe d'un autre site refusée ; sous-traitant sans société refusé, interne avec société refusé ; la catégorie vient de la fonction si non saisie ; un compte lié à deux fiches refusé, un compte d'une autre organisation refusé ; `link_user(None)` délie ; suppression refusée pour un responsable, un chef d'équipe, une personne liée à un compte (`has_history`), permise sinon ; un contrôle d'historique enregistré bloque la suppression ; `deactivate` puis `reactivate` ; une fonction utilisée ne se supprime pas ; un service avec du personnel ne se supprime pas.

- [ ] **Step 2: Les voir échouer** (`ImportError` sur `Employee`).
- [ ] **Step 3: Écrire modèles, migration, services ; audit.**
- [ ] **Step 4: Suite complète, `ruff`, `makemigrations --check`.**

---

### Task 3: API du personnel et des équipes

**Files:**
- Create: `backend/apps/people/api/employees.py`, `backend/apps/people/tests/test_employees_api.py`
- Modify: `backend/apps/people/apps.py` (recherche, cible de documents), `backend/apps/core/models/saved_views.py` (+ `("employees", _("Personnel"))`, migration `core`), `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - Visibilité (`visible_employees(user) -> QuerySet`) : fiches des sites où l'utilisateur a `people.view_employee` ; plus, avec `people.view_team_employee`, les membres des équipes dont sa fiche est chef ; plus, avec `people.view_own_employee`, sa propre fiche. Un objet hors visibilité répond 404.
  - `/employees/` : lecture si l'une des trois permissions est détenue (403 sinon) ; écriture `people.<action>_employee` sur le site (`SiteScopedViewSet`) ; filtres `site`, `team`, `department`, `job_title`, `trade`, `contract_type`, `category`, `status`, `external` (bool), `manager`, `search` (matricule, nom, prénom) ; tri par nom. `EmployeeSerializer = {id, site, site_code, employee_number, first_name, last_name, full_name, job_title, job_title_name, department, department_name, manager, manager_name, team, team_name, hire_date, contract_type, category, status, status_changed_at, work_phone, work_email, user, user_email, employer_company, employer_company_name, external_ref, is_external, trades: [{trade, trade_code, trade_name, is_primary}], created_at, updated_at}` ; en écriture `trades` (liste d'identifiants de métiers) et `primary_trade`. `/history/`, `/export/` (Matricule, Nom, Prénom, Site, Fonction, Service, Équipe, Responsable, Contrat, Catégorie, Statut, Téléphone, E-mail, Métiers, Société).
  - Actions : `POST /employees/{id}/deactivate/` · `reactivate/` (`people.change_employee`) ; `POST /employees/{id}/link-user/` `{user: uuid|null}` (`people.change_employee` et `core.view_user`) ; `GET /employees/me/` (fiche de l'utilisateur connecté, 404 sans fiche ; tout utilisateur connecté).
  - `/teams/` (`SiteScopedViewSet`, `people.<action>_team`) : `TeamSerializer = {id, site, site_code, code, name, specialty, specialty_name, leader, leader_name, member_count}` ; filtres `site`, `specialty`.
  - Recherche Ctrl+K : fournisseur `employees` (« Personnel », visibilité ci-dessus, champs `employee_number`, `first_name`, `last_name`, lien `/employees/<id>`, sous-libellé « <fonction> · <site> »). Cible de documents et commentaires : `people.employee` (`site="site_id"`, droits `view_employee` / `change_employee`).
  - `system_roles` : `PEOPLE_READ = PEOPLE_REFERENCE_READ + ("people.view_employee",)` ; `PEOPLE_ALL = PEOPLE_REFERENCE_ALL + view/add/change/delete_employee` ; Resp. maint., RH : `PEOPLE_ALL` ; Méthodes : `PEOPLE_READ` ; Chef d'équipe : `people.view_team`, `view_team_employee`, `view_own_employee` ; Technicien : `view_own_employee` ; Direction : `VIEW_ALL`.

- [ ] **Step 1: Écrire les tests** — `test_employees_api.py` : un RH « tous sites » crée une fiche avec ses métiers (201) ; un responsable limité à SFX ne voit pas une fiche de SOU (404) ni la liste de SOU ; un chef d'équipe voit les membres de son équipe et sa fiche, pas un autre technicien (404) ; un technicien ne voit que sa fiche (liste à 1) et ne modifie rien (403) ; un magasinier reçoit 403 ; `deactivate` puis la liste `?status=ACTIVE` sans elle ; `link-user` lie puis refuse un second lien ; `GET /employees/me/` pour le technicien lié, 404 pour l'acheteur sans fiche ; filtre `external=true` ; export (en-têtes) ; recherche Ctrl+K « ben ali » sans accents ; un document se rattache à une fiche ; une équipe se crée sur un site et compte ses membres ; le chef d'une équipe doit être du même site.

- [ ] **Step 2–4** : échouer, écrire (vues, visibilité, actions, recherche, cible, vue enregistrée, rôles), suite complète et contrôles.

---

### Task 4: Organigramme

**Files:**
- Create: `backend/apps/people/services/org_chart.py`, `backend/apps/people/api/org_chart.py`, `backend/apps/people/tests/test_org_chart.py`
- Modify: `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces: `org_chart(employees) -> list[dict]` : arbre par responsable hiérarchique ; racines = personnes sans responsable ou dont le responsable n'est pas dans l'ensemble visible ; nœud `{id, full_name, job_title_name, team_name, site_code, status, is_external, reports: [...]}` trié par fonction puis nom. `GET /org-chart/?site=&department=&include_inactive=` (personnel visible de l'utilisateur ; inactifs exclus par défaut) → `OrgChartNodeSerializer[]` (récursif).
- [ ] **Step 1: Tests** — responsable › chefs d'équipe › techniciens sur trois niveaux ; un filtre par service ne garde que son personnel et rattache aux racines ceux dont le responsable sort du filtre ; les inactifs sont exclus par défaut ; un chef d'équipe obtient l'arbre de sa seule équipe ; une boucle impossible en base (protégée par le service) ne fait pas tourner la construction à l'infini.
- [ ] **Step 2–4.**

---

### Task 5: Import du personnel

**Files:**
- Create: `backend/apps/people/importers/{__init__,employees}.py`, `backend/apps/people/tests/test_importer.py`
- Modify: `backend/apps/people/apps.py`

**Interfaces:**
- Produces: `EmployeesImporter` (ressource `employees`, « Personnel », permission `people.add_employee`) ; colonnes `site`* « Site », `employee_number`* « Matricule », `last_name`* « Nom », `first_name`* « Prénom », `job_title` « Fonction (code) », `department` « Service (code) », `team` « Équipe (code) », `manager` « Responsable (matricule) », `hire_date` « Date d'embauche », `contract_type` « Contrat » (CDI, CDD, Intérim, Stagiaire, Sous-traitant), `category` « Catégorie », `work_phone` « Téléphone », `work_email` « E-mail », `trades` « Métiers (codes) » (séparés par des virgules, le premier principal), `employer_company` « Société (sous-traitant) », `external_ref` « Référence externe ». Un matricule existant met la fiche à jour (cellule vide = valeur gardée) ; un responsable peut être défini plus haut dans le fichier.
- [ ] **Step 1: Tests** — trois lignes valides dont un responsable défini plus haut ; site inconnu → « Site » ; fonction inconnue → « Fonction (code) » ; responsable inconnu → « Responsable (matricule) » ; sous-traitant sans société → « Société (sous-traitant) » ; mise à jour par matricule en gardant les cellules vides ; l'import est proposé au RH « tous sites », pas au technicien.
- [ ] **Step 2–4.**

---

### Task 6: Frontend : organisation du personnel et équipes

**Files:**
- Create: `frontend/src/features/people-settings/{api.ts,PeopleSettingsPage.tsx,DepartmentDialog.tsx,people-settings.test.tsx}`, `frontend/src/features/teams/{api.ts,TeamsPage.tsx,TeamDialog.tsx,teams.test.tsx}`
- Modify: router, Sidebar (Administration « Organisation du personnel » avec `people.change_department` ; menu principal « Équipes » avec `people.view_team`), locales, `test/fixtures.ts` (permissions `people.*`), `features/audit/api.ts`

**Interfaces:**
- Produces: `/administration/people-settings` : onglets **Services** (arbre service › sous-services, site, responsable, effectif ; ajout, modification, suppression), **Fonctions** (code, nom, catégorie par défaut), **Métiers** (code, nom) ; `/teams` : équipes du site courant (code, nom, spécialité, chef, effectif), création et modification (chef choisi parmi le personnel actif du site).
- [ ] **Step 1: Tests** — créer un sous-service sous « Service maintenance » (POST avec `parent`) ; créer une fonction avec sa catégorie ; créer un métier ; la suppression refusée affiche le message de l'API ; créer une équipe avec sa spécialité et son chef (POST `site`, `specialty`, `leader`) ; un technicien n'a ni l'entrée d'administration ni le bouton « Nouvelle équipe ».
- [ ] **Step 2–4** — `npm run test`, `lint`, `typecheck`, `prettier --check`.

---

### Task 7: Frontend : liste du personnel et création d'une fiche

**Files:**
- Create: `frontend/src/features/employees/{api.ts,labels.tsx,EmployeesPage.tsx,EmployeeCreateDialog.tsx,EmployeePicker.tsx,employees-list.test.tsx}`
- Modify: router (`/employees`, `/employees/$employeeId` minimale), Sidebar (menu principal « Personnel », icône `IdCard`, visible avec `people.view_employee`, `view_team_employee` ou `view_own_employee`), locales, `test/server.ts`

**Interfaces:**
- Produces:
  - `/employees` : colonnes Photo, Matricule, Nom (lien), Fonction, Équipe, Contrat, Statut (badge : Actif vert, Inactif gris), Externe (puce « Sous-traitant · <société> ») ; filtres recherche, équipe, service, fonction, métier, contrat, statut (« Actifs » par défaut), internes / externes ; site courant ; vues enregistrées (`employees`) ; export ; « Nouvelle fiche » (`people.add_employee` sur un site).
  - `EmployeeCreateDialog` : site, matricule, nom, prénom, fonction (catégorie proposée), service, équipe (du site), responsable (`EmployeePicker`), date d'embauche, contrat (société si sous-traitant), catégorie, téléphone, e-mail, métiers (cases, un principal) → navigation vers la fiche.
  - `EmployeePicker` : recherche dans le personnel actif visible (`/employees/?search=&status=ACTIVE`), filtrable par site ; réutilisé par les équipes (chef), le responsable et le lot 6.
- [ ] **Step 1: Tests** — liste avec badges et puce externe ; filtres envoyés (`team`, `contract_type`, `status`, `external`) ; création : POST avec `site`, `employee_number`, `trades` et `primary_trade`, la société n'apparaît que pour un sous-traitant, navigation vers la fiche ; un technicien voit la liste réduite à sa fiche, sans « Nouvelle fiche ».
- [ ] **Step 2–4.**

---

### Task 8: Frontend : fiche du personnel

**Files:**
- Create: `frontend/src/features/employees/{EmployeePage.tsx,EmployeeForm.tsx,LinkUserDialog.tsx,employee-sheet.test.tsx}`
- Modify: router, `frontend/src/components/layout/Topbar.tsx` (menu utilisateur : « Ma fiche » si `/employees/me/` répond), locales, `features/audit/api.ts`

**Interfaces:**
- Produces: `/employees/$employeeId` : en-tête (photo = dernier document « Photo », nom, matricule, fonction, service, responsable (lien), équipe, contrat, statut) ; actions « Désactiver » / « Réactiver » (confirmation), « Lier un compte » / « Délier », « Supprimer » (refus affiché : « désactivez-la ») ; onglets **Général** (formulaire ; lecture seule sans `people.change_employee`), **Documents**, **Commentaires**, **Historique** (les onglets Données sensibles et Coûts arrivent au lot 5.2 ; Calendrier, Compétences, Habilitations en 2B ; Activité au lot 6). Menu utilisateur : « Ma fiche ».
- [ ] **Step 1: Tests** — en-tête complet ; enregistrement de l'onglet Général (PATCH avec `trades`) ; désactivation confirmée (POST `deactivate`, badge « Inactif ») ; lier un compte (POST `link-user`) ; la suppression refusée affiche le message ; un technicien voit sa fiche en lecture seule, sans actions ; « Ma fiche » mène à la fiche liée.
- [ ] **Step 2–4.**

---

### Task 9: Frontend : organigramme

**Files:**
- Create: `frontend/src/features/employees/{OrgChartPage.tsx,org-chart.test.tsx}`
- Modify: router (`/org-chart`), Sidebar (« Organigramme », icône `Network` ou `Workflow`, mêmes droits que « Personnel »), locales

**Interfaces:**
- Produces: `/org-chart` : arbre en cartes (nom, fonction, équipe ; externe signalé ; inactif grisé si affiché), repliable par niveau, chaque carte mène à la fiche ; filtres site (site courant), service, « Afficher les inactifs ».
- [ ] **Step 1: Tests** — trois niveaux affichés ; le filtre de service est envoyé ; une carte mène à la fiche ; replier un niveau masque ses subordonnés.
- [ ] **Step 2–4.**

---

### Task 10: Jeu de démonstration, documentation et vérification de bout en bout

**Files:**
- Create: `backend/apps/people/seed.py`, `backend/apps/people/tests/test_seed.py`
- Modify: `backend/apps/people/apps.py` (seeder), `docs/conception/00-synthese.md` (E30 ; tableau 5.2 : lots 5.1 et 5.2), `02-modele-de-donnees.md` § 10, `03-api.md` § 13, `README.md`, `CLAUDE.md`

**Interfaces:**
- Produces: `seed_people(org) -> str` (« 25 personnes (4 services, 3 équipes, 2 sous-traitants) »), idempotent (matricule) ; contenu pinné :
  - **Services** : `DT` Direction technique › `MAINT-SFX` Maintenance Sfax, `MAINT-SOU` Maintenance Sousse, `MAG` Magasin pièces de rechange (sous Direction technique).
  - **Fonctions** : `RESP` Responsable maintenance (Cadre), `METH` Méthodes / planification (Cadre), `CHEF` Chef d'équipe (Agent de maîtrise), `TECH` Technicien de maintenance (Technicien), `MAGA` Magasinier (Opérateur).
  - **Métiers** : `MEC` Mécanique, `ELE` Électricité, `AUT` Automatisme, `HYD` Hydraulique, `UTI` Utilités.
  - **Équipes** : SFX `EQ-MEC` Équipe mécanique (spécialité MEC), SFX `EQ-ELA` Équipe électricité-automatisme (ELE), SOU `EQ-SOU` Équipe polyvalente Sousse (MEC).
  - **25 personnes** : 1 responsable (lié à `responsable@demo.gmao`, sans responsable), 1 méthodes (`methodes@demo.gmao`), 3 chefs d'équipe (dont `chef.equipe@demo.gmao`, chef de `EQ-MEC`), 15 techniciens (dont `technicien@demo.gmao`, membre de `EQ-MEC`), 3 magasiniers (dont `magasinier@demo.gmao`), 2 sous-traitants (« Hydraulique Sfax Services » et « Électro-Maintenance du Sahel », contrat sous-traitant) ; matricules `M0001`…`M0025` ; noms tunisiens réalistes ; métiers principal et secondaire variés ; 1 technicien inactif (départ) ; dates d'embauche de 2008 à 2025.
- [ ] **Step 1: Test** — 25 fiches, 2 externes, 1 inactive ; second passage identique ; les 5 comptes de démonstration du personnel sont liés à leur fiche ; le chef `chef.equipe@demo.gmao` dirige `EQ-MEC` qui compte `technicien@demo.gmao` ; l'organigramme a pour racine le responsable.
- [ ] **Step 2–4** ; puis `seed_demo` sur la pile (deux fois).
- [ ] **Step 5:** consigner E30 (les 5 points de la section « Écarts ») et mettre la conception à jour.
- [ ] **Step 6:** vérification complète (backend : `pytest`, `ruff`, `makemigrations --check`, `spectacular --fail-on-warn` ; frontend : `test`, `lint`, `typecheck`, `prettier --check`, `build`).
- [ ] **Step 7:** pile : script par le proxy Vite : liste par rôle (responsable, chef d'équipe, technicien, magasinier), création d'une fiche, matricule en double refusé, désactivation, lien de compte, suppression refusée (règle 17), organigramme, import de 2 fiches dont une fausse ; objets d'essai supprimés ensuite.

## Contrôles manuels (navigateur, `admin@demo.gmao` / `Demo-2026!`)

1. Personnel : filtrer l'équipe mécanique, ouvrir un technicien, voir son responsable et ses métiers.
2. Organigramme : responsable › chefs d'équipe › techniciens ; replier une branche.
3. Administration › Organisation du personnel : ajouter un métier « Froid industriel ».
4. Se connecter en `chef.equipe@demo.gmao` : seule l'équipe mécanique est visible ; en `technicien@demo.gmao` : « Ma fiche » seulement.
5. Tenter de supprimer le responsable maintenance : refus, « désactivez-la ».
