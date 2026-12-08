# Phase 2A — Lot 9 : Conditions d'achat, demandes d'achat et bons de commande — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Lot 8 validé le 2026-11-10 (« Lancer la prochaine partie »). Choix de la phase 2A (00-synthese § 5.3) : BC envoyés **en PDF par e-mail**. Choix du 2026-11-10 pour ce lot : prix fournisseurs et BC **en TND ou en devise**, avec un **taux de change saisi sur le BC** (pas de table de taux) ; approbation des DA par **niveaux successifs** (responsable maintenance, puis administrateur au-delà du seuil).

**Goal:** Acheter les pièces : conditions d'achat par article et par fournisseur (prix, devise, délai, conditionnement, rang de préférence) et historique des prix ; contrats de maintenance, de sous-traitance et garanties avec alerte d'échéance ; demandes d'achat (manuelles ou depuis un OT) approuvées par niveaux selon le montant ; bons de commande créés à partir des DA approuvées, envoyés au fournisseur en PDF par e-mail ; quantités en commande visibles dans le stock.

**Architecture:** Nouvelle app `purchasing` (conception 01 § 2), qui dépend de `core` (tiers, rôles, numérotation, notifications), `inventory` (articles, magasins, lignes de stock) et `work` (pièces d'OT). Les services écrivent ; les règles d'approbation sont des données de l'organisation (créées par défaut) ; l'envoi du BC est une tâche Celery lancée après validation de la transaction (PDF WeasyPrint en pièce jointe). La quantité en commande d'une ligne de stock est recalculée par un service à chaque changement de DA ou de BC.

**Tech Stack:** existant.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 11.2 (conditions d'achat, historique des prix), § 11.3 (contrats et garanties, échéances, alertes), § 11.4 (DA manuelle, depuis un OT, approbation par seuils), § 11.6 (BC) ; conception : [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 14.1 et § 14.2 ; [03-api](../../conception/03-api.md) § 14 ; [04-ecrans](../../conception/04-ecrans.md) § 3.10 ; [01-architecture](../../conception/01-architecture.md) § 3 (matrice : « Fournisseurs, conditions d'achat », « DA », « BC, réceptions ») ; [00-synthese](../../conception/00-synthese.md) Q6, § 5.3.

## Global Constraints

- SPEC 11.2 : « Un article peut avoir plusieurs fournisseurs. Pour chacun : référence fournisseur, prix, devise, conditionnement, quantité minimale ; délai et date de validité du prix ; rang de préférence (fournisseur principal, secondaire). Historique des prix, avec un graphique de leur évolution. »
- SPEC 11.3 : « Contrats de maintenance, de sous-traitance et garanties, avec dates d'échéance et alertes. »
- SPEC 11.4 : « Une DA peut être créée manuellement ; automatiquement quand le stock passe sous le point de commande (lot 11) ; depuis un OT, pour une pièce non stockée. Workflow d'approbation selon des seuils de montant. » ; Q6 : « Responsable maintenance jusqu'à 5 000 TND, Administrateur au-delà (paramétrable). »
- Conception § 14 : « Fournisseur bloqué : impossible de lui envoyer […] un BC. » ; « Fournisseur principal = `SupplierItem` de rang 1. » ; « Historique des prix : une ligne à chaque changement de prix (saisie, offre retenue, BC envoyé). »
- Matrice : Fournisseurs et conditions d'achat — Acheteur Tout, Resp. maint., Méthodes, Magasinier, Direction L ; DA — Acheteur Tout, Resp. maint. C + approuver, Méthodes, Chef d'équipe, Magasinier C, Direction L ; BC — Acheteur Tout, Resp. maint., Méthodes, Magasinier (réceptions au lot 10), Direction L.
- Montants en TND à 3 décimales ; prix en devise à 4 décimales ; taux de change à 6 décimales ; TVA tunisienne 19 % par défaut ; dates à l'heure du site.
- Conventions des lots précédents (services seuls à écrire, droits par site, ruff + format, schéma, types, i18n FR/EN, jeu idempotent, `docker compose exec frontend npm install` si une dépendance change, essai par une vraie page servie par Vite).

## Review Focus

- **Approbation détournée** : le demandeur n'approuve pas sa propre DA ; un approbateur d'un autre site ou d'un autre rôle ne valide pas le niveau ; les niveaux se suivent (le niveau 2 n'approuve pas avant le niveau 1) ; une DA rejetée ou annulée ne s'approuve plus ; une DA soumise ne se modifie plus (il faut la renvoyer en brouillon) → tests tâche 3.
- **Montant au bord du seuil** : 5 000,000 TND exactement ne demande que le niveau 1 ; 5 000,001 demande les deux ; une DA sans prix estimé ne se soumet pas → tests tâche 3.
- **Fournisseur bloqué ou devise sans taux** : un BC vers un fournisseur bloqué ne s'envoie pas ; un BC en devise sans taux de change ne s'envoie pas ; un seul fournisseur principal par article → tests tâches 1 et 4.
- **Commande en double** : une ligne de DA déjà commandée ne va pas dans un second BC ; annuler un BC rend ses lignes de DA à nouveau commandables ; la quantité en commande revient en arrière → tests tâches 4 et 5.
- **E-mail perdu ou envoyé deux fois** : l'envoi part après validation de la transaction, une seule fois (renvoyer un BC déjà envoyé est refusé) ; sans adresse du fournisseur, l'envoi est refusé avant tout changement d'état → tests tâche 4.

## Hors périmètre de ce lot

- **Lot 10 (élargi, choix du 2026-11-10)** : accusés de réception et dates promises, reports, relances automatiques, expéditions, réceptions (entrée en stock au CUMP converti en TND), non-conformités et retours, retards visibles sur les OT ; **indicateurs de qualité par commande et par fournisseur** (quantités commandée, reçue, conforme, non conforme, livrée à temps, taux) ; **classement multicritère des fournisseurs de chaque article** (AHP pour les poids, puis somme pondérée ; critères prix, délai, ponctualité, conformité ; poids par organisation).
- **Lot 11** : DA automatiques (règles 9 et 10), propositions de réapprovisionnement, sources uniques (règle 11).
- **Lot 12** : widgets « DA à traiter », « commandes en retard ».
- **Phase 3** : demandes de prix et comparaison des offres, évaluation des fournisseurs, réparations externes de rotables.

## Écarts à la conception (consignés à la tâche 8, écart E37)

1. Devises : prix fournisseur et BC dans la devise du fournisseur ; taux de change saisi sur le BC (obligatoire hors TND pour l'envoyer) ; DA et seuils en TND (prix estimé repris de la condition d'achat si elle est en TND, sinon du coût de référence de l'article).
2. Approbation : règles par organisation (niveau, montant à partir duquel il s'applique, rôle approbateur), créées par défaut (niveau 1 Responsable maintenance dès 0 ; niveau 2 Administrateur au-delà de 5 000 TND) ; une DA passe par tous les niveaux dont le seuil est dépassé, dans l'ordre ; approuver le niveau = avoir son rôle sur le site de la DA (ou sur tous les sites) ; pas d'auto-approbation.
3. Contrat : code saisi (référence du contrat), machines couvertes, alerte `notice_days` avant l'échéance (notification aux acheteurs et aux responsables du site, une fois), pas de renouvellement automatique.
4. Quantité en commande d'une ligne de stock = lignes de DA approuvées pas encore commandées + reste à recevoir des BC envoyés, pour le magasin de destination.
5. BC : statuts livrés au lot 9 : brouillon, envoyé, annulé, clôturé (confirmé et reçu au lot 10) ; un BC regroupe des lignes de DA approuvées d'un même site pour un fournisseur ; TVA par ligne ; envoi au contact principal du fournisseur (sinon à l'adresse du tiers), copie à l'acheteur ; l'historique des prix s'alimente à l'envoi.
6. DA depuis un OT : pour une pièce non stockée, ou stockée dont le disponible ne couvre pas le besoin ; la ligne est liée à la pièce ; destination : le magasin de la pièce (stockée) ou l'OT (non stockée).

## Structure des fichiers

```text
backend/apps/purchasing/
├── apps.py · models/{conditions,contracts,requests,orders}.py
├── services/{conditions,contracts,approvals,requests,orders,on_order,pdf}.py
├── tasks.py                                  # envoi du BC, alertes de contrats
├── api/{conditions,contracts,requests,orders}.py
├── templates/purchasing/purchase_order.html
├── seed.py
└── tests/{conftest,test_conditions,test_contracts,test_requests,test_orders,test_on_order,test_seed}.py
frontend/src/features/purchasing/
├── api.ts · SupplierItemsTab.tsx · ContractsPage.tsx
├── PurchaseRequestsPage.tsx · PurchaseRequestPage.tsx
└── PurchaseOrdersPage.tsx · PurchaseOrderPage.tsx
```

---

### Task 1: App `purchasing` et conditions d'achat

**Files:**
- Create: `backend/apps/purchasing/{__init__,apps}.py`, `models/__init__.py`, `models/conditions.py`, `services/conditions.py`, `api/conditions.py`, `tests/{__init__,conftest,test_conditions}.py`, migration
- Modify: `backend/config/settings/base.py` (`INSTALLED_APPS` après `apps.work`), `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `SupplierItem(BaseModel)` : `item`, `supplier` (FK `core.Company`), `supplier_reference`, `unit_price` (4 décimales), `currency` (3 lettres, par défaut celle du tiers), `purchase_unit` (FK unité, par défaut celle de l'article), `pack_quantity`, `min_order_qty`, `lead_time_days` (par défaut le délai total du tiers), `price_valid_until`, `preference_rank` (1 = principal), `is_active` ; unique (article, fournisseur).
  - `PriceHistory(BaseModel)` : `supplier_item`, `unit_price`, `currency`, `effective_on`, `source` (`MANUAL`, `PURCHASE_ORDER` ; `QUOTE` en phase 3), `source_object_id`.
  - `services.conditions` : `save_supplier_item(row, *, user)` (un seul rang 1 actif par article : passer un autre au rang 1 décale l'ancien au rang 2 ; prix ≥ 0 ; une ligne d'historique si le prix change) ; `main_supplier(item) -> SupplierItem | None` ; `record_price(row, price, currency, *, source, source_id, on)`.
  - API `/supplier-items/` (filtres `item`, `supplier`, `active` ; `{…, supplier_name, supplier_status, item_code, item_name, is_main}`) ; `GET /supplier-items/{id}/price-history/`.
  - `system_roles` : `PURCHASING_READ` (conditions, contrats, DA, BC en lecture) pour Resp. maint., Méthodes, Magasinier ; Acheteur : tout ; Chef d'équipe : DA en lecture et création (tâche 3).
- [ ] **Step 1: Écrire les tests** — `test_conditions.py` : rang 1 unique (le second rang 1 décale le premier) ; devise et délai par défaut repris du tiers ; changer le prix écrit une ligne d'historique, pas une modification de libellé ; prix négatif refusé ; l'acheteur crée (201), le magasinier lit et ne crée pas (403) ; `price-history` dans l'ordre des dates.
- [ ] **Step 2: Les voir échouer** (`ModuleNotFoundError: apps.purchasing`).
- [ ] **Step 3: Écrire app, modèles, migration, services, vues, rôles ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `makemigrations --check` ; spectacular.**

---

### Task 2: Contrats et garanties

**Files:**
- Create: `backend/apps/purchasing/models/contracts.py`, `services/contracts.py`, `api/contracts.py`, `tasks.py` (alerte), `tests/test_contracts.py`, migration
- Modify: `backend/apps/core/models/notifications.py` (`EventType.CONTRACT_EXPIRING` « Contrat à échéance » ; migration `core`), `backend/config/celery.py` ou réglages beat (tâche quotidienne), `backend/config/api_v1.py`

**Interfaces:**
- Produces:
  - `ContractType` : `MAINTENANCE` « Maintenance », `SUBCONTRACTING` « Sous-traitance », `SERVICE` « Prestation », `WARRANTY` « Garantie ».
  - `Contract(BaseModel, SoftDeleteModel)` : `site`, `company`, `code` (référence saisie, unique dans l'organisation), `contract_type`, `title`, `starts_on`, `ends_on`, `amount` (TND, facultatif), `notice_days` (30 par défaut), `assets` (M2M machines du site), `alerted_on` (date de la dernière alerte).
  - `services.contracts` : `save_contract(contract, *, user, assets=None)` (fin ≥ début ; machines du site) ; `expiring(organisation, within_days) -> QuerySet` ; `alert_expiring(today=None) -> int` (une notification `CONTRACT_EXPIRING` par contrat entré dans sa période de préavis, aux acheteurs et aux responsables maintenance du site ; une seule fois par échéance).
  - Tâche Celery `purchasing.alert_expiring_contracts` (chaque jour à 07:00).
  - API `/contracts/` (filtres `company`, `asset`, `contract_type`, `expiring_within`, `active`) ; documents par la cible commune `purchasing.contract:<id>` (lot 2.2).
- [ ] **Step 1: Écrire les tests** — `test_contracts.py` : fin avant début refusée ; machine d'un autre site refusée ; `expiring_within=30` ; l'alerte part une fois quand l'échéance entre dans le préavis, pas avant, pas deux fois ; destinataires : acheteur et responsable du site ; filtre `asset`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire modèle, migrations, services, tâche, vues ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; spectacular.**

---

### Task 3: Demandes d'achat et approbation par niveaux

**Files:**
- Create: `backend/apps/purchasing/models/requests.py`, `services/approvals.py`, `services/requests.py`, `api/requests.py`, `tests/test_requests.py`, migration
- Modify: `backend/apps/purchasing/apps.py` (règles par défaut à la création d'une organisation et à `post_migrate`), `backend/config/api_v1.py`, `backend/config/settings/base.py` (énumérations), `backend/schema.yml`

**Interfaces:**
- Consumes: `core.services.numbering.next_code(…, ObjectType.PR)` (« DA-2026-00001 ») ; `core.services.notifications.notify(…, "APPROVAL_REQUIRED")` ; `core.rbac` ; `SiteMembership.role`.
- Produces:
  - `PurchaseRequest(BaseModel, SoftDeleteModel)` : `site`, `code`, `origin` (`MANUAL`, `WORK_ORDER` ; `REORDER` et `SAFETY_STOCK` au lot 11), `priority` (`NORMAL`, `URGENT`), `status` (`DRAFT`, `SUBMITTED`, `APPROVED`, `REJECTED`, `ORDERED`, `CANCELLED`), `requested_by`, `work_order`, `preferred_supplier`, `needed_by`, `estimated_total` (TND), `current_level`, `justification` ; permission `approve_purchaserequest` (voir les approbations à faire).
  - `PurchaseRequestLine(BaseModel)` : `purchase_request`, `item` (vide = hors catalogue), `description`, `quantity`, `unit`, `estimated_unit_price` (TND), `warehouse` (destination), `work_order_part`, `purchase_order_line` (tâche 4).
  - `ApprovalRule(BaseModel)` : `organisation`, `level`, `min_amount` (le niveau s'applique quand le total dépasse ce montant ; 0 = toujours), `role` (FK `core.Role`) ; `PurchaseApproval(BaseModel)` : `purchase_request`, `level`, `rule`, `approver`, `decision` (`APPROVED`, `REJECTED`), `decided_at`, `comment`.
  - `services.approvals` : `ensure_default_rules(organisation)` (niveau 1 : `maintenance_manager` dès 0 ; niveau 2 : `admin` au-delà de 5 000) ; `required_levels(request) -> list[ApprovalRule]` (niveaux dont `min_amount` est dépassé — niveau 1 toujours) ; `can_approve(user, request) -> bool` (rôle du niveau courant sur le site de la DA ou sur tous les sites ; jamais le demandeur).
  - `services.requests` : `create_request(*, user, site, lines, **fields)` ; `update_request` (brouillon seulement) ; `submit(request, *, user)` (au moins une ligne, prix estimés renseignés, total recalculé ; niveau 1 ; notifie les approbateurs) ; `approve(request, *, user, comment="")` (niveau suivant, ou `APPROVED` au dernier) ; `reject(request, *, user, comment)` (commentaire obligatoire) ; `back_to_draft` (soumise, par le demandeur ou l'acheteur) ; `cancel(request, *, user)` (pas une DA commandée).
  - API `/purchase-requests/` (CRUD, lignes imbriquées dans le corps ; filtres `status`, `site`, `origin`, `to_approve=true` = celles que je peux approuver ; `{…, lines, approvals, required_levels, can_approve}`) ; `POST /purchase-requests/{id}/submit/` · `approve/` · `reject/` · `back-to-draft/` · `cancel/` ; `/approval-rules/` (lecture ; écriture par l'administrateur).
- [ ] **Step 1: Écrire les tests** — `test_requests.py` : une DA de 3 000 TND : niveau 1 seul, le responsable l'approuve → `APPROVED` ; 8 000 TND : responsable puis administrateur ; l'administrateur ne saute pas le niveau 1 ; 5 000,000 exactement : niveau 1 seul ; 5 000,001 : deux niveaux ; le demandeur (responsable) n'approuve pas sa propre DA ; un responsable d'un autre site ne l'approuve pas ; rejet sans commentaire refusé ; DA rejetée non approuvable ; DA soumise non modifiable ; soumission sans prix estimé refusée ; les approbateurs du niveau reçoivent une notification ; `to_approve=true` ne liste que les miennes ; le technicien ne crée pas de DA (403), le chef d'équipe oui.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire modèles, migration, services, vues ; schéma ; types.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; spectacular.**

---

### Task 4: Bons de commande : création, PDF, envoi par e-mail

**Files:**
- Create: `backend/apps/purchasing/models/orders.py`, `services/orders.py`, `services/pdf.py`, `templates/purchasing/purchase_order.html`, `api/orders.py`, `tests/test_orders.py`, migration
- Modify: `backend/apps/purchasing/tasks.py` (`send_purchase_order`), `backend/config/api_v1.py`, `backend/config/settings/base.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: Task 1 (`SupplierItem`, `record_price`), Task 3 (lignes de DA approuvées) ; `next_code(…, ObjectType.PO)` (« BC-2026-00001 »).
- Produces:
  - `PurchaseOrder(BaseModel, SoftDeleteModel)` : `site`, `code`, `supplier`, `buyer`, `supplier_contact`, `status` (`DRAFT`, `SENT`, `CANCELLED`, `CLOSED` ; `CONFIRMED`, `PARTIALLY_RECEIVED`, `RECEIVED` au lot 10), `ordered_on`, `sent_at`, `requested_delivery_on`, `currency`, `exchange_rate` (6 décimales, 1 en TND), `incoterm`, `shipping_fee`, `payment_terms`, `total_excl_tax`, `total_tax`, `notes`.
  - `PurchaseOrderLine(BaseModel)` : `purchase_order`, `item`, `supplier_item`, `description`, `quantity_ordered`, `quantity_received` (0 jusqu'au lot 10), `unit_price` (devise du BC), `vat_rate` (19 par défaut), `warehouse`, `work_order`, `requested_on`.
  - `services.orders` : `from_request_lines(lines, *, supplier, user) -> PurchaseOrder` (lignes de DA `APPROVED`, même site, pas déjà commandées ; prix de la condition d'achat du fournisseur sinon coût de référence ; devise et conditions du tiers ; lie chaque ligne de DA ; DA `ORDERED` quand toutes ses lignes le sont) ; `update_order` et lignes (brouillon) ; `totals(order)` ; `send(order, *, user)` (brouillon ; fournisseur non bloqué ; taux de change hors TND ; une adresse e-mail ; `SENT`, `ordered_on`, `sent_at` ; historique des prix ; tâche d'envoi après validation) ; `cancel(order, *, user, reason)` (pas reçu ; lignes de DA de nouveau commandables, DA revenue `APPROVED`) ; `close(order, *, user)`.
  - `services.pdf.purchase_order_pdf(order) -> bytes` (en-tête de l'organisation et du site, fournisseur, lignes, totaux HT, TVA, TTC dans la devise du BC, conditions) ; tâche `send_purchase_order(order_id)` : e-mail au contact principal (sinon au tiers), copie à l'acheteur, PDF joint.
  - API `/purchase-orders/` (CRUD brouillon, lignes imbriquées ; filtres `status`, `supplier`, `site`) ; `POST /purchase-orders/from-requests/` `{line_ids, supplier}` ; `POST /purchase-orders/{id}/send/` · `cancel/` · `close/` ; `GET /purchase-orders/{id}/pdf/`.
- [ ] **Step 1: Écrire les tests** — `test_orders.py` : BC depuis deux DA approuvées du même site (une ligne de DA déjà commandée refusée, une DA d'un autre site refusée) ; prix repris de la condition d'achat ; totaux HT, TVA, TTC ; envoi : e-mail avec pièce jointe PDF au contact principal et copie à l'acheteur (boîte de test), statut `SENT`, historique des prix ; fournisseur bloqué refusé ; BC en EUR sans taux refusé ; sans adresse refusé ; renvoyer un BC envoyé refusé ; annulation : DA de nouveau `APPROVED`, ligne commandable ; PDF `%PDF` ; le magasinier lit, ne crée pas (403).
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire modèles, migration, services, gabarit, tâche, vues ; schéma ; types.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; spectacular.**

---

### Task 5: Quantités en commande et DA depuis un OT

**Files:**
- Create: `backend/apps/purchasing/services/on_order.py`, `backend/apps/purchasing/tests/test_on_order.py`
- Modify: `backend/apps/purchasing/services/{requests,orders}.py` (recalcul), `backend/apps/work/api/resources.py` (action `request-purchase` sur une pièce d'OT et champ `purchase_status`), `backend/schema.yml`

**Interfaces:**
- Consumes: `inventory.services.stock.line_for` ; `work.services.parts_stock.is_stocked`, `source_warehouse`.
- Produces:
  - `services.on_order.refresh(item, warehouse)` : `ItemStock.qty_on_order` = Σ lignes de DA `APPROVED` non commandées + Σ (commandé − reçu) des lignes de BC `SENT` (et suivants), pour ce magasin ; appelé à chaque approbation, commande, envoi, annulation.
  - `services.requests.from_work_order_part(part, *, user, quantity=None) -> PurchaseRequest` : pièce non stockée, ou stockée dont le disponible ne couvre pas (prévu − sorti) ; DA brouillon `WORK_ORDER`, ligne liée à la pièce (destination : magasin de la pièce, ou l'OT) ; refus si une DA ouverte existe déjà pour la pièce.
  - API `POST /work-orders/{id}/parts/{pid}/request-purchase/` `{quantity?}` → DA ; champ de la pièce `purchase_request` `{id, code, status}` ou vide.
- [ ] **Step 1: Écrire les tests** — `test_on_order.py` : DA approuvée → quantité en commande ; BC envoyé → reste à recevoir (pas de double compte avec la DA) ; BC annulé → retour à la DA approuvée ; DA annulée → 0 ; DA depuis une pièce non stockée (destination l'OT) ; depuis une pièce stockée en rupture (quantité = manque) ; refus si une DA ouverte existe pour la pièce ; refus pour une pièce stockée couverte par le stock.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire ; schéma ; types.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; spectacular.**

---

### Task 6: Frontend : conditions d'achat et contrats

**Files:**
- Create: `frontend/src/features/purchasing/api.ts`, `SupplierItemsTab.tsx`, `ContractsPage.tsx`, `purchasing-conditions.test.tsx`
- Modify: fiche article (onglet « Fournisseurs et prix »), fiche fournisseur (onglets « Articles et prix », « Contrats »), `router.tsx` (`/purchasing/contracts`), `Sidebar.tsx` (section Achats), `frontend/src/test/fixtures.ts`, locales

**Interfaces:**
- Consumes: API des tâches 1 et 2.
- Produces:
  - `SupplierItemsTab({item})` : conditions par fournisseur (principal en tête, statut du fournisseur, prix et devise, délai, conditionnement, validité), ajout et modification (acheteur), courbe des prix (Recharts) avec la même série en tableau.
  - Onglet « Articles et prix » du fournisseur (mêmes lignes, vues côté fournisseur).
  - `ContractsPage` : liste filtrable (type, fournisseur, « échéance sous 60 jours »), fiche en dialogue (machines couvertes, préavis), pièces jointes ; badge « Échéance proche ».
- [ ] **Step 1: Écrire les tests** — l'onglet de l'article montre le principal en tête et la courbe en tableau ; l'acheteur ajoute une condition (POST), le magasinier ne voit pas « Ajouter » ; la liste des contrats filtre « échéance proche » ; un contrat proche de son échéance porte le badge.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire ; libellés FR/EN.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `prettier --check`, `build`.**

---

### Task 7: Frontend : DA, approbations, BC et « Demander l'achat » depuis l'OT

**Files:**
- Create: `frontend/src/features/purchasing/PurchaseRequestsPage.tsx`, `PurchaseRequestPage.tsx`, `PurchaseOrdersPage.tsx`, `PurchaseOrderPage.tsx`, `purchasing-flow.test.tsx`
- Modify: `router.tsx` (`/purchasing/requests`, `/purchasing/requests/$requestId`, `/purchasing/orders`, `/purchasing/orders/$orderId`), `Sidebar.tsx`, `ResourcesTab.tsx` (bouton « Demander l'achat »), locales

**Interfaces:**
- Consumes: API des tâches 3 à 5.
- Produces:
  - Liste des DA (statut, origine, montant, « À approuver » pour moi), « Nouvelle demande » (lignes : article ou description, quantité, prix estimé, magasin) ; fiche : frise des niveaux (décision, qui, quand, commentaire), boutons selon l'état et les droits (Soumettre, Approuver, Rejeter avec commentaire, Repasser en brouillon, Annuler), lien vers l'OT d'origine.
  - Liste des BC ; « Créer le BC » depuis les lignes de DA approuvées cochées (choix du fournisseur, principal proposé) ; fiche : lignes modifiables en brouillon, devise et taux, totaux HT/TVA/TTC, « Envoyer au fournisseur » (confirmation avec l'adresse), « Bon de commande (PDF) », « Annuler ».
  - Dans l'OT, pièce non stockée ou en rupture : « Demander l'achat » → DA brouillon ouverte ; pièce avec DA : son code et son statut.
- [ ] **Step 1: Écrire les tests** — créer une DA puis la soumettre ; l'approbateur voit « Approuver » et la frise ; « Rejeter » exige un commentaire ; « Créer le BC » envoie les lignes cochées ; « Envoyer au fournisseur » affiche l'adresse puis envoie ; « Demander l'achat » depuis l'OT ouvre la DA.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire ; libellés FR/EN.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `prettier --check`, `build`.**

---

### Task 8: Jeu de démonstration, documentation et vérification de bout en bout

**Files:**
- Create: `backend/apps/purchasing/seed.py`, `backend/apps/purchasing/tests/test_seed.py`
- Modify: `backend/apps/purchasing/apps.py` (seeder après le stock), `docs/conception/00-synthese.md` (E37), `02-modele-de-donnees.md` § 14, `03-api.md` § 14, `04-ecrans.md` § 3.10, `README.md`, `CLAUDE.md`

**Interfaces:**
- Produces: `seed_purchasing(org) -> str` (idempotent) :
  - conditions d'achat : pour chaque article stocké, 1 à 3 fournisseurs parmi les distributeurs et fabricants du jeu (un principal), prix autour du coût de référence, devise du tiers (EUR pour les fournisseurs à l'import, avec un prix converti à un taux réaliste), délais du tiers ; historique des prix sur 18 mois (3 à 6 points) ;
  - règles d'approbation par défaut ; contrats : 2 de maintenance (dont un qui arrive à échéance sous 30 jours), 1 de sous-traitance, 3 garanties de machines ;
  - DA : 2 brouillons, 2 soumises (dont une de 8 200 TND approuvée au niveau 1, en attente de l'administrateur), 3 approuvées dont une depuis un OT, 1 rejetée, 1 commandée ; BC : 1 brouillon, 2 envoyés (dont un en EUR), 1 annulé ; aucun e-mail envoyé par le jeu.
- [ ] **Step 1: Écrire le test** — `test_seed.py` : volumes ci-dessus ; un seul principal par article ; la DA de 8 200 TND attend le niveau 2 ; les quantités en commande correspondent aux DA approuvées et aux BC envoyés ; second appel sans doublon ; aucun e-mail dans la boîte de test.
- [ ] **Step 2: Le voir échouer ; écrire `seed_purchasing` ; le voir passer.**
- [ ] **Step 3: Documentation** — E37 (les 6 points ci-dessus, justifiés) ; 02 § 14 tel que livré ; 03 § 14 ; 04 § 3.10 ; README (achats : conditions, contrats, DA et approbations, BC et envoi, comptes à essayer) ; CLAUDE.md : lot 9 exécuté.
- [ ] **Step 4: Vérification complète** — backend (pytest, ruff check + format --check, makemigrations --check, spectacular) ; frontend (test, lint, typecheck, prettier, build) ; pile : `migrate`, `seed_demo` deux fois, `docker compose restart backend worker beat`, une page chargée par Vite.
- [ ] **Step 5: Essai de bout en bout** (proxy Vite) : le chef d'équipe crée une DA de 8 000 TND ; le responsable l'approuve (niveau 1), l'administrateur aussi (niveau 2) ; le demandeur n'approuve pas sa propre DA ; quantité en commande visible dans le stock ; l'acheteur crée le BC, ajoute un taux pour un fournisseur en EUR, l'envoie : l'e-mail avec le PDF arrive dans Mailpit ; fournisseur bloqué refusé ; annulation d'un BC ; « Demander l'achat » depuis un OT ; nettoyage listé dans le registre.

## Contrôles manuels (navigateur)

1. `chef.equipe@demo.gmao` : Achats › DA › « Nouvelle demande » (deux lignes), « Soumettre ».
2. `responsable@demo.gmao` : « À approuver » : approuver la DA du chef d'équipe ; ouvrir la DA de 8 200 TND (en attente de l'administrateur) ; `admin@demo.gmao` l'approuve.
3. `acheteur@demo.gmao` : « Créer le BC » depuis les lignes approuvées, saisir le taux pour un fournisseur en EUR, « Envoyer au fournisseur » ; ouvrir Mailpit (http://localhost:8025) : l'e-mail et son PDF ; Contrats : celui qui arrive à échéance.
4. Fiche d'un article : onglet « Fournisseurs et prix » (principal, courbe des prix) ; Stock : quantité en commande.
5. Un OT avec une pièce non stockée : « Demander l'achat ».
