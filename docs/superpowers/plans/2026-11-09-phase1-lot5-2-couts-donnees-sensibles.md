# Phase 1 — Lot 5.2 : Coûts horaires et données sensibles — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Ce plan suit le lot 5.1 « Organisation du personnel et fiches » (`2026-11-09-phase1-lot5-1-personnel.md`), dont il consomme `Employee`, `Trade`, `EmployeeCategory`, la visibilité des fiches et le jeu de 25 personnes.

**Goal:** Les coûts horaires : coût standard par métier et par catégorie, daté et sourcé (saisie, contrat, ERP), qui valorisera les OT ; taux individuels réservés à l'administrateur ; imports des deux. Les données sensibles : contact d'urgence, consultable par le responsable et les RH seulement, chaque consultation et chaque modification journalisées, avec le journal des accès d'une personne.

**Architecture:** Dans l'app `people`. Les données sensibles ne sortent que par des points d'API dédiés (D24) et ne passent pas par le journal d'audit général : leur trace est le `PersonalDataAccessLog` (champs concernés, jamais les valeurs). Le service `rates.standard_cost(employee, on)` est l'interface que le lot 6 utilisera pour valoriser la main d'œuvre au coût standard (D25).

**Tech Stack:** existant ; aucune nouvelle dépendance.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 9.1 (coût horaire, contact d'urgence), 9.12, règle 18 ; conception : [00-synthese](../../conception/00-synthese.md) D24, D25, Q11 ; [01-architecture](../../conception/01-architecture.md) § 3.1 ; [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 10 ; [03-api](../../conception/03-api.md) § 13 ; [04-ecrans](../../conception/04-ecrans.md) § 3.8.

## Global Constraints

- SPEC 9.1 : « Un contact d'urgence, visible uniquement par le responsable et les RH. » ; « Coût horaire : par défaut, coût standard par métier et par catégorie, utilisé pour valoriser les OT ; un taux individuel est possible, visible uniquement par l'administrateur. »
- SPEC 9.12 : « Accès aux données personnelles restreint par rôle (responsable maintenance, RH, administrateur) et journalisé. »
- D25 : chaque taux est daté et porte sa source (saisie, contrat de travail, ERP) ; un import met à jour les taux sans effacer l'historique ; les OT sont valorisés au coût standard en vigueur à la date du pointage.
- Matrice des rôles : « Personnel : données sensibles » : Admin : Tout (seul à voir le taux individuel) ; Resp. maint. : L (contact d'urgence) ; RH : L, M (contact d'urgence) ; tous les autres, Direction comprise : – . « Coûts horaires standard » : Admin, Resp. maint. : Tout ; RH, Direction : L ; autres : – .
- Montants en `Decimal(14,3)` (TND).
- Conventions des lots précédents.

## Review Focus

- **Fuite par la Direction** : le rôle « Direction » reçoit toutes les permissions de lecture ; il ne doit lire ni le contact d'urgence, ni les taux individuels, ni le journal des accès → test tâche 3.
- **Fuite par le journal d'audit** : modifier un contact d'urgence ou un taux individuel n'écrit aucune valeur dans le journal d'audit général (consultable par l'administration) → test tâche 3.
- **Chevauchement de périodes** : deux coûts standard du même métier et de la même catégorie ne se chevauchent jamais ; un nouveau taux ferme le précédent la veille de sa date d'effet ; un taux rétroactif au milieu d'une période existante est refusé → tests tâche 1.
- **Coût d'une personne sans métier ou sans taux** : `standard_cost` renvoie `None` (le lot 6 l'affichera « coût non défini »), jamais une erreur → test tâche 1.
- **Consultation journalisée** : chaque lecture du contact d'urgence ajoute une ligne (qui, quand, quels champs) ; un refus (403) n'en ajoute pas → tests tâche 3.

## Hors périmètre de ce lot

- **Lot 6** : valorisation des heures des OT (consomme `standard_cost`).
- **Phase 2B** : aptitude médicale (même section « Données sensibles », même journalisation).
- **Phase 3** : intégration ERP par clé d'API (`/integrations/erp/labor-rates/`), indicateurs individuels, export et anonymisation d'une personne.

## Écarts à la conception (consignés à la tâche 7, écart E31)

1. Un nouveau taux (standard ou individuel) ferme automatiquement la période ouverte précédente (`valid_to` = veille de `valid_from`) ; tout autre chevauchement est refusé.
2. Les données sensibles (contact d'urgence, taux individuels) ne sont pas inscrites au journal d'audit général ; leur trace est le journal d'accès aux données personnelles, avec les champs concernés et sans les valeurs.
3. `VIEW_ALL` (rôle Direction) exclut les permissions des données sensibles : `people.view_emergencycontact`, `people.view_employeerate`, `people.view_personaldataaccesslog`.
4. L'interface ne charge la section « Données sensibles » qu'à son ouverture : chaque ouverture est une consultation journalisée.
5. Coût standard d'une personne = taux de son métier principal et de sa catégorie, à la date demandée.

## Structure des fichiers

```text
backend/apps/people/
├── models/{rates,sensitive}.py        # LaborRate, EmployeeRate, RateSource ; EmergencyContact, PersonalDataAccessLog
├── services/{rates,sensitive}.py
├── api/{rates,sensitive}.py
├── importers/{labor_rates,employee_rates}.py
└── tests/{test_rates,test_rates_api,test_sensitive,test_rate_importers}.py
frontend/src/features/
├── labor-rates/                       # Administration › Coûts horaires
└── employees/SensitiveTab.tsx · AccessLogTab.tsx · CostSummary.tsx
```

---

### Task 1: Coûts horaires standard

**Files:**
- Create: `backend/apps/people/models/rates.py`, `backend/apps/people/services/rates.py`, `backend/apps/people/api/rates.py`, `backend/apps/people/migrations/0003_rates.py`, `backend/apps/people/tests/{test_rates,test_rates_api}.py`
- Modify: `backend/apps/people/apps.py` (audit), `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `RateSource(TextChoices)` : `MANUAL` « Saisie », `CONTRACT` « Contrat de travail », `ERP` « ERP ».
  - `LaborRate(BaseModel)` : `organisation`, `trade` (FK, PROTECT), `category` (`EmployeeCategory`), `hourly_cost` (`Decimal(14,3)`, > 0), `valid_from`, `valid_to` (nullable : en vigueur), `source` (défaut `MANUAL`), `external_ref` (`CharField(50)`). Pas de suppression logique (l'historique reste ; une erreur se corrige par une modification ou une suppression explicite).
  - `services.rates` : `add_labor_rate(*, organisation, trade, category, hourly_cost, valid_from, source="MANUAL", external_ref="", user=None) -> LaborRate` (ferme la période ouverte la veille de `valid_from` si elle commence avant ; refus `valid_from` « Une période existe déjà à cette date. » si `valid_from` tombe dans une période fermée ou si un taux commence le même jour ou après) ; `update_labor_rate(rate, **changes)` (coût, source, référence ; les dates ne changent pas) ; `delete_labor_rate(rate)` (rouvre la période précédente si elle avait été fermée par celle-ci) ; `rate_on(trade, category, on: date) -> LaborRate | None` ; `standard_cost(employee, on: date) -> Decimal | None` (métier principal × catégorie de la personne ; `None` sans métier ou sans taux).
  - API (`OrganisationScopedViewSet`, `people.<action>_laborrate`) : `/labor-rates/?trade=&category=&on=&current=true` ; `LaborRateSerializer = {id, trade, trade_code, trade_name, category, hourly_cost, valid_from, valid_to, source, external_ref, is_current}` (dates en lecture seule en modification) ; `/export/` ; l'`EmployeeSerializer` gagne `standard_cost` (lecture, à la date du jour, pour qui a `people.view_laborrate`, sinon `null`).
  - `system_roles` : `LABOR_RATE_READ = ("people.view_laborrate",)` ; `LABOR_RATE_ALL` = + add/change/delete ; Resp. maint. : `LABOR_RATE_ALL` ; RH : `LABOR_RATE_READ` ; Direction : `VIEW_ALL`.

- [ ] **Step 1: Écrire les tests** — `test_rates.py` : un taux ouvert puis un nouveau taux au 1er janvier : le premier se ferme au 31 décembre ; `rate_on` au 15 juin de chaque année ; un taux daté dans une période fermée refusé ; deux taux le même jour refusés ; supprimer le dernier taux rouvre le précédent ; `standard_cost` d'un technicien mécanicien ; `None` sans métier, `None` sans taux ; coût ≤ 0 refusé. `test_rates_api.py` : le responsable crée un taux (201) ; le RH lit, ne crée pas (403) ; la Direction lit ; un technicien reçoit 403 ; filtre `current=true` ; `standard_cost` présent pour le responsable sur une fiche, `null` pour le chef d'équipe ; export (en-têtes).

- [ ] **Step 2: Lancer les tests et les voir échouer** (`ImportError` sur `LaborRate`).
- [ ] **Step 3: Écrire modèle, migration, services, vues ; rôles ; schéma.**
- [ ] **Step 4: Suite complète, `ruff`, `makemigrations --check`, `spectacular --fail-on-warn`.**

---

### Task 2: Taux individuels (administrateur)

**Files:**
- Create: `backend/apps/people/migrations/0004_employee_rates.py`
- Modify: `backend/apps/people/models/rates.py` (`EmployeeRate`), `backend/apps/people/services/rates.py`, `backend/apps/people/api/rates.py`, `backend/apps/people/tests/test_rates.py`, `backend/apps/people/tests/test_rates_api.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `EmployeeRate(BaseModel)` : `employee` (FK, CASCADE, `related_name="rates"`), `hourly_cost`, `valid_from`, `valid_to`, `source`, `external_ref`. Mêmes règles de période que `LaborRate` (`add_employee_rate`, `update_employee_rate`, `delete_employee_rate`). Non inscrit au journal d'audit général.
  - API : `GET · POST /employees/{employee_pk}/rates/`, `PATCH · DELETE /employees/{employee_pk}/rates/{id}/` (`people.view_employeerate` / `add` / `change` / `delete` : administrateur seulement, rôle valable sur le site de la fiche) ; chaque lecture et chaque écriture journalisent (`VIEW` / `UPDATE`, champ `hourly_rate`) via la tâche 3 ; `EmployeeRateSerializer = {id, hourly_cost, valid_from, valid_to, source, external_ref, is_current}`.
  - Le taux individuel ne sert pas à valoriser les OT (D25) : `standard_cost` l'ignore.
- [ ] **Step 1: Tests** — l'administrateur ajoute deux taux successifs (fermeture automatique) ; le responsable, le RH et la Direction reçoivent 403 ; `standard_cost` reste le coût standard malgré un taux individuel ; aucune entrée du journal d'audit général pour un `EmployeeRate`.
- [ ] **Step 2–4.**

---

### Task 3: Contact d'urgence et journal des accès

**Files:**
- Create: `backend/apps/people/models/sensitive.py`, `backend/apps/people/services/sensitive.py`, `backend/apps/people/api/sensitive.py`, `backend/apps/people/migrations/0005_sensitive.py`, `backend/apps/people/tests/test_sensitive.py`
- Modify: `backend/apps/core/rbac.py` (`VIEW_ALL` sans les permissions sensibles), `backend/apps/core/system_roles.py`, `backend/apps/people/api/rates.py` (journalisation), `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `EmergencyContact(BaseModel)` : `employee` (OneToOne, CASCADE, `related_name="emergency_contact"`), `full_name`, `relationship` (`CharField(50)`), `phone`. Non inscrit au journal d'audit général.
  - `AccessAction(TextChoices)` : `VIEW` « Consultation », `UPDATE` « Modification », `EXPORT` « Export », `ANONYMIZE` « Anonymisation ».
  - `PersonalDataAccessLog` (`bigint`, immuable) : `organisation`, `viewer` (FK utilisateur, SET_NULL), `employee` (FK, CASCADE), `action`, `fields` (`ArrayField` de `CharField`), `remote_addr`, `at` (`auto_now_add`). Permission de lecture `people.view_personaldataaccesslog`.
  - `services.sensitive` : `log_access(*, viewer, employee, action, fields, remote_addr="")` ; `read_sensitive(employee, *, viewer, remote_addr) -> dict` (journalise `VIEW`, champs `emergency_contact`) ; `update_emergency_contact(employee, *, viewer, remote_addr, full_name, relationship, phone)` (création ou mise à jour ; tous les champs vides = suppression ; journalise `UPDATE` avec les champs modifiés).
  - `core.system_roles.SENSITIVE_PERMISSIONS = ("people.view_emergencycontact", "people.view_employeerate", "people.view_personaldataaccesslog")` (déclarées dans `core`, qui n'importe pas `people`).
  - API : `GET · PATCH /employees/{id}/sensitive/` (`{emergency_contact: {full_name, relationship, phone} | null}` ; lecture `people.view_emergencycontact`, écriture `people.change_emergencycontact`, sur le site de la fiche ; la fiche doit être visible) ; `GET /employees/{id}/access-log/` (`people.view_personaldataaccesslog` ; paginé, du plus récent) → `{viewer_name, action, fields, remote_addr, at}`.
  - `rbac.resolve_permissions(VIEW_ALL)` exclut `SENSITIVE_PERMISSIONS`.
  - `system_roles` : Resp. maint. : `people.view_emergencycontact` ; RH : `view_emergencycontact`, `add/change/delete_emergencycontact`, `view_personaldataaccesslog` ; Admin : `ALL`.
- [ ] **Step 1: Tests** — le RH saisit un contact (PATCH), le responsable le lit, chacun ajoute une ligne au journal (`UPDATE` puis `VIEW`, champ `emergency_contact`, adresse) ; le chef d'équipe et la Direction reçoivent 403 et n'ajoutent aucune ligne ; le journal d'audit général ne contient aucune entrée pour `EmergencyContact` ; la Direction n'a aucune des trois permissions sensibles après `sync_system_roles` ; `access-log` : le RH le lit, le responsable reçoit 403 ; la lecture des taux individuels par l'administrateur ajoute une ligne `VIEW` (`hourly_rate`) ; vider les trois champs supprime le contact.
- [ ] **Step 2–4.**

---

### Task 4: Imports des coûts horaires et des taux individuels

**Files:**
- Create: `backend/apps/people/importers/{labor_rates,employee_rates}.py`, `backend/apps/people/tests/test_rate_importers.py`
- Modify: `backend/apps/people/apps.py`

**Interfaces:**
- Produces:
  - `LaborRatesImporter` (ressource `labor_rates`, « Coûts horaires standard », permission `people.add_laborrate`) : colonnes `trade`* « Métier (code) », `category`* « Catégorie », `hourly_cost`* « Coût horaire », `valid_from`* « Date d'effet », `source` « Source » (Saisie, Contrat de travail, ERP ; défaut Contrat), `external_ref` « Référence externe ». Même métier, même catégorie et même date d'effet → coût mis à jour ; date postérieure → nouveau taux (l'ancien se ferme).
  - `EmployeeRatesImporter` (ressource `employee_rates`, « Taux individuels », permission `people.add_employeerate`) : colonnes `employee_number`* « Matricule » (sinon `external_ref` de la fiche), `hourly_cost`*, `valid_from`*, `source`, `external_ref`. Chaque ligne importée journalise un `UPDATE` (`hourly_rate`).
- [ ] **Step 1: Tests** — deux taux standard sur deux années (l'ancien fermé) ; métier inconnu → « Métier (code) » ; catégorie inconnue → « Catégorie » ; même date → mise à jour du coût ; taux individuels retrouvés par matricule puis par référence externe ; matricule inconnu → « Matricule » ; l'import des taux individuels n'est proposé qu'à l'administrateur, celui des coûts standard au responsable « tous sites ».
- [ ] **Step 2–4.**

---

### Task 5: Frontend : coûts horaires

**Files:**
- Create: `frontend/src/features/labor-rates/{api.ts,LaborRatesPage.tsx,LaborRateDialog.tsx,labor-rates.test.tsx}`
- Modify: router (`/administration/labor-rates`), Sidebar (Administration « Coûts horaires », `people.view_laborrate`), locales, `test/fixtures.ts`

**Interfaces:**
- Produces: tableau « en vigueur » métier × catégorie (coût en TND à trois décimales, date d'effet, source) ; historique d'une case (périodes successives) ; « Nouveau taux » (métier, catégorie, coût, date d'effet, source, référence) avec l'aide « Le taux en vigueur sera clos la veille » ; modification du coût, suppression ; export ; lecture seule sans `people.add_laborrate`.
- [ ] **Step 1: Tests** — tableau des taux en vigueur ; création (POST `trade`, `category`, `hourly_cost`, `valid_from`, `source`) ; l'erreur de période de l'API s'affiche sous la date ; le RH voit le tableau sans bouton ; l'historique d'une case liste les périodes.
- [ ] **Step 2–4** — `npm run test`, `lint`, `typecheck`, `prettier --check`.

---

### Task 6: Frontend : données sensibles, taux individuels et journal des accès

**Files:**
- Create: `frontend/src/features/employees/{SensitiveTab.tsx,EmployeeRatesSection.tsx,AccessLogTab.tsx,CostSummary.tsx,sensitive.test.tsx}`
- Modify: `frontend/src/features/employees/EmployeePage.tsx` (onglets), `frontend/src/features/employees/EmployeeForm.tsx` (coût standard), locales, `test/server.ts`

**Interfaces:**
- Produces:
  - Onglet **Général** : « Coût standard applicable : 18,500 TND/h (Mécanique · Technicien) » ou « non défini » (si `standard_cost` est fourni).
  - Onglet **Données sensibles** (avec `people.view_emergencycontact` ou `people.view_employeerate`) : bandeau « Consultation journalisée » et bouton « Afficher » ; le contenu n'est demandé qu'au clic (une consultation = une ligne du journal) ; contact d'urgence (formulaire avec `people.change_emergencycontact`) ; taux individuels datés avec leur source (administrateur : ajout, modification, suppression).
  - Onglet **Accès** (avec `people.view_personaldataaccesslog`) : qui, quand, quelle action, quels champs.
- [ ] **Step 1: Tests** — rien n'est demandé avant « Afficher », puis GET `sensitive` ; enregistrement du contact (PATCH) ; le responsable voit le contact sans pouvoir le modifier ; le chef d'équipe n'a pas l'onglet ; l'administrateur ajoute un taux individuel (POST `rates`) ; l'onglet Accès liste les consultations ; le coût standard s'affiche dans l'onglet Général.
- [ ] **Step 2–4.**

---

### Task 7: Jeu de démonstration, documentation et vérification de bout en bout

**Files:**
- Create: `backend/apps/people/tests/test_seed_rates.py`
- Modify: `backend/apps/people/seed.py` (`seed_rates`, enregistré après `seed_people`), `docs/conception/00-synthese.md` (E31), `02-modele-de-donnees.md` § 10, `03-api.md` § 13, `README.md`, `CLAUDE.md`

**Interfaces:**
- Produces: `seed_rates(org) -> str` (« 40 coûts standard, 3 taux individuels, 11 contacts d'urgence »), idempotent ; contenu pinné : pour les 5 métiers × 4 catégories, une période 2025 close et une période ouverte au 1er janvier 2026 (source « Contrat de travail ») ; base 2026 par catégorie : Opérateur 12,500, Technicien 18,500, Agent de maîtrise 24,000, Cadre 38,000 TND/h, majorée de 1,000 pour Automatisme et Électricité ; 2025 = 2026 × 0,93 arrondi au millième (Mécanique · Technicien : 17,205) ; 3 taux individuels (source ERP) ; contacts d'urgence pour 11 des 23 internes ; aucune ligne de journal d'accès créée par le jeu.
- [ ] **Step 1: Test** — nombres attendus ; second passage identique ; `standard_cost` de `technicien@demo.gmao` (Mécanique · Technicien) au 1er juin 2026 = 18,500 et au 1er juin 2025 = 17,205 ; journal d'accès vide après le jeu.
- [ ] **Step 2–4** ; `seed_demo` sur la pile (deux fois).
- [ ] **Step 5:** consigner E31 (les 5 points de la section « Écarts ») et mettre la conception à jour.
- [ ] **Step 6:** vérification complète (backend et frontend, build compris).
- [ ] **Step 7:** pile : script par le proxy Vite : coûts standard (création, fermeture de la période, refus d'un chevauchement), coût standard sur une fiche, taux individuel par l'administrateur, 403 pour le responsable, contact d'urgence (RH écrit, responsable lit, chef d'équipe et Direction refusés), journal des accès, imports `labor_rates` et `employee_rates` ; objets d'essai supprimés ensuite.

## Contrôles manuels (navigateur)

1. `admin@demo.gmao` : Administration › Coûts horaires : ajouter un taux 2027 pour Mécanique · Technicien ; la ligne 2026 se clôt au 31 décembre 2026.
2. Fiche d'un technicien › Général : coût standard applicable ; › Données sensibles › « Afficher » : contact d'urgence et taux individuels ; › Accès : la consultation apparaît.
3. `rh@demo.gmao` : modifier un contact d'urgence ; pas de taux individuels.
4. `direction@demo.gmao` : la fiche s'ouvre, sans onglet « Données sensibles ».
