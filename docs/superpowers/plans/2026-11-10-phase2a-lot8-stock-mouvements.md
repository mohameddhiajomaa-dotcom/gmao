# Phase 2A — Lot 8 : Magasins, stock et mouvements — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Phase 1 validée le 2026-11-10. Choix du 2026-11-10 pour la phase 2A : **5 lots** (ci-dessous) ; **lots de traçabilité en 2A**, numéros de série en phase 3 avec les rotables ; BC envoyés **en PDF par e-mail** (lot 9) ; jeu de démonstration du stock **reconstitué sur 18 mois**.

**Découpage de la phase 2A** (chaque lot a son plan, écrit quand il est lancé) :

| Lot | Contenu |
|---|---|
| **8 — Magasins, stock et mouvements** (ce plan) | Magasins et emplacements codifiés, soldes par magasin, lots et péremptions, mouvements (entrée, sortie, retour, transfert, ajustement, rebut), CUMP, règles 7 et 8, réservations des OT approuvés, sorties et retours depuis l'OT, ruptures, étiquettes et scan, valorisation. |
| 9 — Conditions d'achat, DA et BC | Articles et prix par fournisseur, historique des prix, DA (manuelle, depuis un OT) et approbation par seuils (Q6), BC depuis les DA, envoi du PDF par e-mail, quantités en commande, contrats et garanties. |
| 10 — Suivi des commandes et réceptions | Accusés de réception, dates promises et reports, relances automatiques, expéditions, réceptions avec contrôle de conformité (entrée en stock au CUMP), non-conformités et retours fournisseur, retards visibles sur les OT en attente de pièces. |
| 11 — Inventaires et réapprovisionnement | Classes ABC, inventaires tournants et annuels, validation des écarts ; paramètres et calcul assisté (SS, point de commande, Poisson, Wilson), propositions ; règles 9, 10 et 11 ; alertes. |
| 12 — Remplacement de composant et livraison 2A | « Remplacer un composant » par OT (règle 5, non sérialisés), widgets de l'accueil (stock bas, réservations, arrivées, DA, commandes en retard), jeu de démonstration et README de fin de phase 2A. |

**Goal:** Gérer le stock physique : magasins et emplacements de rangement, quantités par article et par magasin (physique, réservée, disponible), lots et dates de péremption, mouvements tracés et valorisés au CUMP, imputation obligatoire des sorties (règle 7), sortie des pièces d'un OT qui décrémente le stock et impute le coût au CUMP à l'OT et à la machine (règle 8), réservation des pièces des OT approuvés, ruptures, étiquettes QR et résolution d'un code scanné, valeur du stock ; avec 18 mois de mouvements de démonstration.

**Architecture:** Dans l'app `inventory` (conception 02 § 13), à côté du catalogue. Un service `inventory.services.stock` est le seul à écrire les soldes : chaque opération verrouille la ligne de stock (`select_for_update`), écrit un mouvement immuable (quantité signée, coût, solde et CUMP après) et met à jour le solde. Les OT (app `work`) appellent ce service : réservation et libération par les crochets du workflow, sortie et retour depuis la pièce de l'OT, dont la quantité utilisée et le coût deviennent ceux des mouvements. Étiquettes en PDF avec WeasyPrint (comme les machines, lot 3.1).

**Tech Stack:** existant.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 10.1 (traçabilité, péremption), § 10.3 (stock), § 10.5 (mouvements), § 10.6 (valorisation au CUMP), règles 7 et 8 ; conception : [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 13 ; [03-api](../../conception/03-api.md) § 13 (stock) et `/scan/` ; [04-ecrans](../../conception/04-ecrans.md) § 3.9 ; [01-architecture](../../conception/01-architecture.md) § 3 (matrice : « Stock, mouvements, inventaires ») ; [00-synthese](../../conception/00-synthese.md) Q15 (valeur par machine), § 5.1 (seed 2A).

## Global Constraints

- Règle 7 : « Aucune sortie de pièce sans OT ou centre de coût. » ; SPEC 10.5 : « Toute sortie est imputée obligatoirement à un OT et à une machine, ou, pour les consommables, à un centre de coût. »
- Règle 8 : « Toute pièce consommée sur un OT : crée un mouvement de stock et décrémente le stock ; impute son coût au CUMP à l'OT et à la machine. »
- SPEC 10.3 : « Quantités suivies : physique, réservée, disponible (= physique − réservée), en commande, en réparation. » ; « Réservation automatique des pièces prévues sur les OT approuvés. » ; emplacements codifiés « allée-étagère-niveau-case ».
- Conception § 13 : CUMP à l'entrée `(qté × CUMP + qté reçue × prix) / (qté + qté reçue)` ; sorties, transferts et rebuts au CUMP du magasin source ; une sortie qui ne peut pas être servie en totalité crée une rupture (`StockoutEvent`).
- Matrice des rôles « Stock, mouvements, inventaires » : Admin Tout ; Resp. maint. L (+ valider les écarts, lot 11) ; Méthodes L ; Chef d'équipe L, sorties sur les OT de son équipe ; Technicien L, sorties sur ses OT ; Magasinier Tout ; Acheteur L ; Direction L.
- Quantités à 3 décimales en unité de sortie ; CUMP à 4 décimales ; montants à 3 décimales (TND) ; mouvements immuables ; dates à l'heure du site.
- Conventions des lots précédents (services seuls à écrire, droits par site, tests `test_rule_NN_…`, ruff + format, schéma validé, types régénérés, i18n FR/EN, jeu idempotent, `docker compose exec frontend npm install` si une dépendance change).

## Review Focus

- **Stock négatif en concurrence** : deux sorties simultanées du même article dans le même magasin ne descendent jamais sous zéro (verrou de la ligne) ; une sortie, un transfert ou un rebut supérieur au disponible est refusé ou servi en partie avec une rupture → tests tâche 2.
- **Réservation détournée** : une sortie pour un autre OT, un transfert ou un rebut ne prend pas une quantité réservée ; l'OT qui a réservé la consomme → tests tâches 2 et 4.
- **CUMP faussé** : entrée sur un stock à zéro (le CUMP devient le prix d'entrée), ajustement positif quand le CUMP est nul (coût de référence de l'article), retour d'OT au coût de sa sortie, transfert au CUMP de la source → tests tâche 2.
- **Lot périmé ou manquant** : un article suivi par lot exige un numéro à l'entrée, et une date de péremption s'il est périssable ; la sortie propose le lot qui périme le plus tôt (FEFO) et refuse un lot périmé → tests tâche 2.
- **Cycle de vie de l'OT** : annuler ou clôturer libère les réservations restantes ; un retour ne dépasse pas la quantité sortie ; la quantité utilisée d'une pièce stockée ne se saisit plus à la main ; un OT sans machine impute la sortie à un centre de coût → tests tâche 4.

## Hors périmètre de ce lot

- **Lot 9** : quantités en commande (DA approuvées, BC ouverts). **Lot 10** : réceptions de BC et retours fournisseur (`RETURN_TO_SUPPLIER`), conversion d'unité d'achat. **Lot 11** : classes ABC, inventaires, paramètres de réappro, règles 9 à 11. **Lot 12** : remplacement de composant (règle 5), widgets.
- **Phase 2B** : position des magasins sur le plan d'usine, kits de gammes réservés à la génération. **Phase 3** : numéros de série et rotables (envoi et retour de réparation, quantité en réparation), analyses (rotation, dormants, taux de service), saisie hors-ligne sur mobile.

## Écarts à la conception (consignés à la tâche 8, écart E36)

1. Quantités par magasin et par lot, pas par emplacement de rangement : chaque ligne de stock a un emplacement par défaut (étiquette, rangement) ; pas de `LotStock.bin_id`.
2. Entrée hors commande (droit `receive_stock`) pour le stock initial et les entrées sans BC, en attendant les réceptions du lot 10.
3. Retour d'une pièce d'OT valorisé au coût moyen de ses sorties (et non au CUMP du jour), pour que le coût de l'OT revienne exactement en arrière ; il entre dans le CUMP comme une entrée.
4. Sortie demandée au-delà du disponible : servie en partie (ce qui est disponible) avec une rupture pour le reste ; rien de disponible → aucune sortie, rupture enregistrée, réponse `served = 0`.
5. Pièce d'OT : `warehouse` (magasin source, par défaut le magasin principal du site) ; pour un article stocké, quantité utilisée et coût viennent des mouvements (sorties − retours) ; pour un article non stocké ou une pièce décrite en texte, saisie et coût de référence comme en phase 1. Un OT sans machine impute ses sorties à un centre de coût.
6. Articles suivis par numéro de série : gérés en quantité, sans numéros, jusqu'à la phase 3.

## Structure des fichiers

```text
backend/apps/inventory/
├── models/stock.py                 # Warehouse, Bin, Lot, ItemStock, LotStock, StockMovement, Reservation, StockoutEvent
├── services/{warehouses,stock,valuation,labels}.py
├── api/{warehouses,stock,scan}.py
├── templates/inventory/labels.html
└── tests/{test_warehouses,test_stock,test_stock_api,test_labels_scan,test_seed_stock}.py
backend/apps/work/services/parts_stock.py   # sortie, retour, réservations de l'OT
backend/apps/work/tests/test_parts_stock.py
frontend/src/features/stock/{api.ts,StockPage.tsx,MovementsPage.tsx,WarehousesPage.tsx,MovementDialogs.tsx,ScanField.tsx}
frontend/src/features/items/StockTab.tsx
```

---

### Task 1: Magasins et emplacements de rangement

**Files:**
- Create: `backend/apps/inventory/models/stock.py` (Warehouse, Bin), `services/warehouses.py`, `api/warehouses.py`, `tests/test_warehouses.py`, migration
- Modify: `backend/apps/inventory/models/__init__.py`, `apps.py` (audit), `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `Warehouse(BaseModel, SoftDeleteModel)` : `site`, `code` (unique vivant dans l'organisation, majuscules), `name`, `manager` (FK `people.Employee`, nullable), `is_default` (un seul magasin principal par site), `is_active`.
  - `Bin(BaseModel)` : `warehouse`, `aisle`, `rack`, `level`, `slot` (`CharField(10)`, majuscules), `code` (calculé : parties non vides jointes par « - », ex. `A-03-02-04` ; unique dans le magasin), `is_active`.
  - `services.warehouses` : `save_warehouse(warehouse, *, user)` (cocher « principal » décoche l'autre magasin principal du site) ; `delete_warehouse` (refus `has_stock` s'il reste du stock ou des mouvements : « Désactivez ce magasin ») ; `save_bin(bin, *, user)` (code en double « Cet emplacement existe déjà. ») ; `generate_bins(warehouse, *, aisles, racks, levels, slots, user) -> int` (grille, sans doublon) ; `default_warehouse(site) -> Warehouse | None`.
  - API `/warehouses/` (`SiteScopedViewSet`), `/warehouses/{id}/bins/` (CRUD) et `POST /warehouses/{id}/bins/generate/` `{aisles: "A-C", racks: 4, levels: 3, slots: 0}`.
  - `system_roles` : `WAREHOUSE_READ` (`view_warehouse`, `view_bin`) pour les rôles qui lisent les OT, l'Acheteur et la Direction ; Magasinier et Admin : `add/change/delete_warehouse`, `add/change_bin`.
- [ ] **Step 1: Écrire les tests** — `test_warehouses.py` : code en majuscules et unique ; un seul principal par site ; code d'emplacement calculé `A-03-02-04` ; `generate_bins` « A-C », 4, 3 → 36 emplacements, second appel sans doublon ; un magasin avec du stock ne se supprime pas (testé à la tâche 2) ; le magasinier crée un magasin (201), le technicien le lit et ne le crée pas (403).
- [ ] **Step 2: Les voir échouer** (`ImportError` sur `Warehouse`).
- [ ] **Step 3: Écrire modèles, migration, services, vues, rôles ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `makemigrations --check` ; spectacular.**

---

### Task 2: Soldes, lots et mouvements valorisés au CUMP (règle 7)

**Files:**
- Create: `backend/apps/inventory/services/stock.py`, `backend/apps/inventory/tests/test_stock.py`, migration
- Modify: `backend/apps/inventory/models/stock.py`

**Interfaces:**
- Consumes: Task 1 ; `Item.tracking` (`LOT`), `Item.has_expiry`, `Item.reference_cost`, `Item.stock_policy` ; `core.CostCenter` ; `LookupValue` du domaine `scrap_reason`.
- Produces:
  - `Lot(BaseModel)` : `item`, `number` (unique par article, majuscules), `expires_on` (nullable), `received_on` ; `is_expired(on=None)`.
  - `ItemStock(BaseModel)` : `item`, `warehouse` (uniques ensemble), `default_bin`, `qty_on_hand`, `qty_reserved`, `qty_on_order` (0 jusqu'au lot 9), `average_cost` (4 décimales), `last_movement_at`, `last_issue_at` ; propriétés `qty_available`, `value`.
  - `LotStock(BaseModel)` : `lot`, `item_stock` (uniques ensemble), `quantity`.
  - `MovementType` : `RECEIPT` « Entrée », `ISSUE` « Sortie », `RETURN` « Retour », `TRANSFER_OUT` « Transfert (départ) », `TRANSFER_IN` « Transfert (arrivée) », `ADJUSTMENT` « Ajustement », `SCRAP` « Rebut ».
  - `StockMovement(BaseModel)` immuable : `item_stock`, `movement_type`, `quantity` (signée), `unit_cost`, `total_cost` (signé), `qty_after`, `average_cost_after`, `work_order`, `work_order_part`, `asset`, `cost_center`, `lot`, `bin`, `transfer_group` (UUID), `reason` (FK `LookupValue`), `comment`, `performed_by`, `performed_at` ; contrainte CHECK (règle 7) : `ISSUE` → (`work_order` et (`asset` ou `cost_center`)) ou `cost_center`.
  - `StockoutEvent(BaseModel)` : `item_stock`, `work_order`, `requested_qty`, `available_qty`, `occurred_at`, `resolved_at`.
  - `IssueResult` (dataclass) : `movements: list[StockMovement]`, `served: Decimal`, `shortfall: Decimal`, `stockout: StockoutEvent | None`.
  - `services.stock` (le seul à écrire soldes et mouvements ; chaque fonction verrouille la ligne) : `line_for(item, warehouse, *, lock=False) -> ItemStock` ; `receive(item, warehouse, quantity, unit_cost, *, user, lot_number="", expires_on=None, performed_at=None, comment="") -> StockMovement` ; `issue(item, warehouse, quantity, *, user, work_order=None, work_order_part=None, asset=None, cost_center=None, lot=None, performed_at=None, use_reservation=None) -> IssueResult` ; `return_to_stock(item, warehouse, quantity, unit_cost, *, user, work_order=None, work_order_part=None, lot=None, performed_at=None) -> StockMovement` ; `transfer(item, source, target, quantity, *, user, lot=None) -> tuple[StockMovement, StockMovement]` ; `adjust(item, warehouse, delta, *, user, comment, lot=None) -> StockMovement` (commentaire obligatoire) ; `scrap(item, warehouse, quantity, *, user, reason, lot=None, comment="") -> StockMovement` (motif obligatoire) ; `fefo_lots(item_stock, quantity) -> list[tuple[Lot, Decimal]]` (lots non périmés, péremption la plus proche d'abord).
  - Permissions (`StockMovement.Meta.permissions`) : `receive_stock` « Entrer du stock hors commande », `issue_stock` « Sortir du stock », `transfer_stock` « Transférer entre magasins », `adjust_stock` « Ajuster et mettre au rebut » ; `system_roles` : `STOCK_READ` (`view_itemstock`, `view_stockmovement`, `view_lot`, `view_reservation`, `view_stockoutevent`) avec `WAREHOUSE_READ` ; Magasinier et Admin : les quatre droits ci-dessus ; Technicien et Chef d'équipe : aucun droit de mouvement (ils sortent les pièces de leurs OT par le droit d'exécution, tâche 4).
  - Messages : `quantity` « Quantité positive attendue. » ; règle 7 « Imputez la sortie à un OT et une machine, ou à un centre de coût. » ; `lot_number` « Numéro de lot obligatoire pour cet article. » ; `expires_on` « Date de péremption obligatoire pour cet article. » ; `lot` « Lot périmé. » ; « Stock insuffisant (disponible : %(qty)s). » (transfert, rebut, ajustement négatif) ; `reason` « Motif obligatoire. ».
- [ ] **Step 1: Écrire les tests** — `test_stock.py` : CUMP : entrée 10 à 5,000 puis 10 à 7,000 → CUMP 6,0000, valeur 120,000 ; entrée sur un stock à zéro → CUMP = prix ; sortie de 4 → solde 16, coût 24,000, CUMP inchangé ; `test_rule_07_issue_requires_imputation` (ni OT ni centre de coût → refus ; centre de coût seul → accepté ; OT avec machine → accepté) ; sortie de 30 sur 16 disponibles → 16 servis, rupture de 14 ; rien de disponible → 0 servi, rupture, aucun mouvement ; une quantité réservée pour un OT n'est pas sortie pour un autre ; deux sorties en concurrence (deux transactions) ne font jamais passer sous zéro ; transfert 5 → deux mouvements liés, CUMP de la cible recalculé au coût de la source ; ajustement positif quand le CUMP est nul → coût de référence ; rebut sans motif refusé ; lot : entrée d'un article suivi sans numéro refusée, sans péremption refusée s'il est périssable ; sortie FEFO sur deux lots (le plus proche d'abord, sur deux mouvements) ; lot périmé refusé et ignoré par FEFO ; un mouvement ne se modifie pas ; un magasin avec stock ne se supprime pas.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire modèles, migration, `services/stock.py`.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `makemigrations --check`.**

---

### Task 3: API du stock, des mouvements, des lots et de la valorisation

**Files:**
- Create: `backend/apps/inventory/api/stock.py`, `backend/apps/inventory/services/valuation.py`, `backend/apps/inventory/tests/test_stock_api.py`
- Modify: `backend/config/api_v1.py`, `backend/config/settings/base.py` (énumérations), `backend/schema.yml`

**Interfaces:**
- Consumes: Task 2.
- Produces:
  - `GET /stock/` (lignes des sites lisibles ; filtres `warehouse`, `site`, `item`, `category`, `search`, `in_stock`) : `{id, item, item_code, item_name, stock_unit, warehouse, warehouse_code, default_bin_code, qty_on_hand, qty_reserved, qty_available, qty_on_order, average_cost, value, lots: [...]}` ; `GET /stock/{id}/` ; `PATCH /stock/{id}/` (emplacement par défaut).
  - `GET /stock-movements/` (lecture seule ; filtres `item`, `warehouse`, `movement_type`, `work_order`, `from`, `to`) ; `POST /stock-movements/receive/` (`receive_stock`), `issue/` (`issue_stock` ; imputation centre de coût, ou OT avec `work.execute` sur cet OT), `return/`, `transfer/` (`transfer_stock`), `adjust/` et `scrap/` (`adjust_stock`) : réponse `{movements, served, shortfall}` pour la sortie, le mouvement sinon.
  - `GET /lots/` (filtres `item`, `warehouse`, `expiring_within` jours, `expired`).
  - `services.valuation.valuation(site_ids, by) -> list[dict]` et `GET /inventory/valuation/?by=category|warehouse|machine` ; par machine (Q15) : valeur des articles de sa nomenclature, « exclusives » (utilisées seulement sur elle) et « partagées » séparées.
  - `ENUM_NAME_OVERRIDES` : `MovementTypeEnum`.
- [ ] **Step 1: Écrire les tests** — `test_stock_api.py` : le magasinier entre du stock (201) ; le technicien ne fait pas d'entrée (403) ; il sort sur son OT (200) mais pas sur un centre de coût (403) ; la liste du stock ne montre pas les magasins d'un site non lisible ; filtres `in_stock` et `expiring_within` ; valorisation par magasin et par famille égale à Σ quantité × CUMP ; par machine, exclusives et partagées ; schéma `--fail-on-warn`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire vues, sérialiseurs, routes ; schéma ; `npm run api:types`.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; spectacular.**

---

### Task 4: Pièces d'OT : réservations, sorties et retours (règle 8)

**Files:**
- Create: `backend/apps/work/services/parts_stock.py`, `backend/apps/work/tests/test_parts_stock.py`, migration `work`
- Modify: `backend/apps/work/models/execution.py` (`WorkOrderPart.warehouse`), `services/resources.py` (quantité utilisée en lecture seule pour un article stocké), `api/resources.py` (actions), `apps.py` (crochets), `backend/apps/inventory/models/stock.py` (`Reservation`), `backend/schema.yml`

**Interfaces:**
- Consumes: Task 2 (`issue`, `return_to_stock`, `IssueResult`) ; `workflow.register_hook` ; `selectors.machine_of` ; `costs.refresh`.
- Produces:
  - `Reservation(BaseModel)` : `item_stock`, `work_order`, `work_order_part` (une réservation active par pièce), `quantity`, `needed_on`, `status` (`ACTIVE`, `CONSUMED`, `RELEASED`).
  - `WorkOrderPart.warehouse` (FK `inventory.Warehouse`, nullable ; par défaut le magasin principal du site pour un article stocké).
  - `services.parts_stock` : `reserve(work_order, *, user)` (crochet `APPROVED` : pièces stockées, quantité prévue − déjà sortie, au plus le disponible ; idempotent) ; `release(work_order, *, user)` (crochets `CLOSED`, `CANCELLED`) ; `issue_part(part, *, user, quantity, warehouse=None, lot=None, cost_center=None) -> IssueResult` (consomme d'abord sa réservation ; imputation : l'OT et sa machine, ou un centre de coût pour un OT sans machine ; met à jour `quantity_used`, `unit_cost` = coût moyen des sorties nettes, `cost`, puis `costs.refresh`) ; `return_part(part, *, user, quantity, lot=None)` (au plus la quantité sortie nette, au coût moyen de ses sorties).
  - Règles : pour un article stocké, `quantity_used` n'est plus modifiable par le `PATCH` de la pièce (`quantity_used` « Sortez la pièce du magasin. ») ; un OT clôturé ou annulé ne sort plus rien (`ensure_editable`).
  - API `POST /work-orders/{id}/parts/{pid}/issue/` `{quantity, warehouse?, lot?, cost_center?}` → `{part, served, shortfall}` ; `POST …/return/` `{quantity, lot?}` → pièce ; droits : `inventory.issue_stock` sur le site ou exécution de l'OT (`can_execute`) ; champs de la pièce : `warehouse`, `warehouse_code`, `is_stocked`, `qty_reserved`, `qty_available` (dans son magasin).
- [ ] **Step 1: Écrire les tests** — `test_parts_stock.py` : `test_rule_08_issue_on_a_work_order` (stock décrémenté, mouvement imputé à l'OT et à la machine, coût de la pièce au CUMP et non au coût de référence, coûts de l'OT recalculés) ; l'approbation réserve, l'annulation libère, la clôture libère le reste ; la sortie consomme la réservation et peut dépasser le disponible des autres ; retour au coût des sorties (le coût de l'OT revient en arrière) ; retour supérieur à la quantité sortie refusé ; `PATCH quantity_used` d'une pièce stockée refusé, d'une pièce non stockée accepté (coût de référence) ; OT sans machine : sortie refusée sans centre de coût, acceptée avec ; le technicien sort sur son OT, pas sur celui d'un autre (403) ; rupture enregistrée avec l'OT.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire modèle, migration, services, crochets, vues ; schéma ; types.**
- [ ] **Step 4: Les voir passer ; suite complète (les tests des lots 6.1 et 6.2 qui saisissent `quantity_used` sur une pièce stockée sont adaptés : décision consignée) ; ruff ; spectacular.**

---

### Task 5: Étiquettes et code scanné

**Files:**
- Create: `backend/apps/inventory/services/labels.py`, `backend/apps/inventory/templates/inventory/labels.html`, `backend/apps/inventory/api/scan.py`, `backend/apps/inventory/tests/test_labels_scan.py`
- Modify: `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: étiquettes des machines (lot 3.1 : planche A4 de 24, QR en SVG).
- Produces:
  - `POST /bins/labels/` `{bin_ids}` et `POST /items/labels/` `{item_ids, warehouse?}` → PDF (planche A4 de 24, 100 au plus) ; QR de l'emplacement : `BIN:<magasin>:<code>` ; QR de l'article : `ITEM:<code>`.
  - `GET /scan/?code=` → `{kind: "asset" | "item" | "bin" | "lot", id, code, label, warehouse?, item?}` : accepte les contenus des QR, l'adresse de la fiche d'une machine (QR du lot 3.1), un code machine, un code article, une référence (OEM, constructeur, fournisseur) ou un numéro de lot ; 404 « Code inconnu. » ; seulement dans les sites lisibles.
- [ ] **Step 1: Écrire les tests** — `test_labels_scan.py` : PDF des emplacements et des articles (`%PDF`, 101 → 400) ; `scan` résout `BIN:MAG-SFX:A-01-01`, `ITEM:<code>`, une référence OEM, un numéro de lot, le QR d'une machine ; code inconnu → 404 ; machine d'un site non lisible → 404.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire services, gabarit, vues ; schéma ; types.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; spectacular.**

---

### Task 6: Frontend : magasins, stock et mouvements

**Files:**
- Create: `frontend/src/features/stock/api.ts`, `WarehousesPage.tsx`, `StockPage.tsx`, `MovementsPage.tsx`, `MovementDialogs.tsx`, `ScanField.tsx`, `stock.test.tsx`, `frontend/src/features/items/StockTab.tsx`
- Modify: `frontend/src/router.tsx` (`/stock`, `/stock/movements`, `/administration/warehouses`), `Sidebar.tsx` (« Stock » avec `inventory.view_itemstock` ; « Magasins » avec `inventory.change_warehouse`), fiche article (onglet « Stock »), `frontend/src/test/fixtures.ts`, locales

**Interfaces:**
- Consumes: API des tâches 1, 3 et 5.
- Produces:
  - `WarehousesPage` : magasins par site (principal, responsable, actif), emplacements en grille, « Générer des emplacements », « Imprimer les étiquettes » (emplacements cochés).
  - `StockPage` : soldes (article, magasin, emplacement, physique, réservé, disponible, CUMP, valeur ; lots qui périment sous 30 jours signalés), filtres magasin, famille, recherche, « En stock seulement » ; actions selon les droits : « Entrée », « Sortie » (centre de coût ou OT et machine — règle 7), « Transfert », « Ajustement », « Rebut » (motif) ; chaque dialogue accepte un code scanné (`ScanField` : saisie + Entrée → `/scan/`) ; lot proposé par péremption.
  - `MovementsPage` : journal filtrable (date, type, article, magasin, OT), liens vers l'OT et l'article ; export.
  - `StockTab` (fiche article) : soldes par magasin, lots et péremptions, derniers mouvements.
- [ ] **Step 1: Écrire les tests** — `stock.test.tsx` : la liste affiche disponible = physique − réservé et la valeur ; une sortie sans OT ni centre de coût montre l'erreur de la règle 7 ; une sortie partielle affiche « Rupture : 14 manquants » ; un code scanné remplit l'article ; le magasinier voit « Entrée », le technicien non ; la page Magasins génère des emplacements et imprime leurs étiquettes ; l'onglet « Stock » de l'article liste ses lots.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire les pages ; libellés FR/EN.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `prettier --check`, `build`.**

---

### Task 7: Frontend : sortie et retour des pièces depuis l'OT

**Files:**
- Create: `frontend/src/features/work-orders/parts-stock.test.tsx`
- Modify: `frontend/src/features/work-orders/ResourcesTab.tsx`, `resources-api.ts`, locales

**Interfaces:**
- Consumes: Task 4 (actions et champs de la pièce).
- Produces: dans « Ressources › Pièces », pour une pièce stockée : magasin, réservé, sorti, disponible ; boutons « Sortir » (quantité proposée = prévue − sortie ; magasin ; lot proposé ; centre de coût si l'OT n'a pas de machine) et « Retour » ; « Quantité utilisée » en lecture seule ; toast « Rupture : N manquant(s) » ; pour une pièce non stockée, saisie comme en phase 1.
- [ ] **Step 1: Écrire les tests** — `parts-stock.test.tsx` : « Sortir » envoie la quantité proposée et met à jour la ligne ; sortie partielle → message de rupture ; « Retour » limité à la quantité sortie ; la quantité utilisée d'une pièce stockée n'est pas modifiable ; le technicien voit « Sortir » sur son OT.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire ; libellés FR/EN.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `prettier --check`, `build`.**

---

### Task 8: Stock de démonstration sur 18 mois, documentation et vérification de bout en bout

**Files:**
- Create: `backend/apps/inventory/tests/test_seed_stock.py`
- Modify: `backend/apps/inventory/seed.py` (`seed_stock`), `backend/apps/work/apps.py` (enregistre `seed_stock` après `seed_work_history` : il a besoin des OT), `docs/conception/00-synthese.md` (E36 ; § 5.3 lots de la phase 2A), `02-modele-de-donnees.md` § 13, `03-api.md`, `04-ecrans.md` § 3.9, `README.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: tout ce qui précède ; historique des OT (lot 6.2) et pièces des OT ouverts (lot 7.2).
- Produces: `seed_stock(org) -> str` (idempotent) :
  - magasins `MAG-SFX` (principal de Sfax), `MAG-SFX-ELE` (atelier électrique), `MAG-SOU` (principal de Sousse) ; emplacements générés (A–C × 4 × 3 dans les principaux, A × 4 × 3 dans l'atelier) ; responsable : le magasinier de démonstration ;
  - stock initial il y a 18 mois pour les articles stockés utilisés dans les nomenclatures du site (2 à 3 fois la quantité installée, au coût de référence ± 5 %), entrées périodiques (tous les 3 mois pour les articles consommés, prix en hausse de 1 à 4 %), lots avec péremption pour les articles suivis par lot (dont 2 qui périment sous 30 jours) ;
  - les pièces des OT de l'historique deviennent des sorties datées du début de l'OT, au CUMP du moment (traitement chronologique), et leur coût et celui de l'OT sont recalculés ; les OT approuvés ou planifiés réservent leurs pièces ;
  - quelques ajustements et un rebut motivé ; résumé « N magasins, M emplacements, K lignes de stock, valeur V TND, X mouvements sur 18 mois ».
- [ ] **Step 1: Écrire le test** — `test_seed_stock.py` : 3 magasins, un principal par site ; aucun solde négatif ; pour chaque ligne, solde = Σ des mouvements et CUMP = `average_cost_after` du dernier mouvement ; les pièces stockées des OT clôturés de l'historique ont des sorties pour leur quantité utilisée et leur coût vient des mouvements ; au moins 2 lots périment sous 30 jours ; les OT approuvés ou planifiés ont des réservations actives ; second appel sans doublon.
- [ ] **Step 2: Le voir échouer ; écrire `seed_stock` ; le voir passer.**
- [ ] **Step 3: Documentation** — E36 (les 6 points ci-dessus, justifiés) ; § 5.3 « Lots de la phase 2A » (le tableau ci-dessus) ; 02 § 13 tel que livré ; 03 (stock, mouvements, lots, valorisation, scan, pièces d'OT) ; 04 § 3.9 ; README (magasins, stock, mouvements, sortie depuis l'OT, étiquettes, scan ; commandes de mise à jour) ; CLAUDE.md : lot 8 exécuté.
- [ ] **Step 4: Vérification complète** — backend (pytest, ruff check + format --check, makemigrations --check, spectacular) ; frontend (test, lint, typecheck, prettier, build) ; pile : `migrate`, `seed_demo` deux fois, `docker compose restart backend worker beat`, et une page chargée par Vite (pas seulement l'API).
- [ ] **Step 5: Essai de bout en bout** (proxy Vite) : le magasinier fait une entrée, un transfert, un rebut motivé ; une sortie sans imputation est refusée (règle 7) ; un OT approuvé réserve ses pièces ; le technicien sort une pièce sur son OT (stock décrémenté, coût de l'OT au CUMP — règle 8) puis la retourne ; une sortie au-delà du disponible crée une rupture ; `/scan/` résout une étiquette d'emplacement et un lot ; PDF des étiquettes ; valorisation par magasin ; nettoyage listé dans le registre.

## Contrôles manuels (navigateur)

1. `magasinier@demo.gmao` : Stock (soldes, lots qui périment bientôt), « Entrée » d'un article suivi par lot (numéro et péremption demandés), « Transfert » vers l'atelier électrique, « Rebut » avec motif ; Magasins : générer des emplacements, imprimer leurs étiquettes.
2. `technicien@demo.gmao` : OT de PR-630 › Ressources : « Sortir » une pièce (le stock baisse, le coût de l'OT suit le CUMP), puis « Retour ».
3. `responsable@demo.gmao` : approuver un OT qui prévoit des pièces → elles apparaissent réservées dans le stock ; l'annuler → réservation libérée.
4. Fiche d'un article : onglet « Stock » (par magasin, lots, mouvements) ; Mouvements : journal filtré sur un OT.
