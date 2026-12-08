# Phase 1 — Lot 6.2 : Sécurité, clôture et historique des interventions — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Ce plan suit le lot 6.1 « Demandes d'intervention et ordres de travail » (`2026-11-09-phase1-lot6-1-di-ot.md`), dont il consomme l'app `work`, le workflow et son registre de gardes, les droits d'exécution, les pointages et les coûts. Choix du 2026-11-09 : **signature dessinée** (enregistrée comme document de l'OT, reprise dans le PDF) ; jeu de démo d'environ **60 DI et 50 OT** au total (ce lot ajoute l'historique sur 18 mois).

**Goal:** Fermer la boucle de l'OT correctif : sécurité de l'intervention (EPI requis, permis de travail, consignation et déconsignation LOTO bloquantes), codes de défaillance Classe → Problème → Cause → Remède, rapport et signature, règle 1 (pas de clôture d'un correctif incomplet), règle 2 (une DI urgente avec arrêt met la machine « En panne », la clôture la remet « En service »), bon de travail en PDF, et 18 mois d'historique d'interventions pour la démonstration et les indicateurs du lot 7.

**Architecture:** Dans l'app `work`. Les règles s'accrochent au registre de gardes et de crochets du workflow (6.1) : LOTO et permis sur `IN_PROGRESS` et `COMPLETED`, règle 1 sur `CLOSED` pour les types de catégorie `CORRECTIVE`, règle 2 dans `services.requests` et sur `CLOSED`/`CANCELLED`. La machine change de statut par le service existant `assets.services.status.change_status` (historisé). Le PDF réutilise WeasyPrint (étiquettes du lot 3.1).

**Tech Stack:** existant ; Pillow (déjà installé avec WeasyPrint) déclaré dans `pyproject.toml` pour l'image de signature du jeu de démo.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 6 (sécurité, clôture, PDF), règles 1 et 2, § 9.7 (EPI), seed (« ~300 OT sur 18 mois », complété par le préventif en 2B) ; conception : [00-synthese](../../conception/00-synthese.md) D4 ; [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 8 et § 19 (règles 1 et 2) ; [03-api](../../conception/03-api.md) § 11 ; [04-ecrans](../../conception/04-ecrans.md) § 3.5.

## Global Constraints

- SPEC 6 : « Sécurité : permis de travail et checklist de consignation/déconsignation (LOTO). Si l'OT l'exige, cette checklist est obligatoire avant le passage « En cours ». Indiquer les EPI requis. » ; « Clôture d'un correctif : codes de défaillance obligatoires selon la hiérarchie Classe → Problème → Cause → Remède (inspirée de l'ISO 14224) ; rapport d'intervention et signature. » ; « Export PDF du bon de travail. »
- Règle 1 : « Un OT correctif ne peut être clôturé que si les codes de défaillance, les heures réelles et le temps d'arrêt sont renseignés. » (conception § 19 : plus le rapport et la signature, exigés par SPEC 6 ; erreur 400 qui liste ce qui manque).
- Règle 2 : « Une DI urgente avec arrêt de production passe la machine au statut « En panne ». La clôture de l'OT la remet « En service » et alimente les calculs MTBF, MTTR et disponibilité. »
- Matrice des rôles : OT — Resp. maint. : approuver, clôturer ; Chef d'équipe et Technicien : exécuter (LOTO, résultats, rapport, signature) ; codes de défaillance comme le workflow (Admin Tout ; Resp. maint., Méthodes : M ; autres lecteurs des OT : L).
- Conventions des lots précédents et du lot 6.1.

## Review Focus

- **Contourner la consignation** : un OT qui exige le LOTO n'entre « En cours » par aucune transition (Approuvé, Planifié, En attente de pièces, reprise depuis Terminé) tant que les étapes de consignation ne sont pas faites ; une reprise après déconsignation exige de consigner à nouveau → tests tâche 2.
- **Clôture d'un correctif incomplet** : chaque élément manquant de la règle 1 (codes, heures, arrêt si la production était arrêtée, rapport, signature) est listé, tous ensemble ; un OT non correctif se clôture sans codes → tests tâche 3 (`test_rule_01_…`).
- **Codes incohérents** : un problème qui n'est pas enfant de la classe, une cause d'un autre problème, une classe qui ne s'applique pas à la famille de la machine sont refusés champ par champ ; un code désactivé n'est plus proposé mais reste lisible sur les OT anciens → tests tâches 1 et 3.
- **Signature périmée** : modifier le rapport ou les codes après la signature efface la signature (elle porte sur ce qui a été signé) → test tâche 3.
- **Machine remise en service à tort** : la clôture ne remet pas la machine « En service » si une autre DI urgente avec arrêt ou un autre OT avec arrêt est encore ouvert sur elle, ni si quelqu'un a changé son statut à la main entre-temps ; une machine réformée n'est jamais touchée ; une fausse alerte (DI rejetée ou annulée) libère la machine → tests tâche 4 (`test_rule_02_…`).

## Hors périmètre de ce lot

- **Phase 2A** : sortie des pièces du magasin, « Remplacer un composant » (règle 5).
- **Phase 2B** : points de consignation montrés sur le plan d'usine (`safety_point`), habilitations requises, consignes de sécurité venant des gammes, astreinte (règle 16).
- **Phase 3** : incidents et presque-accidents déclarés à la clôture, dotation en EPI par personne, rotables.
- **Lot 7** : MTBF, MTTR et disponibilité calculés à partir des arrêts des OT clôturés ; remontée des coûts (règle 3).

## Écarts à la conception (consignés à la tâche 8, écart E33)

1. Bibliothèque de codes de défaillance par défaut, créée pour chaque organisation : 5 classes, 3 problèmes par classe, 2 causes par problème, 2 remèdes par cause ; une classe peut être limitée à des familles de machines (vide = toutes).
2. Règle 1 complète : codes (4 niveaux cohérents), au moins un pointage, début et fin d'arrêt si la production était arrêtée, rapport et signature ; seulement pour les types de catégorie `CORRECTIVE`.
3. Signature dessinée, enregistrée comme document « Signature » de l'OT avec le nom du signataire et la date ; possible à l'état « Terminé » ; modifier ensuite le rapport ou les codes l'efface.
4. LOTO : étapes de consignation faites avant « En cours », de déconsignation avant « Terminé » (après toutes les consignations) ; une reprise (Terminé → En cours) efface les étapes faites et exige de consigner à nouveau ; un permis exigé doit être délivré et valide pour démarrer, et fermé pour terminer ; la vérification par une seconde personne est facultative et tracée.
5. Règle 2 : la machine (racine de l'arbre de la cible) passe « En panne » à la création d'une DI urgente avec arrêt, sauf si elle est réformée ; elle repasse « En service » à la clôture ou à l'annulation de l'OT, au rejet ou à l'annulation de la DI, seulement si elle est toujours « En panne » et qu'aucune autre DI urgente avec arrêt ni aucun OT ouvert avec arrêt n'existe sur elle.
6. Le jeu de démonstration n'envoie aucune notification (historique) : `core.services.notifications.suppressed()`.

## Structure des fichiers

```text
backend/apps/work/
├── failure_library.py                       # bibliothèque par défaut
├── models/{failures,safety}.py               # FailureCode ; WorkPermit, LotoStep
├── services/{failures,safety,closure,breakdowns,pdf}.py
├── api/{failures,safety,closure}.py
├── templates/work/work_order.html
└── tests/{test_failures,test_safety,test_closure,test_breakdowns,test_pdf,test_seed_history}.py
frontend/src/features/
├── work-orders/{SafetyTab,ClosureTab,SignaturePad}.tsx
└── failure-codes/                            # Administration › Codes de défaillance
```

---

### Task 1: Codes de défaillance

**Files:**
- Create: `backend/apps/work/failure_library.py`, `backend/apps/work/models/failures.py`, `backend/apps/work/services/failures.py`, `backend/apps/work/api/failures.py`, `backend/apps/work/migrations/0007_failure_codes.py`, `backend/apps/work/tests/test_failures.py`
- Modify: `backend/apps/work/apps.py` (création de la bibliothèque à `post_migrate` et à la création d'une organisation, audit), `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `FailureLevel(TextChoices)` : `CLASS` « Classe », `PROBLEM` « Problème », `CAUSE` « Cause », `REMEDY` « Remède » (dans cet ordre).
  - `FailureCode(BaseModel, SoftDeleteModel)` : `organisation`, `parent` (FK self, PROTECT, nullable), `level`, `code` (`CharField(30)`, unique vivant dans l'organisation, sans casse), `label_fr`, `label_en`, `asset_classes` (M2M `assets.AssetClass`, niveau `CLASS` seulement ; vide = toutes les familles), `is_active`.
  - `services.failures` : `save_failure_code(code, *, user, asset_classes=None)` (niveau = celui qui suit le parent ; `CLASS` sans parent ; pas d'enfant sous un `REMEDY` : `parent` « Un remède n'a pas de sous-code. » ; code en double « Ce code existe déjà. ») ; `delete_failure_code(code, *, user)` (refus `in_use` « Ce code figure sur des OT : désactivez-le. », `has_children`) ; `ensure_failure_codes(organisation)` (idempotent, par code) ; `tree_for(organisation, asset=None) -> list[dict]` (classes actives qui s'appliquent à la famille de `machine_of(asset)`, avec leurs descendants actifs : `{id, code, label, level, children}`) ; `check_chain(cls, problem, cause, remedy, asset) -> dict[str, list[str]]` (erreurs par champ : `failure_problem` « Ce problème n'appartient pas à la classe choisie. », `failure_cause` « Cette cause n'appartient pas au problème choisi. », `failure_remedy` « Ce remède n'appartient pas à la cause choisie. », `failure_class` « Cette classe ne s'applique pas à cette machine. » ; niveau attendu pour chaque champ).
  - `failure_library.LIBRARY` : classes `MEC` « Mécanique », `ELE` « Électrique », `HYD` « Hydraulique et pneumatique », `AUT` « Automatisme et instrumentation », `UTI` « Utilités et fluides » ; problèmes `MEC-VIB` « Vibrations anormales », `MEC-FUI` « Fuite (graisse, huile) », `MEC-BLQ` « Blocage ou grippage » ; `ELE-DIS` « Disjonction », `ELE-MOT` « Moteur en défaut », `ELE-ALI` « Défaut d'alimentation » ; `HYD-FUI` « Fuite hydraulique ou pneumatique », `HYD-PRE` « Perte de pression », `HYD-VER` « Vérin lent ou bloqué » ; `AUT-CAP` « Capteur défaillant », `AUT-API` « Défaut d'automate ou de programme », `AUT-COM` « Perte de communication » ; `UTI-AIR` « Air comprimé insuffisant », `UTI-REF` « Refroidissement insuffisant », `UTI-EAU` « Fuite d'eau » ; pour chaque problème deux causes (`<problème>-C1`, `-C2`) et pour chaque cause deux remèdes (`<cause>-R1`, `-R2`), libellés métier (ex. `MEC-VIB-C1` « Roulement usé » → `MEC-VIB-C1-R1` « Remplacement du roulement », `MEC-VIB-C1-R2` « Lubrification et resserrage ») ; libellés anglais fournis ; 110 codes.
  - API `/failure-codes/` (`OrganisationScopedViewSet`, `work.<action>_failurecode` ; filtres `level`, `parent`, `active`, `search` ; `{id, parent, level, code, label_fr, label_en, label, asset_classes, is_active, children_count}`) ; `GET /failure-codes/tree/?asset=` ; `/history/`.
  - `system_roles` : `FAILURE_READ = (view_failurecode,)` ajouté à `WO_READ` ; Resp. maint., Méthodes : + `add/change_failurecode` ; Direction : `VIEW_ALL`.
- [ ] **Step 1: Écrire les tests** — `test_failures.py` : une organisation a 110 codes (second appel sans doublon) ; un problème sous une classe prend le niveau `PROBLEM` ; un enfant sous un remède refusé ; code en double refusé (sans casse) ; un code utilisé sur un OT ne se supprime pas (`in_use`, testé à la tâche 3) ; `tree_for` d'une presse ne propose pas une classe limitée aux compresseurs ; un code désactivé disparaît de l'arbre ; `check_chain` : quatre refus nommés ; le technicien lit l'arbre, ne crée pas de code (403) ; les Méthodes créent un problème (201).
- [ ] **Step 2: Les voir échouer** (`ImportError` sur `FailureCode`).
- [ ] **Step 3: Écrire modèle, bibliothèque, services, vues, rôles ; migration ; schéma.**
- [ ] **Step 4: Suite complète, `ruff check`, `ruff format --check`, `makemigrations --check`, `spectacular --fail-on-warn`.**

---

### Task 2: Sécurité de l'intervention : EPI, permis, LOTO

**Files:**
- Create: `backend/apps/work/models/safety.py`, `backend/apps/work/services/safety.py`, `backend/apps/work/api/safety.py`, `backend/apps/work/migrations/0008_safety.py`, `backend/apps/work/tests/test_safety.py`
- Modify: `backend/apps/work/models/orders.py` (`requires_loto`, `requires_permit`, `ppe`), `backend/apps/work/api/orders.py` (`ppe_ids`, champs de sécurité), `backend/apps/work/apps.py` (gardes, crochet de reprise, audit), `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: `register_guard`, `register_hook`, `has_wo_perm`, `can_execute`, `can_change` (6.1).
- Produces:
  - `WorkOrder` : `requires_loto`, `requires_permit` (bool, défaut faux), `ppe` (M2M `LookupValue` du domaine `ppe`) ; en écriture `ppe_ids`.
  - `PermitType` : `HOT_WORK` « Permis de feu », `CONFINED_SPACE` « Espace confiné », `ELECTRICAL` « Travaux électriques », `HEIGHT` « Travail en hauteur », `OTHER` « Autre ». `PermitStatus` : `DRAFT` « Brouillon », `ISSUED` « Délivré », `CLOSED` « Fermé ».
  - `WorkPermit(BaseModel)` : `work_order` (CASCADE, `related_name="permits"`), `permit_type`, `number` (`CharField(50)`), `issued_by` (FK User, SET_NULL), `issued_at`, `valid_from`, `valid_to` (fin ≥ début), `status`, `conditions` (texte). Méta : permission `issue_workpermit` « Délivrer un permis de travail ».
  - `LotoPhase` : `LOCK` « Consignation », `UNLOCK` « Déconsignation ». `LotoStep(BaseModel)` : `work_order` (CASCADE, `related_name="loto_steps"`), `phase`, `sequence`, `isolation_point` (`CharField(200)`), `energy_type` (`CharField(30)` : électrique, pneumatique, hydraulique, mécanique, thermique, autre — choix `EnergyType`), `instruction`, `done_by` (FK User, SET_NULL), `done_at`, `verified_by` (FK User, SET_NULL), `verified_at`.
  - `services.safety` : `save_permit`, `issue_permit(permit, *, user)` (`work.issue_workpermit` sur le site ; brouillon seulement ; dates obligatoires), `close_permit(permit, *, user)` (émetteur ou `can_execute`) ; `save_loto_step`, `delete_loto_step` (refus si faite) ; `complete_loto_step(step, *, user)` (`can_execute` ; `LOCK` : OT pas encore « En cours » ; `UNLOCK` : OT « En cours » et toutes les consignations faites, sinon `code="lock_first"` « Faites d'abord toutes les étapes de consignation. ») ; `verify_loto_step(step, *, user)` (étape faite, par une autre personne que celle qui l'a faite : `code="same_person"`) ; `missing_for_start(wo) -> list[str]` et `missing_for_completion(wo) -> list[str]`.
  - Gardes : `IN_PROGRESS` — si `requires_loto` : au moins une étape `LOCK` (« Ajoutez les étapes de consignation. ») et toutes faites (« Consignation à faire : <points> ») ; si `requires_permit` : un permis délivré, valide maintenant (« Un permis de travail délivré et valide est exigé. »). `COMPLETED` — si `requires_loto` : toutes les étapes `UNLOCK` faites (et au moins une) ; permis délivrés fermés (« Fermez les permis de travail. »). Reprise (Terminé → En cours) : la garde `IN_PROGRESS` exige en plus que chaque étape `LOCK` ait été refaite après le dernier passage à « Terminé » (historique des statuts ; « Consignez à nouveau avant de reprendre. ») ; refaire une étape remplace `done_by` et `done_at` et efface la vérification ; à l'entrée en « En cours » depuis « Terminé », un crochet efface les étapes `UNLOCK` faites (à refaire avant de terminer à nouveau).
  - API : `/work-orders/{wo_pk}/permits/` (CRUD ; `{id, permit_type, number, status, issued_by_name, issued_at, valid_from, valid_to, conditions, is_valid_now}`), `POST /{id}/issue/`, `/{id}/close/` ; `/work-orders/{wo_pk}/loto-steps/` (CRUD ; `{id, phase, sequence, isolation_point, energy_type, instruction, done_by_name, done_at, verified_by_name, verified_at}`), `POST /{id}/complete/`, `/{id}/verify/` ; le `WorkOrderSerializer` gagne `requires_loto`, `requires_permit`, `ppe` (`[{id, label}]`), `loto_done` (`{lock: "2/3", unlock: "0/3"}`).
  - `system_roles` : Resp. maint. : `issue_workpermit` + CRUD des permis et étapes (par `can_change`/`can_execute`, pas de permission de modèle supplémentaire).
- [ ] **Step 1: Écrire les tests** — `test_safety.py` : OT avec LOTO sans étape : « En cours » refusé (message « Ajoutez les étapes… ») ; avec deux étapes dont une faite : refusé (le point restant est nommé) ; toutes faites : accepté, depuis « Approuvé » comme depuis « En attente de pièces » ; une déconsignation avant la fin des consignations refusée (`lock_first`) ; « Terminé » refusé tant que la déconsignation n'est pas faite ; reprise Terminé → En cours refusée tant que la consignation n'est pas refaite après la fin ; permis exigé non délivré ou expiré : démarrage refusé ; délivré par le technicien refusé (403), par le responsable accepté ; « Terminé » refusé avec un permis encore délivré ; vérification par la même personne refusée (`same_person`) ; EPI requis enregistrés (`ppe_ids`) ; un OT sans LOTO ni permis démarre sans condition.
- [ ] **Step 2–4.**

---

### Task 3: Clôture : codes, rapport, signature, règle 1

**Files:**
- Create: `backend/apps/work/services/closure.py`, `backend/apps/work/api/closure.py`, `backend/apps/work/migrations/0009_closure.py`, `backend/apps/work/tests/test_closure.py`
- Modify: `backend/apps/work/models/orders.py`, `backend/apps/work/api/orders.py`, `backend/apps/work/apps.py` (garde `CLOSED`), `backend/pyproject.toml` (`pillow`), `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: `check_chain`, `tree_for` (tâche 1) ; `core` documents (`DocumentKind.SIGNATURE`, rattachement à la cible `work.workorder`).
- Produces:
  - `WorkOrder` : `failure_class`, `failure_problem`, `failure_cause`, `failure_remedy` (FK `FailureCode`, PROTECT, nullables), `failed_component` (FK `assets.Asset`, PROTECT, nullable : dans l'arbre de la machine de l'OT, sinon `failed_component` « Ce composant n'appartient pas à la machine de l'OT. »), `completion_report`, `signed_by_name` (`CharField(150)`), `signed_at`, `signature_document` (FK `core.Document`, SET_NULL, nullable).
  - `services.closure` : `save_closure(wo, *, user, expected_version, **fields)` (codes, composant défaillant, rapport ; `check_chain` ; droits `can_execute` ou `can_change` ; OT clôturé ou annulé : `locked` ; si l'OT est signé et que le rapport ou un code change, la signature est effacée et la réponse porte `signature_cleared: true`) ; `sign(wo, *, user, name, image: bytes)` (OT « Terminé » seulement : `code="not_completed"` « Terminez l'OT avant de signer. » ; PNG vérifié par sa signature de fichier, ≤ 200 Ko ; nom obligatoire ; enregistre un document `SIGNATURE` sur la cible, remplit `signed_by_name`, `signed_at`, `signature_document` ; une nouvelle signature remplace l'ancienne) ; `closure_check(wo) -> list[dict]` (`[{key, label, ok}]` pour `codes`, `hours`, `downtime` (si `production_stopped`), `report`, `signature` ; vide si le type n'est pas correctif).
  - Garde `CLOSED` (**règle 1**), types de catégorie `CORRECTIVE` : tous les éléments non remplis de `closure_check`, ensemble, en clair (« Codes de défaillance (classe, problème, cause, remède) », « Heures réelles (au moins un pointage terminé) », « Temps d'arrêt (début et fin) », « Rapport d'intervention », « Signature »).
  - API : le `WorkOrderSerializer` gagne `failure_class` … `failure_remedy` (+ libellés), `failed_component` (+ code), `completion_report`, `signed_by_name`, `signed_at`, `signature_url` ; `PATCH /work-orders/{id}/closure/ {version, failure_class, failure_problem, failure_cause, failure_remedy, failed_component, completion_report}` ; `POST /work-orders/{id}/sign/ {name, image}` (`image` : PNG en data URL) ; `GET /work-orders/{id}/closure-check/` (lisible par tout lecteur de l'OT, même sans droit de clôture).
- [ ] **Step 1: Écrire les tests** — `test_closure.py` : `test_rule_01_lists_everything_missing` (correctif terminé sans rien : 5 éléments listés, `conditions_missing`) ; `test_rule_01_downtime_only_if_production_stopped` ; `test_rule_01_needs_a_finished_time_entry` (un chronomètre en cours ne compte pas) ; `test_rule_01_closes_a_complete_corrective` ; `test_rule_01_does_not_apply_to_an_improvement` ; chaîne incohérente refusée champ par champ ; composant d'une autre machine refusé ; signature avant « Terminé » refusée ; image non PNG refusée ; signature enregistrée (document `SIGNATURE`, nom, date) ; modifier le rapport après la signature l'efface (`signature_cleared`) ; un code utilisé ne se supprime pas (`in_use`) ; `closure-check` lisible par le magasinier.
- [ ] **Step 2–4.**

---

### Task 4: Règle 2 : machine en panne, puis remise en service

**Files:**
- Create: `backend/apps/work/services/breakdowns.py`, `backend/apps/work/tests/test_breakdowns.py`
- Modify: `backend/apps/work/services/requests.py` (création, rejet, annulation), `backend/apps/work/apps.py` (crochets `CLOSED`, `CANCELLED`)

**Interfaces:**
- Consumes: `assets.services.status.change_status(asset, status, reason="", *, user=None)` ; `selectors.machine_of`.
- Produces:
  - `services.breakdowns` : `declare_breakdown(wr, *, user)` (DI `URGENT` avec `production_stopped` et une machine : la machine passe `BROKEN_DOWN`, motif « DI-… : <titre> », sauf si elle est réformée ou déjà en panne) ; `release_machine(machine, *, user, reason)` (repasse `IN_SERVICE` si elle est `BROKEN_DOWN` et qu'il n'existe ni DI `SUBMITTED` urgente avec arrêt, ni OT ouvert avec `production_stopped`, sur elle ou ses composants ; motif « Clôture de OT-… » / « DI-… rejetée » / « DI-… annulée » / « OT-… annulé ») ; `stopped_machines(organisation) -> QuerySet` (pour le lot 7).
  - Branchements : `create_request` appelle `declare_breakdown` ; `reject_request`, `cancel_request` appellent `release_machine` ; crochets `CLOSED` et `CANCELLED` de l'OT appellent `release_machine` si l'OT a une machine.
- [ ] **Step 1: Écrire les tests** — `test_breakdowns.py` : `test_rule_02_urgent_stop_breaks_the_machine` (DI sur un composant : sa machine passe « En panne », historique du statut avec le motif) ; `test_rule_02_normal_or_running_does_not` (urgente sans arrêt, normale avec arrêt : inchangée) ; `test_rule_02_closing_puts_it_back_in_service` ; `test_rule_02_waits_for_the_other_open_stop` (deux DI urgentes avec arrêt converties : la première clôture laisse la machine en panne, la seconde la remet en service) ; `test_rule_02_rejected_false_alarm_releases` ; `test_rule_02_manual_status_is_kept` (statut changé à la main en « En maintenance » : la clôture ne le touche pas) ; `test_rule_02_decommissioned_untouched`.
- [ ] **Step 2–4.**

---

### Task 5: Bon de travail en PDF

**Files:**
- Create: `backend/apps/work/services/pdf.py`, `backend/apps/work/templates/work/work_order.html`, `backend/apps/work/tests/test_pdf.py`
- Modify: `backend/apps/work/api/orders.py` (`pdf`), `backend/schema.yml`

**Interfaces:**
- Produces: `services.pdf.work_order_html(wo, *, language="fr") -> str` et `work_order_pdf(wo, *, language="fr") -> bytes` (WeasyPrint, A4) : en-tête (organisation, site, code, titre, type, priorité, statut, dates prévues et réelles, DI d'origine), cible (machine › composant, chemin de l'emplacement), description, tâches (cases à cocher et résultats saisis, intervalles attendus), sécurité (EPI, permis, étapes LOTO avec cases « fait » et « vérifié »), ressources (main d'œuvre prévue et pointée, pièces, outillage, sous-traitance), arrêt, clôture (codes, composant défaillant, rapport), signature (image et nom, sinon deux zones vides « Intervenant » et « Responsable »). `GET /work-orders/{id}/pdf/` (lecture de l'OT ; `Content-Disposition: inline; filename="OT-2026-00001.pdf"`).
- [ ] **Step 1: Écrire les tests** — `test_pdf.py` : le HTML contient le code, le titre, chaque tâche, les points de consignation, les EPI ; avec signature, l'image ; sans, les deux zones vides ; texte accentué et long rapport rendus (pas d'exception) ; l'API renvoie un fichier qui commence par `%PDF` ; un OT d'un autre site → 404.
- [ ] **Step 2–4.**

---

### Task 6: Frontend : onglet Sécurité

**Files:**
- Create: `frontend/src/features/work-orders/{SafetyTab.tsx,safety-api.ts,safety.test.tsx}`
- Modify: `frontend/src/features/work-orders/WorkOrderPage.tsx` (onglet « Sécurité ✓ » quand tout est fait), `frontend/src/features/work-orders/GeneralTab.tsx` (« Consignation exigée », « Permis exigé »), locales

**Interfaces:**
- Produces: onglet **Sécurité** : EPI requis (cases du domaine `ppe`) ; permis (type, numéro, validité, conditions ; « Délivrer » avec `work.issue_workpermit`, « Fermer ») ; checklist LOTO en deux listes (Consignation, Déconsignation) : point d'isolement, énergie, consigne, « Fait » (qui, quand), « Vérifier » (autre personne) ; ajout, réordonnancement, suppression d'une étape non faite ; bandeau « Démarrage bloqué : consignation à faire » tant que la garde manque.
- [ ] **Step 1: Écrire les tests** — `safety.test.tsx` : cocher un EPI (PATCH `ppe_ids`) ; ajouter une étape de consignation ; « Fait » (POST `complete`) ; la déconsignation est désactivée tant que la consignation n'est pas finie ; « Délivrer » absent pour le technicien ; le bouton « Démarrer » de l'en-tête affiche la condition manquante.
- [ ] **Step 2–4** — `npm run test`, `lint`, `typecheck`, `prettier --check`.

---

### Task 7: Frontend : onglet Clôture, signature, PDF et administration des codes

**Files:**
- Create: `frontend/src/features/work-orders/{ClosureTab.tsx,SignaturePad.tsx,closure.test.tsx}`, `frontend/src/features/failure-codes/{api.ts,FailureCodesPage.tsx,failure-codes.test.tsx}`
- Modify: `frontend/src/features/work-orders/{WorkOrderPage,WorkOrderHeader}.tsx` (onglet « Clôture » ; « Bon de travail (PDF) »), router (`/administration/failure-codes`), Sidebar (Administration « Codes de défaillance » : `work.view_failurecode`), locales

**Interfaces:**
- Produces:
  - Onglet **Clôture** : « Conditions de clôture » (`closure-check` : coche verte ou croix pour chaque élément) ; codes en cascade (classe → problème → cause → remède, listes filtrées par `tree?asset=`) ; composant défaillant (arbre de la machine) ; rapport d'intervention ; signature : nom (prérempli avec l'utilisateur), `SignaturePad` (canvas, souris et tactile via les événements « pointer », « Effacer », export PNG en data URL), « Signer » (POST `sign`) ; signature affichée (image, nom, date) ; avertissement quand une modification efface la signature.
  - **Bon de travail (PDF)** dans l'en-tête : ouvre `/work-orders/{id}/pdf/` (téléchargement authentifié puis ouverture du blob).
  - **Codes de défaillance** : arbre (classe › problème › cause › remède), ajout d'un enfant, modification, désactivation, familles de machines d'une classe ; lecture seule sans `work.change_failurecode`.
- [ ] **Step 1: Écrire les tests** — `closure.test.tsx` : les conditions manquantes s'affichent ; choisir une classe filtre les problèmes ; enregistrer la clôture (PATCH `closure` avec les quatre codes et `version`) ; signer (POST `sign` avec `name` et une image `data:image/png`) — le canvas est simulé dans jsdom ; le message « signature effacée » après une modification ; le bouton PDF appelle l'API. `failure-codes.test.tsx` : ajouter un problème sous une classe ; désactiver un code ; un technicien n'a pas l'entrée.
- [ ] **Step 2–4.**

---

### Task 8: Historique de démonstration sur 18 mois, documentation et vérification de bout en bout

**Files:**
- Create: `backend/apps/work/tests/test_seed_history.py`
- Modify: `backend/apps/work/seed.py` (`seed_work_history`, enregistré après `seed_work`), `backend/apps/core/services/notifications.py` (`suppressed()`), `docs/conception/00-synthese.md` (E33), `docs/conception/02-modele-de-donnees.md` § 8 et § 19, `docs/conception/03-api.md` § 11, `README.md`, `CLAUDE.md`

**Interfaces:**
- Produces:
  - `core.services.notifications.suppressed()` (gestionnaire de contexte : aucune notification créée ni envoyée à l'intérieur).
  - `seed_work_history(org) -> str` (« 50 DI et 42 OT d'historique sur 18 mois ; 60 DI et 50 OT au total »), idempotent (ne fait rien si l'organisation a déjà un OT clôturé dont la fin réelle date de plus de 30 jours : les essais du jour ne comptent pas), déterministe (`random.Random(2026)`), dans `suppressed()`, horodatages réécrits après coup (`QuerySet.update`) pour s'étaler sur les 18 mois précédant le jour du seed ; contenu pinné : 49 DI triées — 40 converties, 5 rejetées, 4 fusionnées — plus 1 DI urgente avec arrêt soumise le jour même sur la presse PR-400 (la machine passe « En panne », règle 2) ; 42 OT : 38 clôturés (dont 2 amélioratifs, sans codes) et 4 annulés ; pannes plus fréquentes sur 3 machines (une presse, un compresseur, un robot de soudure : au moins 6 OT chacune) ; chaque correctif clôturé a ses quatre codes cohérents avec la famille de la machine, 1 à 3 pointages de techniciens du site (coût standard de la date, donc 2025 ou 2026), 0 à 3 pièces de la nomenclature de la machine, un rapport, une signature (PNG dessiné avec Pillow) ; 60 % avec arrêt de production (début et fin ; durée de 0,5 à 12 h) ; aucune machine ne reste « En panne » à cause de l'historique.
- [ ] **Step 1: Test** — `test_seed_history.py` : nombres attendus ; second passage identique ; chaque correctif clôturé satisfait `closure_check` ; aucun pointage dans le futur ; les dates couvrent au moins 17 mois ; trois machines ont au moins 6 OT ; PR-400 est « En panne » et seulement elle (à cause de la DI du jour) ; aucune notification créée par le jeu ; coût total des OT clôturés > 0 et `labor_cost` cohérent avec les taux 2025 et 2026.
- [ ] **Step 2–4** ; `seed_demo` sur la pile (deux fois) ; `docker compose restart worker beat`.
- [ ] **Step 5:** consigner E33 (les 6 points de la section « Écarts ») ; conception 02 § 8 (champs livrés) et § 19 (règles 1 et 2 telles que livrées), 03 § 11 ; README (sécurité, clôture, PDF, codes, historique de démo) ; CLAUDE.md.
- [ ] **Step 6:** vérification complète (backend et frontend, build compris).
- [ ] **Step 7:** pile : script par le proxy Vite — DI urgente avec arrêt (machine en panne) ; conversion ; LOTO bloquant puis fait ; permis ; « Terminé » refusé sans déconsignation ; clôture refusée (règle 1, liste) puis complétée (codes, pointage, arrêt, rapport, signature) ; machine « En service » ; PDF (`%PDF`) ; objets d'essai annulés ou supprimés ensuite et listés dans le registre.

## Contrôles manuels (navigateur)

1. `responsable@demo.gmao` : la presse PR-400 est « En panne » ; convertir la DI urgente du jour ; Sécurité : « Consignation exigée », deux points de consignation.
2. `technicien@demo.gmao` (affecté) : « Démarrer » bloqué ; faire la consignation ; démarrer ; chronomètre ; déconsigner ; « Terminé » ; Clôture : codes en cascade, rapport, signature au doigt ou à la souris.
3. `responsable@demo.gmao` : « Clôturer » ; PR-400 repasse « En service » ; « Bon de travail (PDF) » montre la signature.
4. Liste des OT : filtre « Clôturés » sur 18 mois ; fiche de PR-400 › onglet des OT (lot 7 pour les indicateurs).
5. `admin@demo.gmao` : Administration › Codes de défaillance : ajouter un remède.
