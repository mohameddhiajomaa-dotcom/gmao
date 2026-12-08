# Phase 1 — Lot 6.1 : Demandes d'intervention et ordres de travail — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Lot 5 validé le 2026-11-09 (« commencer le lot 6 »). Choix du 2026-11-09 : lot 6 en **deux plans** — ce plan (6.1 : DI et OT jusqu'à l'exécution : workflow, tâches, ressources, coûts), puis le lot 6.2 « Sécurité, clôture et historique » (`2026-11-09-phase1-lot6-2-securite-cloture.md`) ; **approbation directe pour qui peut approuver** ; signature dessinée (6.2) ; jeu de démo d'environ **60 DI et 50 OT** au total (6.1 : l'état du jour ; 6.2 : l'historique sur 18 mois).

**Goal:** Le cœur des interventions : n'importe quel utilisateur signale un problème (DI, avec photo, depuis la fiche machine ouverte par son QR code) et suit sa demande ; le responsable trie (rejet motivé, fusion, conversion en OT pré-rempli) ; l'OT suit un workflow de statuts configurable et historisé, porte sa checklist, sa main d'œuvre prévue et réelle (chronomètre ou saisie, au coût standard), ses pièces, son outillage, sa sous-traitance, ses sous-OT, son temps d'arrêt et ses coûts.

**Architecture:** Nouvelle app `work`, au-dessus de `people`, `assets`, `inventory`, `locations` et `core` (01-architecture § 2.3) ; aucune de ces apps ne la connaît (les contrôles passent par les registres existants : `people.register_history_check`, `core.targets`, recherche, audit). Le workflow est en base (D4) : des statuts libres rattachés aux 9 états système, des transitions avec leur permission ; les règles sont attachées aux états système par un registre de gardes que le lot 6.2 complète (LOTO, règle 1). Les droits d'exécution dépendent de l'OT (technicien : les siens ; chef d'équipe : ceux de son équipe), sur le modèle des droits d'objet du lot 5.1.

**Tech Stack:** existant ; aucune nouvelle dépendance.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 5, § 6 (sauf sécurité et clôture : 6.2), § 9.10 (pointage), § 15 (création de DI par QR), règle 18 ; conception : [00-synthese](../../conception/00-synthese.md) D2, D4, D7, D8, D25, Q4, Q8, Q20 ; [01-architecture](../../conception/01-architecture.md) § 2.3 et 3.1 ; [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 8 ; [03-api](../../conception/03-api.md) § 10 et 11 ; [04-ecrans](../../conception/04-ecrans.md) § 3.4 et 3.5.

## Global Constraints

- SPEC 5 : « Création rapide par n'importe quel utilisateur, sur le web ou sur mobile (scan du QR code de la machine). » ; « Contenu : machine, description, photo, urgence, arrêt de production (oui/non). » ; « Le responsable trie chaque DI : rejet motivé, fusion d'un doublon, ou conversion en OT pré-rempli. » ; « Le demandeur suit le statut de sa DI. »
- SPEC 6 : types « correctif, préventif systématique, préventif conditionnel, prédictif, amélioratif, réglementaire, sécurité » ; workflow configurable, par défaut « Brouillon → En attente d'approbation → Approuvé → Planifié → En attente de pièces → En cours → Terminé → Clôturé (+ Annulé) », « Chaque changement est historisé : date, utilisateur, commentaire » ; priorité de 1 à 5 ; « Checklist de tâches, avec un résultat OK, NOK ou une valeur mesurée » ; « Ressources prévues et réelles : main d'œuvre (métier, intervenant, heures), pièces, outillage, sous-traitance » ; « Dates prévues et réelles, et temps d'arrêt machine (début/fin) » ; « Sous-OT, pièces jointes, commentaires » ; « Coût de l'OT calculé automatiquement : heures × coût horaire + pièces au CUMP + sous-traitance. Le coût d'arrêt (durée × coût horaire d'arrêt) est affiché à part. »
- SPEC 9.10 : « Pointage des heures par OT : chronomètre sur mobile, ou saisie manuelle. »
- D25 : les OT sont valorisés au **coût standard** en vigueur à la date du pointage (`people.services.rates.standard_cost(employee, on)`), jamais au taux individuel. Q4 : pièces au **coût de référence** de l'article en phase 1 (CUMP en 2A).
- Matrice des rôles : DI — Admin Tout ; Resp. maint., Méthodes : Tout + tri ; Chef d'équipe, Technicien, Magasinier, Acheteur, RH : C, L ; Demandeur : C, L (les siennes) ; Direction : L. OT — Admin Tout ; Resp. maint. : Tout + approuver + clôturer ; Méthodes : C, M, planifier ; Chef d'équipe : L, exécuter et réaffecter les OT de son équipe ; Technicien : L, exécuter ses OT (Q8) ; Magasinier, Acheteur : L ; RH, Demandeur : – ; Direction : L. Workflow : Admin Tout ; Resp. maint., Méthodes : M ; Direction : L.
- Montants en `Decimal(14,3)` (TND) ; heures en `Decimal(7,2)` ; fuseau `Africa/Tunis`.
- Codes : `DI-{YYYY}-{SEQ:5}` et `OT-{YYYY}-{SEQ:5}` par `core.services.numbering.next_code` (séquences `WR` et `WO` existantes).
- Conventions des lots précédents (services et `ValidationError` par champ, `BusinessRuleError` avec code stable, verrou optimiste `version` / 409 `stale_version`, audit, suppression logique, i18n FR/EN, commandes Docker, schéma et types régénérés, `ruff format --check`, worker redémarré après ajout d'un importeur ou d'une tâche).

## Review Focus

- **Exécution par la bonne personne** : un technicien ne démarre, ne pointe et ne coche que les OT où il est intervenant prévu ou responsable ; un chef d'équipe agit sur les OT de son équipe (équipe de l'OT ou intervenant membre) et pas sur ceux d'une autre équipe ; un magasinier lit sans agir → tests tâches 3 et 5.
- **Transitions** : une transition absente du workflow est refusée ; une transition dont la permission manque est refusée (403) ; un commentaire exigé manquant est refusé ; chaque changement écrit une ligne d'historique (de, vers, qui, quand, commentaire) ; un OT clôturé ou annulé ne se modifie plus → tests tâches 1 et 3.
- **DI d'un autre** : le demandeur ne voit que ses DI (liste, fiche, photos) ; il annule la sienne tant qu'elle n'est pas triée, pas celle d'un autre ; une DI déjà triée ne se trie pas deux fois ; une DI ne fusionne pas dans elle-même ni dans une DI fermée → tests tâche 2.
- **Chronomètre** : un seul chronomètre actif par personne (le second est refusé et nomme l'OT en cours) ; un OT ne passe pas « Terminé » tant qu'un chronomètre y tourne ; une personne sans coût standard pointe quand même (coût non défini, signalé) → tests tâches 5 et 6.
- **Coûts** : le coût réel suit chaque pointage, pièce et sous-traitance ; un pointage garde le coût standard du jour où il a eu lieu même si le taux change ensuite ; la perte de production utilise le coût d'arrêt de la machine, même si l'OT vise un composant → tests tâche 6.

## Hors périmètre de ce lot

- **Lot 6.2** : permis de travail, LOTO (garde de « En cours » et de « Terminé »), EPI requis, codes de défaillance, rapport et signature, règle 1 (clôture d'un correctif), règle 2 (machine « En panne » puis « En service »), PDF du bon de travail, historique de démonstration sur 18 mois.
- **Phase 2A** : sorties et retours de magasin, réservations, CUMP, « Remplacer un composant » (règle 5), disponibilité des pièces.
- **Phase 2B** : gammes et OT préventifs, planning et Gantt, contrôles d'affectation (habilitations, compétences, formation machine, disponibilité), forçage (règle 21), astreinte (règle 16), compétences et habilitations requises.
- **Phase 3** : incidents de sécurité, feuilles de temps, PWA hors ligne, contrats de sous-traitance et lignes de BC.
- **Lot 7** : remontée des coûts (règle 3), MTBF, MTTR, disponibilité, tableau de bord.

## Écarts à la conception (consignés à la tâche 11, écart E32)

1. Types d'OT alignés sur SPEC 6 : catégories système `CORRECTIVE`, `PREVENTIVE_TIME`, `PREVENTIVE_CONDITION`, `PREDICTIVE`, `IMPROVEMENT`, `REGULATORY`, `SAFETY` (le lot 2.1 en avait 4 ; `PREVENTIVE` devient `PREVENTIVE_TIME`, `INSPECTION` devient `REGULATORY`).
2. Permissions d'action sur l'OT : `approve`, `plan`, `execute`, `close`, `cancel` ; droits d'objet `execute_own_workorder` (technicien) et `execute_team_workorder` (chef d'équipe), `view_own_workrequest` (demandeur). Approbation directe (Brouillon → Approuvé) pour qui peut approuver ; une DI convertie par un approbateur donne un OT « Approuvé », sinon « En attente d'approbation ».
3. Chronomètre : « Démarrer » et « Arrêter » (« Pause » arrête, « Reprendre » redémarre une nouvelle période) ; un seul chronomètre actif par personne ; pas de passage à « Terminé » tant qu'un chronomètre tourne. Résultats des tâches et chronomètre en « En cours » seulement ; saisie manuelle des heures jusqu'à la clôture.
4. Pièces en phase 1 : quantité prévue et quantité utilisée déclarée, sans mouvement de stock ; coût unitaire figé au coût de référence de l'article à la saisie ; pièce hors catalogue avec un coût saisi.
5. Coût prévu = heures prévues × effectif × coût standard (de la personne affectée, sinon du métier en catégorie Technicien) + pièces prévues + sous-traitance estimée ; coût réel = pointages + pièces utilisées + sous-traitance réelle ; perte de production à part = durée d'arrêt × coût horaire d'arrêt de la machine (racine de l'arbre de la cible).
6. Sous-OT sur un seul niveau, même site ; un OT ne se clôture pas tant qu'un sous-OT est ouvert.
7. DI : machine ou emplacement obligatoire ; le demandeur annule sa DI tant qu'elle n'est pas triée ; la DI passe « Résolue » à la clôture de son OT ; priorité de l'OT déduite de l'urgence (Urgente avec arrêt → 1, Urgente → 2, Normale → 3, Basse → 4) ; les pièces jointes d'une DI suivent les droits de la DI (droit d'objet ajouté aux cibles de documents).

## Structure des fichiers

```text
backend/apps/work/
├── apps.py · permissions.py · selectors.py · seed.py
├── models/{__init__,workflow,requests,orders,execution}.py
├── services/{__init__,workflow,requests,orders,tasks,labor,resources,costs}.py
├── api/{__init__,workflow,requests,orders,tasks,labor,resources}.py
└── tests/{conftest,test_workflow,test_requests,test_requests_api,test_orders,test_orders_api,test_tasks,test_labor,test_resources_costs,test_seed}.py
frontend/src/features/
├── work-requests/     # Nouvelle demande, Mes demandes, Tri des demandes
├── work-orders/       # liste, création, fiche et onglets
├── workflow/          # Administration › Workflow des OT
└── assets/AssetPicker.tsx
```

---

### Task 1: App `work`, types d'OT et workflow configurable

**Files:**
- Create: `backend/apps/work/{__init__,apps,permissions,selectors}.py`, `backend/apps/work/models/{__init__,workflow}.py`, `backend/apps/work/services/{__init__,workflow}.py`, `backend/apps/work/api/{__init__,workflow}.py`, `backend/apps/work/migrations/0001_initial.py`, `backend/apps/core/migrations/00xx_wo_type_categories.py`, `backend/apps/work/tests/{__init__,conftest,test_workflow}.py`
- Modify: `backend/apps/core/lookup_domains.py`, `backend/config/settings/base.py` (`apps.work` après `apps.people`), `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `lookup_domains` « wo_type » : catégories `CORRECTIVE` « Correctif », `PREVENTIVE_TIME` « Préventif systématique », `PREVENTIVE_CONDITION` « Préventif conditionnel », `PREDICTIVE` « Prédictif », `IMPROVEMENT` « Amélioratif », `REGULATORY` « Réglementaire », `SAFETY` « Sécurité » ; valeurs par défaut `CORR`, `PREV`, `PCOND`, `PRED`, `AMEL`, `REGL`, `SECU` (mêmes libellés, anglais : Corrective, Time-based preventive, Condition-based preventive, Predictive, Improvement, Regulatory, Safety). Migration de données `core` : `PREVENTIVE` → `PREVENTIVE_TIME` (libellé « Préventif systématique ») ; valeur `INSP` → code `REGL`, catégorie `REGULATORY`, libellé « Réglementaire » ; les valeurs manquantes sont créées par `ensure_reference_data` (post_migrate).
  - `BaseState(TextChoices)` : `DRAFT` « Brouillon », `WAITING_APPROVAL` « En attente d'approbation », `APPROVED` « Approuvé », `PLANNED` « Planifié », `WAITING_PARTS` « En attente de pièces », `IN_PROGRESS` « En cours », `COMPLETED` « Terminé », `CLOSED` « Clôturé », `CANCELLED` « Annulé ». `FINAL_STATES = {CLOSED, CANCELLED}` ; `OPEN_STATES` = les autres.
  - `WorkOrderStatus(BaseModel)` : `organisation`, `code` (`CharField(30)`), `label_fr`, `label_en`, `base_state`, `color` (`#rrggbb`), `rank`, `is_initial`, `is_active`. Unicité `(organisation, code)` ; un seul `is_initial` par organisation, à l'état `DRAFT`.
  - `WorkOrderTransition(BaseModel)` : `organisation`, `from_status`, `to_status` (FK `WorkOrderStatus`, CASCADE), `required_permission` (`CharField(100)`), `comment_required` (bool), `wo_type_categories` (`ArrayField(CharField(30))`, vide = tous les types). Unicité `(from_status, to_status)`.
  - `services.workflow.ensure_workflow(organisation)` (idempotent ; appelé par `post_migrate` et à la création d'une organisation) : un statut par état système (code = état, libellés ci-dessus, couleurs grises → vertes, `DRAFT` initial) et les transitions par défaut :

    | De | Vers | Permission | Commentaire |
    |---|---|---|---|
    | DRAFT | WAITING_APPROVAL | `work.change_workorder` | non |
    | DRAFT, WAITING_APPROVAL | APPROVED | `work.approve_workorder` | non |
    | WAITING_APPROVAL | DRAFT | `work.approve_workorder` | oui |
    | APPROVED, WAITING_PARTS | PLANNED | `work.plan_workorder` | non |
    | APPROVED, PLANNED, IN_PROGRESS | WAITING_PARTS | `work.execute_workorder` | oui |
    | APPROVED, PLANNED, WAITING_PARTS | IN_PROGRESS | `work.execute_workorder` | non |
    | IN_PROGRESS | COMPLETED | `work.execute_workorder` | non |
    | COMPLETED | IN_PROGRESS | `work.execute_workorder` | oui |
    | COMPLETED | CLOSED | `work.close_workorder` | non |
    | DRAFT, WAITING_APPROVAL, APPROVED, PLANNED, WAITING_PARTS | CANCELLED | `work.cancel_workorder` | oui |

  - `services.workflow` : `register_guard(base_state: str, guard: Callable[[WorkOrder], list[str]])` (conditions manquantes, en clair ; le lot 6.2 y ajoute LOTO et règle 1), `register_hook(base_state: str, hook: Callable[[WorkOrder, User], None])` (effets à l'entrée d'un état), `available_transitions(work_order, user) -> list[dict]` (`{transition, to_status, comment_required, missing: list[str]}`, seulement celles que l'utilisateur a le droit de faire), `apply_transition(work_order, *, to_status, user, comment="") -> WorkOrder` (défini et testé à la tâche 3) ; `save_status`, `save_transition`, `delete_status` (refus `in_use` si des OT l'ont) — édition par l'administration.
  - `permissions.py` : `has_wo_perm(user, perm: str, work_order) -> bool` — `work.execute_workorder` est satisfait par la permission sur le site de l'OT, ou par `work.execute_own_workorder` si la fiche liée à l'utilisateur est responsable de l'OT ou intervenant prévu, ou par `work.execute_team_workorder` si l'OT est de l'une des équipes dont sa fiche est chef ou si un intervenant prévu en est membre ; les autres permissions par le site seulement. `can_change(user, wo)` (`change_workorder` sur le site), `can_execute(user, wo)`, `can_assign(user, wo)` (`plan_workorder` ou `change_workorder` sur le site, ou `execute_team_workorder` sur cet OT : « réaffecter »).
  - `selectors.machine_of(asset) -> Asset` (racine de l'arbre : `asset.ancestor_ids[0]`, ou l'actif lui-même).
  - API (`OrganisationScopedViewSet`) : `/work-order-statuses/` (`{id, code, label_fr, label_en, label, base_state, color, rank, is_initial, is_active}` ; `label` dans la langue de la requête) et `/work-order-transitions/?from_status=` (`{id, from_status, to_status, required_permission, comment_required, wo_type_categories}`) ; droits `work.<action>_workorderstatus|workordertransition`.
  - `system_roles` : `MANAGED_APPS` + `work` ; `WORKFLOW_READ = (view_workorderstatus, view_workordertransition)` ; `WORKFLOW_EDIT` = lecture + `change_*` des deux ; Admin `ALL` ; Resp. maint., Méthodes : `WORKFLOW_EDIT` ; Direction `VIEW_ALL` ; tous les rôles qui lisent les OT (tâche 3) reçoivent `WORKFLOW_READ`.

- [ ] **Step 1: Écrire les tests** — `test_workflow.py` : une organisation a 9 statuts et les transitions du tableau (2ᵉ appel de `ensure_workflow` sans doublon) ; les catégories des types d'OT après migration (`PREV` → `PREVENTIVE_TIME`, `REGL` → `REGULATORY`, sept valeurs) ; un deuxième statut initial refusé ; un statut utilisé ne se supprime pas (`in_use`, testé à la tâche 3) ; `has_wo_perm` : technicien affecté oui, technicien non affecté non, chef de l'équipe de l'OT oui, chef d'une autre équipe non (fixtures OT minimales via `conftest.py`, modèle `WorkOrder` créé à la tâche 3 : ces tests-là y sont ajoutés) ; le responsable « tous sites » renomme un statut (200) ; le technicien lit les statuts, ne les modifie pas (403).
- [ ] **Step 2: Les voir échouer** — `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/work -q` → erreur de collecte (`apps.work` absente).
- [ ] **Step 3: Écrire l'app, les modèles, `ensure_workflow`, les migrations (dont celle de `core`), les vues, les rôles ; schéma.**
- [ ] **Step 4: Suite complète, `ruff check`, `ruff format --check`, `makemigrations --check`, `spectacular --fail-on-warn`.**

---

### Task 2: Demandes d'intervention (modèle, services, API)

**Files:**
- Create: `backend/apps/work/models/requests.py`, `backend/apps/work/services/requests.py`, `backend/apps/work/api/requests.py`, `backend/apps/work/migrations/0002_requests.py`, `backend/apps/work/tests/{test_requests,test_requests_api}.py`
- Modify: `backend/apps/core/targets.py` (droit d'objet facultatif), `backend/apps/core/models/notifications.py` (+ `WR_STATUS` « Suivi de mes demandes », migration `core`), `backend/apps/work/apps.py`, `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: `next_code(org_id, ObjectType.WR)` ; `notify(recipients, EventType.WR_STATUS, title=, body=, link=)` ; `selectors.machine_of`.
- Produces:
  - `Urgency` : `LOW` « Basse », `NORMAL` « Normale », `URGENT` « Urgente ». `RequestStatus` : `SUBMITTED` « Soumise », `REJECTED` « Rejetée », `MERGED` « Fusionnée », `CONVERTED` « Convertie en OT », `RESOLVED` « Résolue », `CANCELLED` « Annulée ». `RequestSource` : `WEB`, `QR`.
  - `WorkRequest(BaseModel, SoftDeleteModel)` : `site` (déduit de la cible), `code` (unique dans l'organisation, via `organisation` dénormalisé), `asset` (FK, PROTECT, nullable), `location` (FK, PROTECT, nullable ; l'un des deux obligatoire), `title` (`CharField(200)`), `description`, `urgency` (défaut `NORMAL`), `production_stopped`, `status` (défaut `SUBMITTED`), `source` (défaut `WEB`), `requested_by` (FK User, PROTECT), `requested_at`, `triaged_by`, `triaged_at`, `rejection_reason`, `merged_into` (FK self, nullable), `work_order` (FK `WorkOrder`, SET_NULL, nullable ; ajouté à la tâche 3). Méta : permissions `view_own_workrequest` « Voir ses demandes », `triage_workrequest` « Trier les demandes ».
  - `services.requests` : `create_request(*, user, asset=None, location=None, title, description="", urgency, production_stopped=False, source="WEB") -> WorkRequest` (site de la cible ; cible d'un site où l'utilisateur a `add_workrequest`, sinon `asset`/`location` « Cible inconnue. » ; machine réformée refusée `asset` « Machine réformée. ») ; `cancel_request(wr, *, user)` (le demandeur, ou un trieur ; `SUBMITTED` seulement, sinon `BusinessRuleError(code="not_open")`) ; `reject_request(wr, *, user, reason)` (motif obligatoire `reason` « Indiquez le motif du rejet. ») ; `merge_request(wr, *, into, user)` (`into` : même site, `SUBMITTED` ou `CONVERTED` avec un OT ouvert, différent de `wr` ; sinon `into` « Choisissez une demande ouverte du même site. ») ; `convert_request(wr, *, user, **overrides) -> WorkOrder` (tâche 3) ; `similar_requests(wr) -> QuerySet` (même machine, autres DI `SUBMITTED` ou `CONVERTED` avec OT ouvert) ; `priority_for(urgency, production_stopped) -> int` (1, 2, 3, 4 selon l'écart 7). Chaque tri remplit `triaged_by`, `triaged_at` et notifie le demandeur (`WR_STATUS`, lien `/requests`) ; un tri sur une DI non `SUBMITTED` → `BusinessRuleError(code="already_triaged")`.
  - Visibilité `visible_requests(user)` : DI des sites où l'utilisateur a `view_workrequest`, plus les siennes avec `view_own_workrequest`.
  - API `/work-requests/` (lecture : `view_workrequest` ou `view_own_workrequest` ; création : `add_workrequest` ; modification : `change_workrequest`, `SUBMITTED` seulement) ; filtres `site`, `status`, `urgency`, `asset` (la machine et ses composants), `mine` (bool), `open` (bool : `SUBMITTED`), `search` (code, titre) ; tri par défaut : urgence (Urgente d'abord) puis `requested_at`. `WorkRequestSerializer = {id, site, site_code, code, asset, asset_code, asset_name, machine (ref), location, location_name, title, description, urgency, production_stopped, status, source, requested_by, requested_by_name, requested_at, triaged_by_name, triaged_at, rejection_reason, merged_into, merged_into_code, work_order, work_order_code, work_order_state, can_cancel}` (`work_order_state` : état système de l'OT, pour le suivi du demandeur, qui ne lit pas les OT). Actions : `POST /{id}/reject/ {reason}`, `/merge/ {into}`, `/convert/ {…overrides}` (tâche 3), `/cancel/` ; `GET /{id}/similar/` ; `/history/`.
  - `core.targets.register(…, access: Callable[[User, Model, bool], bool] | None = None)` : si fourni, remplace le contrôle par site (lecture `write=False`, écriture `write=True`). Cible `work.workrequest` : lecture si la DI est visible ; écriture si trieur, ou demandeur tant qu'elle est `SUBMITTED`.
  - `system_roles` : `WR_REQUEST = (add_workrequest, view_workrequest)` ; `WR_OWN = (add_workrequest, view_own_workrequest)` ; `WR_TRIAGE = WR_REQUEST + (change_workrequest, triage_workrequest)` ; Resp. maint., Méthodes : `WR_TRIAGE` ; Chef d'équipe, Technicien, Magasinier, Acheteur, RH : `WR_REQUEST` ; Demandeur : `WR_OWN` ; Direction : `VIEW_ALL`.
  - Audit : `WorkRequest`.

- [ ] **Step 1: Écrire les tests** — `test_requests.py` : création sur une machine (site et code `DI-2026-00001`) ; sur un emplacement ; sans cible refusée ; machine réformée refusée ; rejet sans motif refusé, puis avec motif (statut, `triaged_by`, notification du demandeur) ; un second tri → `already_triaged` ; fusion dans soi-même, dans une DI rejetée, dans une DI d'un autre site refusées ; annulation par le demandeur (`SUBMITTED`) puis refus après tri ; `priority_for` (4 cas) ; `similar_requests` : une DI ouverte sur un composant de la même machine est similaire, une DI rejetée ne l'est pas. `test_requests_api.py` : le demandeur crée (201, source `QR` acceptée) et ne voit que les siennes (liste, fiche d'un autre → 404) ; le technicien voit toutes les DI de son site ; le technicien ne rejette pas (403) ; le responsable rejette (200) ; tri par défaut (urgente d'abord, puis la plus ancienne) ; `mine=true` ; le demandeur attache une photo à sa DI (cible `work.workrequest:<id>`), pas à celle d'un autre (404) ; `work_order_state` présent pour une DI convertie (tâche 3).
- [ ] **Step 2: Les voir échouer** (`ImportError` sur `WorkRequest`).
- [ ] **Step 3: Écrire modèle, migration, services, vues, droit d'objet des cibles, événement de notification, rôles ; schéma.**
- [ ] **Step 4: Suite complète et contrôles.**

---

### Task 3: Ordres de travail (modèle, transitions, conversion d'une DI, API)

**Files:**
- Create: `backend/apps/work/models/orders.py`, `backend/apps/work/services/orders.py`, `backend/apps/work/api/orders.py`, `backend/apps/work/migrations/0003_orders.py`, `backend/apps/work/tests/{test_orders,test_orders_api}.py`
- Modify: `backend/apps/work/services/{workflow,requests}.py`, `backend/apps/work/models/requests.py` (`work_order`), `backend/apps/work/apps.py` (audit, recherche, cible, vue enregistrée), `backend/apps/core/models/saved_views.py` (+ `("work_orders", _("Ordres de travail"))`, migration `core`), `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: `next_code(org_id, ObjectType.WO)` ; `has_wo_perm`, `register_guard`, `register_hook` (tâche 1) ; `notify(…, EventType.APPROVAL_REQUIRED | WO_ASSIGNED | WR_STATUS, …)`.
- Produces:
  - `WorkOrder(BaseModel, SoftDeleteModel, VersionedModel)` : `site`, `organisation` (dénormalisé), `code`, `title` (`CharField(200)`), `description`, `wo_type` (FK `LookupValue` domaine `wo_type`, PROTECT), `priority` (`PositiveSmallIntegerField` 1–5, défaut 3), `asset` (nullable), `location` (nullable ; l'un des deux obligatoire, même site), `parent` (FK self, PROTECT, nullable), `status` (FK `WorkOrderStatus`, PROTECT), `base_state` (copie de l'état système, indexée), `team` (FK `people.Team`, SET_NULL, nullable, même site), `lead_employee` (FK `people.Employee`, SET_NULL, nullable, active, même site), `planned_start`, `planned_end`, `due_date`, `estimated_hours` (`Decimal(7,2)`), `actual_start`, `actual_end`, `production_stopped`, `downtime_start`, `downtime_end`, `estimated_cost`, `labor_cost`, `parts_cost`, `service_cost`, `total_cost`, `production_loss` (`Decimal(14,3)`, nullables sauf les quatre coûts réels à 0), `labor_cost_incomplete` (bool). Méta : permissions `approve_workorder` « Approuver un OT », `plan_workorder` « Planifier un OT », `execute_workorder` « Exécuter un OT », `execute_own_workorder` « Exécuter ses OT », `execute_team_workorder` « Exécuter les OT de son équipe », `close_workorder` « Clôturer un OT », `cancel_workorder` « Annuler un OT ».
  - `WorkOrderStatusHistory(models.Model)` (immuable, `bigint`) : `work_order` (CASCADE, `related_name="status_history"`), `from_status` (nullable : création), `to_status`, `changed_by` (SET_NULL), `changed_at`, `comment`.
  - `services.orders` : `create_work_order(*, site=None, user, title, wo_type, asset=None, location=None, priority=3, parent=None, **fields) -> WorkOrder` (statut initial ; une ligne d'historique sans `from_status` ; `parent` : même site, sans parent lui-même, ouvert ; `parent` « Un sous-OT ne peut pas avoir de sous-OT. ») ; `update_work_order(wo, *, expected_version, user, **changes)` (409 `stale_version` ; OT clôturé ou annulé → `BusinessRuleError(code="locked")` « Un OT clôturé ou annulé ne se modifie plus. » ; le site ne change pas ; `downtime_end` ≥ `downtime_start`, `planned_end` ≥ `planned_start`) ; `delete_work_order(wo, *, user)` (brouillon seulement, sinon `code="not_draft"` « Annulez l'OT plutôt que de le supprimer. »).
  - `services.workflow.apply_transition(wo, *, to_status, user, comment="")` : transition existante depuis le statut courant (sinon `BusinessRuleError(code="invalid_transition")`), type compatible, permission via `has_wo_perm` (sinon `PermissionDenied`), commentaire exigé (`comment` « Un commentaire est obligatoire pour ce changement. »), gardes de l'état d'arrivée (sinon `BusinessRuleError(code="conditions_missing", errors={"conditions": [...]})`) ; met à jour `status`, `base_state`, historise, puis lance les crochets. Crochets du lot : `IN_PROGRESS` remplit `actual_start` s'il est vide, et une reprise (depuis `COMPLETED`) efface `actual_end` ; `COMPLETED` remplit `actual_end` s'il est vide ; `WAITING_APPROVAL` notifie les détenteurs de `approve_workorder` sur le site (`APPROVAL_REQUIRED`) ; `CLOSED` passe la DI d'origine à `RESOLVED` et notifie le demandeur. Gardes du lot : `CLOSED` refusé tant qu'un sous-OT est ouvert (« Des sous-OT sont encore ouverts. ») ; `COMPLETED` refusé tant qu'un chronomètre tourne (tâche 5).
  - `services.requests.convert_request(wr, *, user, **overrides) -> WorkOrder` : OT correctif (type de catégorie `CORRECTIVE`), titre, description, cible, `production_stopped`, priorité `priority_for(...)`, puis `overrides` (`title`, `description`, `priority`, `wo_type`, `team`, `lead_employee`, `due_date`) ; statut « Approuvé » si l'utilisateur a `approve_workorder` sur le site, sinon « En attente d'approbation » (avec notification des approbateurs) ; DI `CONVERTED`, `work_order` rempli, demandeur notifié ; si `production_stopped`, `downtime_start` = `requested_at` de la DI.
  - API `/work-orders/` (`SiteScopedViewSet`, `work.<action>_workorder`) : filtres `site`, `base_state` (multiple), `status`, `wo_type`, `wo_type_category`, `priority`, `asset` (la machine et ses composants), `location` (et ses descendants), `team`, `lead_employee`, `employee` (responsable, intervenant prévu ou pointage), `mine` (bool : idem pour la fiche de l'utilisateur), `open` (bool), `parent`, `overdue` (bool : `due_date` passée et ouvert), `search` (code, titre) ; tri `-created_at` par défaut, `priority`, `due_date`. `WorkOrderSerializer = {id, site, site_code, code, title, description, wo_type, wo_type_label, wo_type_category, priority, asset, asset_code, asset_name, machine (ref), location, location_name, location_path, parent, parent_code, children_count, status: {id, code, label, base_state, color}, base_state, team, team_name, lead_employee, lead_employee_name, planned_start, planned_end, due_date, estimated_hours, actual_start, actual_end, production_stopped, downtime_start, downtime_end, downtime_hours, downtime_cost_per_hour, estimated_cost, labor_cost, parts_cost, service_cost, total_cost, production_loss, labor_cost_incomplete, work_request, work_request_code, can_change, can_execute, can_assign, version, created_at, updated_at}` (`status`, `base_state`, coûts en lecture seule ; `version` obligatoire en modification ; `employee_hours` ajouté quand le filtre `employee` est présent). `GET /{id}/transitions/` → `available_transitions` ; `POST /{id}/transition/ {to_status, comment}` ; `GET /{id}/status-history/` (`{from_status_label, to_status_label, to_base_state, changed_by_name, changed_at, comment}`) ; `/history/` ; `/export/` (Code, Titre, Type, Priorité, Statut, Site, Cible, Équipe, Responsable, Début prévu, Échéance, Début réel, Fin réelle, Arrêt (h), Coût total). `POST /work-requests/{id}/convert/` → 201 avec l'OT.
  - Recherche Ctrl+K : fournisseur `work_orders` (« Ordres de travail », code et titre, lien `/work-orders/<id>`, sous-libellé « <statut> · <cible> »). Cible de documents et commentaires `work.workorder` (lecture `view_workorder`, écriture : `can_change` ou `can_execute` via `access`). Audit : `WorkOrder`.
  - `people.register_history_check` : une personne responsable d'un OT, intervenant prévu ou ayant pointé a un historique (« Cette personne est liée à des OT. ») — les deux derniers cas sont branchés à la tâche 5.
  - `system_roles` : `WO_READ = (view_workorder,) + WORKFLOW_READ` ; `WO_EXECUTE_OWN = WO_READ + (execute_own_workorder,)` ; `WO_EXECUTE_TEAM = WO_READ + (execute_team_workorder, execute_own_workorder)` ; `WO_PLAN = WO_READ + (add_workorder, change_workorder, plan_workorder)` ; `WO_ALL = WO_PLAN + (delete_workorder, approve_workorder, execute_workorder, close_workorder, cancel_workorder)` ; Resp. maint. : `WO_ALL` ; Méthodes : `WO_PLAN` ; Chef d'équipe : `WO_EXECUTE_TEAM` ; Technicien : `WO_EXECUTE_OWN` ; Magasinier, Acheteur : `WO_READ` ; Direction : `VIEW_ALL`.

- [ ] **Step 1: Écrire les tests** — `test_orders.py` : création (code `OT-2026-00001`, statut Brouillon, une ligne d'historique) ; sans cible refusée ; cible et équipe d'un autre site refusées ; sous-OT d'un sous-OT refusé ; brouillon → Approuvé par le responsable (direct) ; brouillon → Approuvé par les Méthodes refusé (403), → En attente d'approbation accepté et notifie le responsable ; En attente → Brouillon sans commentaire refusé ; Approuvé → Clôturé refusé (`invalid_transition`) ; annulation avec commentaire ; un OT annulé ne se modifie plus (`locked`) ; un OT clôturé avec un sous-OT ouvert refusé (`conditions_missing`) ; la clôture passe la DI d'origine à `RESOLVED` ; `actual_start` rempli à « En cours » ; conversion d'une DI urgente avec arrêt par le responsable : OT Approuvé, priorité 1, `downtime_start` = date de la DI, DI `CONVERTED` ; par les Méthodes : En attente d'approbation ; version périmée → 409 ; un statut utilisé ne se supprime pas (`in_use`) ; tests `has_wo_perm` de la tâche 1. `test_orders_api.py` : le technicien liste les OT de son site, pas ceux de SOU (404) ; il ne crée pas (403) ; il démarre un OT où il est responsable, pas un autre (403) ; le chef d'équipe démarre un OT de son équipe ; le magasinier lit sans transitions disponibles ; `transitions` liste les conditions manquantes ; filtres `mine`, `open`, `asset` (composants compris), `overdue` ; `status-history` ; export (en-têtes) ; recherche Ctrl+K « OT-2026 » ; le RH reçoit 403 sur la liste.
- [ ] **Step 2: Les voir échouer** (`ImportError` sur `WorkOrder`).
- [ ] **Step 3: Écrire modèle, historique, services, transitions, conversion, vues, recherche, cible, vue enregistrée, rôles ; schéma.**
- [ ] **Step 4: Suite complète et contrôles.**

---

### Task 4: Checklist de tâches

**Files:**
- Create: `backend/apps/work/models/execution.py` (`WorkOrderTask`), `backend/apps/work/services/tasks.py`, `backend/apps/work/api/tasks.py`, `backend/apps/work/migrations/0004_tasks.py`, `backend/apps/work/tests/test_tasks.py`
- Modify: `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `TaskResultType` : `CHECK` « Contrôle (OK/NOK) », `MEASURE` « Mesure », `TEXT` « Observation ». `TaskResult` : `OK`, `NOK`, `NA` « Sans objet ».
  - `WorkOrderTask(BaseModel)` : `work_order` (CASCADE, `related_name="tasks"`), `sequence`, `description`, `result_type` (défaut `CHECK`), `unit` (FK `core.UnitOfMeasure`, nullable ; `MEASURE` seulement), `expected_min`, `expected_max` (`Decimal(14,4)`, nullables), `result` (vide = à faire), `measured_value`, `comment`, `done_by` (FK User, SET_NULL), `done_at`.
  - `services.tasks` : `add_task(wo, *, user, description, result_type="CHECK", unit=None, expected_min=None, expected_max=None) -> WorkOrderTask` (séquence suivante ; `expected_min` ≤ `expected_max`) ; `update_task(task, *, user, **changes)` ; `reorder_tasks(wo, ordered_ids, *, user)` ; `delete_task(task, *, user)` (refus si un résultat est saisi : `code="has_result"`) ; `record_result(task, *, user, result=None, measured_value=None, comment="")` (OT « En cours » seulement, sinon `code="not_in_progress"` « Démarrez l'OT pour saisir les résultats. » ; `MEASURE` : valeur obligatoire, `NOK` automatique hors de `[expected_min, expected_max]`, `OK` sinon, `NA` permis ; `CHECK` : `OK`, `NOK` ou `NA` ; `TEXT` : `comment` obligatoire, résultat `OK`) ; `clear_result(task, *, user)`.
  - API `/work-orders/{wo_pk}/tasks/` (non paginé, par séquence ; écriture de la checklist : `can_change` ou `can_execute` ; résultat : `can_execute`) ; `PATCH` avec `result`/`measured_value`/`comment` → `record_result` ; `POST /work-orders/{wo_pk}/tasks/reorder/ {ids}` ; `POST /{id}/clear/`. `WorkOrderTaskSerializer = {id, sequence, description, result_type, unit, unit_code, expected_min, expected_max, result, measured_value, comment, done_by_name, done_at, is_out_of_range}`. Le `WorkOrderSerializer` gagne `tasks_done`, `tasks_total`.

- [ ] **Step 1: Écrire les tests** — `test_tasks.py` : trois tâches numérotées 1, 2, 3 ; réordonner ; une mesure hors tolérance passe `NOK`, dans la tolérance `OK` ; mesure sans valeur refusée ; observation sans commentaire refusée ; saisie hors « En cours » refusée (`not_in_progress`) ; tâche avec résultat non supprimable ; un technicien non affecté ne saisit pas (403), l'affecté oui ; `tasks_done`/`tasks_total` sur l'OT ; OT clôturé : checklist en lecture seule (`locked`).
- [ ] **Step 2–4.**

---

### Task 5: Main d'œuvre prévue, pointages et chronomètre

**Files:**
- Create: `backend/apps/work/services/labor.py`, `backend/apps/work/api/labor.py`, `backend/apps/work/migrations/0005_labor.py`, `backend/apps/work/tests/test_labor.py`
- Modify: `backend/apps/work/models/execution.py` (`WorkOrderAssignment`, `TimeEntry`), `backend/apps/work/services/workflow.py` (garde `COMPLETED`), `backend/apps/work/apps.py` (contrôle d'historique du personnel), `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: `people.services.rates.standard_cost(employee, on) -> Decimal | None` ; `services.costs.refresh(wo)` (tâche 6 ; la tâche 5 l'appelle après chaque écriture, défini d'abord comme fonction vide puis complété).
- Produces:
  - `WorkOrderAssignment(BaseModel)` : `work_order` (CASCADE, `related_name="assignments"`), `trade` (FK `people.Trade`, PROTECT), `employee` (FK `people.Employee`, PROTECT, nullable : besoin non encore affecté), `planned_hours` (`Decimal(7,2)` > 0), `headcount` (≥ 1, défaut 1), `scheduled_start`, `scheduled_end`. L'intervenant est actif, du site de l'OT ; s'il a le métier, sinon avertissement seulement (`warnings: ["Ce métier n'est pas parmi ceux de la personne."]` dans la réponse).
  - `TimeOrigin` : `MANUAL` « Saisie », `TIMER` « Chronomètre ».
  - `TimeEntry(BaseModel)` : `work_order` (CASCADE, `related_name="time_entries"`), `employee` (PROTECT), `started_at`, `ended_at` (vide = chronomètre en cours), `hours` (`Decimal(7,2)`), `hourly_rate` (`Decimal(14,3)`, nullable : coût standard figé), `cost` (nullable), `origin`, `comment`. Contrainte : un seul `TimeEntry` sans `ended_at` par `employee`.
  - `services.labor` : `save_assignment(assignment, *, user) -> (assignment, warnings)` (notifie `WO_ASSIGNED` le compte lié de l'intervenant quand il est ajouté ou change) ; `delete_assignment(assignment, *, user)` ; `start_timer(wo, *, user, employee=None) -> TimeEntry` (personne par défaut : la fiche liée à l'utilisateur, sinon `employee` « Aucune fiche du personnel n'est liée à votre compte. » ; OT « En cours » seulement (`not_in_progress`) ; chronomètre déjà actif → `BusinessRuleError(code="timer_running")` « Un chronomètre est déjà en cours sur OT-… ») ; `stop_timer(wo, *, user, employee=None) -> TimeEntry` (heures = durée arrondie au centième, minimum 0,01 ; aucun chronomètre → `code="no_timer"`) ; `add_time_entry(wo, *, user, employee, started_at, hours=None, ended_at=None, comment="") -> TimeEntry` (manuel ; `hours` ou `ended_at` ; 0 < heures ≤ 24 ; pas dans le futur ; seulement sur un OT déjà démarré, c'est-à-dire avec `actual_start`, sinon `code="not_started"` « Les heures se saisissent une fois l'OT démarré. » ; jamais sur un OT clôturé ou annulé : `locked`) ; `update_time_entry`, `delete_time_entry` (chronomètre en cours non modifiable). À l'enregistrement : `hourly_rate = standard_cost(employee, started_at.date())`, `cost = hours × hourly_rate` (arrondi au millième) ou `None`.
  - Droits : intervenants prévus → `can_assign` ; pointages → `can_execute` ; avec `execute_own_workorder` seulement, uniquement pour sa propre fiche (`employee` « Vous ne pouvez pointer que vos propres heures. »).
  - Garde `COMPLETED` : « Un chronomètre est en cours : arrêtez-le avant de terminer. »
  - API : `/work-orders/{wo_pk}/assignments/` (CRUD ; `{id, trade, trade_name, employee, employee_name, planned_hours, headcount, scheduled_start, scheduled_end, planned_cost, warnings}`) ; `/work-orders/{wo_pk}/time-entries/` (CRUD ; `{id, employee, employee_name, started_at, ended_at, hours, hourly_rate, cost, origin, comment, is_running}`) ; `POST /work-orders/{id}/timer/start/ {employee?}` et `/timer/stop/ {employee?}` → l'entrée ; le `WorkOrderSerializer` gagne `actual_hours`, `planned_hours`, `running_timers` (noms des personnes au chronomètre).
  - `people.register_history_check` : intervenant prévu ou pointage → historique.

- [ ] **Step 1: Écrire les tests** — `test_labor.py` : un besoin « Mécanique, 4 h, 2 personnes » sans intervenant ; affecter un intervenant notifie son compte ; intervenant d'un autre site refusé ; métier absent de la fiche → avertissement, pas d'erreur ; démarrer puis arrêter le chronomètre (heures, `origin=TIMER`, coût = heures × 18,500 pour technicien@ en 2026) ; second chronomètre sur un autre OT refusé (`timer_running`, nomme l'OT) ; chronomètre sur un OT non démarré refusé ; « Terminé » refusé tant qu'un chronomètre tourne (`conditions_missing`) ; saisie manuelle de 2,5 h ; 25 h refusées ; date future refusée ; un pointage de juin 2025 garde le taux 2025 (17,205) même après l'ajout d'un taux 2027 ; une personne sans métier pointe (coût `None`) ; un technicien ne pointe pas pour un collègue (`employee`), le chef d'équipe oui ; une personne qui a pointé ne se supprime pas (`has_history`).
- [ ] **Step 2–4.**

---

### Task 6: Pièces, outillage, sous-traitance et coûts

**Files:**
- Create: `backend/apps/work/services/{resources,costs}.py`, `backend/apps/work/api/resources.py`, `backend/apps/work/migrations/0006_resources.py`, `backend/apps/work/tests/test_resources_costs.py`
- Modify: `backend/apps/work/models/execution.py` (`WorkOrderPart`, `WorkOrderTool`, `WorkOrderService`), `backend/apps/work/services/{orders,labor}.py` (appels à `costs.refresh`), `backend/apps/work/apps.py` (audit), `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: `Item.reference_cost` ; `standard_cost` ; `people.services.rates.rate_on(trade, category, on)` ; `selectors.machine_of(asset).downtime_cost_per_hour`.
- Produces:
  - `WorkOrderPart(BaseModel)` : `work_order` (CASCADE, `related_name="parts"`), `item` (FK `inventory.Item`, PROTECT, nullable : pièce hors catalogue), `description` (obligatoire sans article), `quantity_planned`, `quantity_used` (`Decimal(12,3)` ≥ 0, défaut 0), `unit_cost` (`Decimal(14,3)`, nullable), `cost` (nullable). Avec un article : `unit_cost` = `item.reference_cost` figé à la première saisie d'une quantité utilisée (modifiable ensuite seulement par `can_change`) ; sans article : `unit_cost` saisi. `cost = quantity_used × unit_cost`.
  - `WorkOrderTool(BaseModel)` : `work_order` (CASCADE, `related_name="tools"`), `tool` (FK `LookupValue` domaine `tool`, PROTECT), `quantity` (≥ 1).
  - `WorkOrderService(BaseModel)` : `work_order` (CASCADE, `related_name="services"`), `company` (FK `core.Company`, PROTECT ; refus d'un tiers bloqué `company` « Ce tiers est bloqué. »), `description`, `estimated_cost`, `actual_cost` (nullables).
  - `services.resources` : `save_part`, `delete_part`, `save_tool`, `delete_tool`, `save_service`, `delete_service` (chacun `(…, *, user)` ; OT clôturé ou annulé : `locked` ; droits : `can_change` ou `can_execute`).
  - `services.costs.refresh(wo) -> WorkOrder` (appelé après chaque pointage, pièce, sous-traitance, changement de cible ou d'arrêt) : `labor_cost` = Σ `TimeEntry.cost` connus, `labor_cost_incomplete` = un pointage sans coût ; `parts_cost` = Σ `WorkOrderPart.cost` ; `service_cost` = Σ `actual_cost` ; `total_cost` = somme des trois ; `production_loss` = heures d'arrêt × `machine_of(asset).downtime_cost_per_hour` (`None` sans machine, sans coût d'arrêt ou sans arrêt complet) ; `estimated_cost` = Σ heures prévues × effectif × (`standard_cost(employee, date de début prévue ou du jour)` si un intervenant est affecté, sinon `rate_on(trade, TECHNICIAN, …)`) + Σ `quantity_planned × (unit_cost ou reference_cost)` + Σ `estimated_cost` des sous-traitances. `costs.summary(wo) -> dict` : `{planned: {labor, parts, services, total}, actual: {labor, parts, services, total}, production_loss, downtime_hours, downtime_cost_per_hour, incomplete: [« labor » | « parts »]}`.
  - API : `/work-orders/{wo_pk}/parts/` (`{id, item, item_code, item_name, description, quantity_planned, quantity_used, unit_cost, cost, unit_code}`), `/tools/` (`{id, tool, tool_label, quantity}`), `/services/` (`{id, company, company_name, description, estimated_cost, actual_cost}`) ; `GET /work-orders/{id}/costs/` → `costs.summary`.
  - Audit : `WorkOrderPart`, `WorkOrderService`.

- [ ] **Step 1: Écrire les tests** — `test_resources_costs.py` : une pièce du catalogue (coût de référence 12,400) : 2 utilisées → 24,800, coût unitaire figé si le coût de référence change ensuite ; pièce hors catalogue sans description refusée, avec coût saisi acceptée ; tiers bloqué refusé ; coût réel = pointages + pièces + sous-traitance réelle après chaque écriture ; `labor_cost_incomplete` avec un pointage sans coût ; perte de production d'un OT sur un composant = 3 h × coût d'arrêt de sa machine (850,000 → 2 550,000) ; sans arrêt complet → `None` ; coût prévu avec un besoin non affecté (taux du métier en catégorie Technicien) et un intervenant affecté (son coût standard) ; `GET /costs/` (structure) ; le magasinier lit les coûts, ne modifie pas une pièce (403) ; OT clôturé : ressources en lecture seule.
- [ ] **Step 2–4.**

---

### Task 7: Frontend : sélecteur de machine et demandes d'intervention

**Files:**
- Create: `frontend/src/features/assets/AssetPicker.tsx`, `frontend/src/features/work-requests/{api.ts,labels.tsx,NewRequestDialog.tsx,MyRequestsPage.tsx,TriagePage.tsx,TriagePanel.tsx,work-requests.test.tsx,fixtures.ts}`
- Modify: `frontend/src/router.tsx` (`/requests`, `/requests/triage`), `frontend/src/components/layout/Sidebar.tsx` (« Demandes » : `work.add_workrequest` ; « Tri des demandes » : `work.triage_workrequest`, avec le nombre de DI à trier), `frontend/src/features/assets/AssetPage.tsx` (« Signaler un problème »), locales, `frontend/src/test/fixtures.ts`

**Interfaces:**
- Produces:
  - `AssetPicker({ value, onChange, siteId?, nodeTypes? })` : recherche `/assets/?search=` (code, désignation, n° de série ; 10 résultats ; « Machine · emplacement »), valeur `{id, code, name}` ; libellé accessible « Machine ».
  - **Nouvelle demande** (dialogue ; plein écran sur mobile) : machine (`AssetPicker`, préremplie et `source=QR` depuis la fiche machine), ou emplacement, titre, description, urgence (Basse, Normale, Urgente), « Arrêt de production », photo (téléversée après la création, cible `work.workrequest:<id>`) ; si une DI est déjà ouverte sur la machine, bandeau « Une demande est déjà ouverte sur cette machine : DI-… » (lien) ; après création : toast « Demande DI-… envoyée ».
  - **Mes demandes** (`/requests`) : cartes (code, titre, machine, date, urgence) avec une frise Soumise → Prise en charge → En cours → Résolue (état de l'OT), ou Rejetée (motif) / Fusionnée (lien) / Annulée ; « Annuler » tant qu'elle est soumise ; « Nouvelle demande ».
  - **Tri des demandes** (`/requests/triage`) : liste des DI soumises (urgence puis ancienneté, filtre par site) ; panneau de droite : la DI, ses photos, les DI similaires, les 5 derniers OT de la machine ; actions « Rejeter » (motif), « Fusionner » (choix parmi les similaires ou recherche par code), « Convertir en OT » (titre, priorité proposée, type, équipe, responsable, échéance ; renvoie vers l'OT créé).

- [ ] **Step 1: Écrire les tests** — `work-requests.test.tsx` : création (POST `asset`, `title`, `urgency`, `production_stopped`, puis la photo) ; bandeau de DI déjà ouverte ; depuis la fiche machine, la machine est préremplie et `source=QR` ; « Mes demandes » montre la frise et le motif d'une DI rejetée ; « Annuler » d'une DI soumise ; la boîte de tri classe l'urgente en premier ; rejet sans motif bloqué par le formulaire ; conversion (POST `convert` avec la priorité proposée 1 pour une urgente avec arrêt) puis navigation vers l'OT ; un technicien n'a pas « Tri des demandes ».
- [ ] **Step 2–4** — `npm run test`, `lint`, `typecheck`, `prettier --check`.

---

### Task 8: Frontend : liste des OT, création et administration du workflow

**Files:**
- Create: `frontend/src/features/work-orders/{api.ts,labels.tsx,WorkOrdersPage.tsx,WorkOrderCreateDialog.tsx,work-orders-list.test.tsx,fixtures.ts}`, `frontend/src/features/workflow/{api.ts,WorkflowPage.tsx,workflow.test.tsx}`
- Modify: router (`/work-orders`, `/administration/workflow`), Sidebar (« Ordres de travail » : `work.view_workorder` ; Administration « Workflow des OT » : `work.view_workorderstatus`), locales, `test/fixtures.ts`

**Interfaces:**
- Produces:
  - **Ordres de travail** : liste (code, titre, type, priorité en pastille colorée, statut à sa couleur, cible, équipe, responsable, échéance en rouge si dépassée, coût total) ; filtres (statut ou état système, type, priorité, équipe, « Mes OT », « Ouverts », « En retard », site) ; vues enregistrées (`work_orders`), export ; « Nouvel OT » (`work.add_workorder`) : cible (machine ou emplacement), titre, type, priorité, description, équipe, responsable, échéance, OT parent.
  - **Workflow des OT** : statuts (libellé FR/EN, couleur, ordre, actif ; état système en lecture) ; transitions (de, vers, permission parmi approuver / planifier / exécuter / clôturer / annuler / modifier, commentaire obligatoire, types concernés) ; lecture seule sans `work.change_workorderstatus`.

- [ ] **Step 1: Écrire les tests** — `work-orders-list.test.tsx` : la liste affiche statut, priorité et échéance dépassée ; filtre « Mes OT » (`mine=true`) ; création (POST `asset`, `title`, `wo_type`, `priority`) ; un technicien n'a pas « Nouvel OT ». `workflow.test.tsx` : renommer un statut (PATCH) ; rendre un commentaire obligatoire sur une transition ; la Direction voit la page sans boutons.
- [ ] **Step 2–4.**

---

### Task 9: Frontend : fiche de l'OT (en-tête, statuts, Général, Tâches, pièces jointes, historique)

**Files:**
- Create: `frontend/src/features/work-orders/{WorkOrderPage.tsx,WorkOrderHeader.tsx,TransitionDialog.tsx,GeneralTab.tsx,TasksTab.tsx,work-order-sheet.test.tsx}`
- Modify: router (`/work-orders/$workOrderId`), locales

**Interfaces:**
- Produces:
  - **En-tête** : code, titre, type, priorité ; cible (machine › composant, chemin de l'emplacement), « Arrêt de production » et coût d'arrêt horaire de la machine ; DI d'origine (lien) ; frise des états système (états franchis, état courant) ; un bouton par transition disponible (`/transitions/`) ; transition bloquée : bouton désactivé et liste « Conditions manquantes » ; commentaire demandé dans un dialogue quand la transition l'exige ; erreur `conditions_missing` affichée en liste.
  - **Général** (formulaire avec `version` ; lecture seule sans `can_change` ou OT clôturé) : cible, type, priorité, description, équipe, responsable, dates prévues, échéance, heures estimées, OT parent, sous-OT (liste et « Créer un sous-OT »).
  - **Tâches** « Tâches 3/5 » : checklist ordonnée ; ajout, modification, suppression, réordonnancement ; saisie du résultat en « En cours » (OK / NOK / Sans objet ; valeur mesurée avec l'intervalle attendu et passage NOK signalé ; observation) ; qui et quand.
  - **Pièces jointes** (Documents et Commentaires de la cible `work.workorder`), **Historique** (frise des statuts avec qui, quand, commentaire, puis journal d'audit).

- [ ] **Step 1: Écrire les tests** — `work-order-sheet.test.tsx` : l'en-tête montre la frise et les boutons de transition ; « Annuler » ouvre le dialogue de commentaire puis POST `transition` ; une transition bloquée affiche ses conditions manquantes ; Général envoie `version` et affiche le message 409 ; saisie d'une mesure hors tolérance → « NOK » affiché ; un technicien non affecté voit la checklist sans saisie ; l'historique liste les changements de statut avec leur commentaire.
- [ ] **Step 2–4.**

---

### Task 10: Frontend : Ressources, Temps et arrêt, Coûts ; activité d'une personne

**Files:**
- Create: `frontend/src/features/work-orders/{ResourcesTab.tsx,TimeTab.tsx,CostsTab.tsx,resources.test.tsx}`, `frontend/src/features/employees/ActivityTab.tsx`
- Modify: `frontend/src/features/work-orders/WorkOrderPage.tsx`, `frontend/src/features/employees/EmployeePage.tsx` (onglet « Activité »), locales

**Interfaces:**
- Produces:
  - **Ressources** : main d'œuvre prévue (métier, intervenant via `EmployeePicker` limité au site, heures, effectif, créneau ; avertissement de métier), pièces (`ItemPicker` ou pièce hors catalogue ; quantités prévue et utilisée, coût unitaire, coût), outillage (liste `tool`), sous-traitance (tiers, description, coût estimé et réel).
  - **Temps & arrêt** : chronomètre de l'utilisateur (« Démarrer », « Pause », « Reprendre », « Arrêter » ; durée qui défile ; erreur `timer_running` avec lien vers l'OT en cours) ; pointages (personne, début, heures, origine, coût ou « coût non défini ») et saisie manuelle ; arrêt de production (oui/non, début, fin, durée) ; coût d'arrêt « 3 h × 850,000 TND/h = 2 550,000 TND » affiché à part.
  - **Coûts** : tableau prévu / réel (main d'œuvre, pièces, sous-traitance, total) ; « Perte de production » à part ; mention « Coût non défini pour certains pointages » le cas échéant.
  - Fiche du personnel, onglet **Activité** (avec `work.view_workorder`) : OT de la personne (`employee=<id>`) avec ses heures pointées.

- [ ] **Step 1: Écrire les tests** — `resources.test.tsx` : ajouter un besoin de main d'œuvre (POST `assignments`) ; ajouter une pièce du catalogue et saisir la quantité utilisée ; démarrer le chronomètre (POST `timer/start`) puis « Pause » (POST `timer/stop`) ; erreur `timer_running` affichée avec le lien ; saisie manuelle de 2,5 h ; l'onglet Coûts affiche prévu, réel et la perte de production à part ; l'onglet Activité d'une fiche liste ses OT.
- [ ] **Step 2–4.**

---

### Task 11: Jeu de démonstration, documentation et vérification de bout en bout

**Files:**
- Create: `backend/apps/work/tests/test_seed.py`
- Modify: `backend/apps/work/seed.py` (`seed_work`, enregistré après `seed_rates`), `backend/apps/work/apps.py`, `docs/conception/00-synthese.md` (E32), `docs/conception/02-modele-de-donnees.md` § 8, `docs/conception/03-api.md` § 10 et 11, `docs/conception/01-architecture.md` § 3.1 (droits d'objet des OT), `README.md`, `CLAUDE.md`

**Interfaces:**
- Produces: `seed_work(org) -> str` (« 10 demandes, 8 ordres de travail en cours »), idempotent (ne fait rien si l'organisation a déjà des DI ou des OT) ; dates relatives au jour du seed ; contenu pinné : DI — 4 soumises à trier (dont 1 urgente sans arrêt sur un compresseur de Sfax, 1 déposée par `demandeur@demo.gmao`), 1 rejetée (motif « Doublon de la demande précédente »), 1 fusionnée, 4 converties ; OT — 1 Brouillon, 1 En attente d'approbation, 2 Approuvés, 1 Planifié, 1 En attente de pièces (commentaire « Joint de vérin commandé »), 2 En cours (dont un de l'équipe mécanique de Sfax avec `technicien@demo.gmao` intervenant, 3 tâches dont 1 faite, 1 pointage de 1,5 h, 1 pièce utilisée), toutes avec type correctif, priorité, besoin de main d'œuvre ; aucun chronomètre en cours ; les transitions passent par `apply_transition` (historique cohérent).
- [ ] **Step 1: Test** — nombres attendus ; second passage identique ; l'OT en cours de technicien@ figure dans `mine` pour lui ; les DI soumises apparaissent dans la boîte de tri du responsable ; chaque OT a une ligne d'historique par changement de statut.
- [ ] **Step 2–4** ; `seed_demo` sur la pile (deux fois) ; `docker compose restart worker beat`.
- [ ] **Step 5:** consigner E32 (les 7 points de la section « Écarts ») et mettre la conception à jour (02 § 8 : champs réellement livrés ; 03 § 10–11 ; 01 § 3.1 : droits d'objet des OT et des DI).
- [ ] **Step 6:** vérification complète (backend et frontend, build compris).
- [ ] **Step 7:** pile : script par le proxy Vite — le demandeur crée une DI et ne voit pas celle d'un autre ; le responsable la convertit (OT Approuvé, priorité) ; les Méthodes convertissent une autre (En attente d'approbation, notification) ; le technicien démarre son OT, coche une tâche, chronomètre, ne démarre pas celui d'un autre ; « Terminé » refusé chronomètre en cours ; pièces, sous-traitance, coûts et perte de production ; clôture puis DI « Résolue » ; objets d'essai supprimés ensuite (OT de brouillon supprimés, autres annulés et listés dans le registre).

## Contrôles manuels (navigateur)

1. `demandeur@demo.gmao` : fiche d'une machine (ou son QR code) › « Signaler un problème » avec une photo ; « Mes demandes » montre la frise.
2. `responsable@demo.gmao` : « Tri des demandes » › convertir la DI urgente ; l'OT s'ouvre « Approuvé », priorité 2.
3. `technicien@demo.gmao` : « Ordres de travail » › « Mes OT » › son OT en cours : cocher une tâche, chronomètre, pièce utilisée ; « Terminé ».
4. `responsable@demo.gmao` : clôturer cet OT ; la DI d'origine passe « Résolue » chez le demandeur.
5. `admin@demo.gmao` : Administration › Workflow des OT : renommer « Planifié » en « Programmé » ; la fiche d'OT suit.
