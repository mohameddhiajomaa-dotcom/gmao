# Lot 20.1 « Unités sérialisées, stock et pose » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task (exécution native, choix de l'utilisateur ; aucun commit).

**Goal:** Rendre réel le suivi « par n° de série » : unités sérialisées et leur journal, tous les chemins du stock, réception, inventaire, passage au suivi par n° de série, pose et dépose d'une unité (règle 5), usage par unité, scan, étiquettes et écrans.

**Architecture:** modèles `SerialUnit` et `SerialUnitEvent` dans `apps/inventory/models/serials.py`, lien `StockMovement.serial_units` (M2M) ; seul `apps/inventory/services/serials.py` change l'état d'une unité ; `apps/inventory/services/stock.py` reçoit `serial_numbers` (entrées) ou `serial_units` (sorties) et refuse un article sérialisé sans eux ; `MountingHistory.serial_unit` ; `work.services.components.replace_component` étendu ; API `apps/inventory/api/serials.py` ; front `features/serials/`.

**Tech Stack:** Django 5 + DRF, PostgreSQL 16, pytest + factory_boy ; React + TypeScript, TanStack Query, shadcn/ui, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-21-lot20-rotables-reparations-design.md` (invariant central ; choix 1 à 7, 11 à 13) ; conception `02-modele-de-donnees.md` § 12, 13, 19.

## Global Constraints

- Invariant : pour un article `tracking=SERIAL`, dans chaque magasin, `count(SerialUnit state=IN_STOCK, warehouse=W) == ItemStock.qty_on_hand` ; quantités entières ; un mouvement de quantité ±N porte N unités.
- `StockMovement` reste immuable ; les unités sont reliées dans la même transaction que sa création.
- Une unité ne change d'état que par `serials.transition` (qui écrit un `SerialUnitEvent`).
- N° de série : `strip().upper()`, unique par article (contrainte sur `Upper`), 1 à 60 caractères.
- i18n FR/EN ; aucun commit ; commandes backend : `docker compose run --rm -e RUN_MIGRATIONS=0 backend <commande>`.

## Review Focus

1. Un article sérialisé qui passe par **chaque** fonction de `stock.py` (entrée, sortie, retour, transfert, ajustement ±, rebut, retour fournisseur) : soit l'invariant tient après, soit refus explicite ; test paramétré `test_serial_invariant_every_movement`.
2. Le même n° saisi deux fois dans une même entrée, ou déjà connu pour l'article (sauf unité retournée au fournisseur) : refus sur le champ `serial_numbers`.
3. Le bouton « Sortir » d'un OT et la sortie hors OT sur un article sérialisé : refus avec le message qui renvoie vers « Remplacer un composant » ; rien n'est écrit.
4. Remplacement sur un composant dont la pose en cours n'a pas d'unité, destination « retour en stock » sans n° de série : refus ; avec n° : unité créée puis remise en stock, l'OT n'est pas crédité.
5. Changement de traçabilité d'un article avec du stock (vers ou depuis « par n° de série ») par la fiche : refus ; par « Passer au suivi par n° de série » : n° générés ou saisis, invariant vérifié.

---

### Task 1: Modèles, droits, migrations

**Files:**
- Create: `backend/apps/inventory/models/serials.py` ; Modify: `backend/apps/inventory/models/__init__.py`, `backend/apps/inventory/models/stock.py` (M2M), `backend/apps/assets/models/mounting.py`, `backend/apps/core/system_roles.py`
- Migrations : `inventory/00xx_lot20_serial_units.py`, `assets/00xx_lot20_mounting_serial.py`
- Test: `backend/apps/inventory/tests/test_serial_models.py`

**Interfaces — Produces:**
- `SerialState` (`IN_STOCK`, `MOUNTED`, `REMOVED`, `IN_REPAIR`, `MISSING`, `RETURNED`, `SCRAPPED`), `SerialCondition` (`NEW`, `REPAIRED`, `USED`), `SerialEventType` (`RECEIVED`, `CONVERTED`, `MOUNTED`, `REMOVED`, `RETURNED_TO_STOCK`, `TRANSFERRED`, `MISSING`, `FOUND`, `SCRAPPED`, `RETURNED_TO_SUPPLIER`, `SENT_TO_REPAIR`, `BACK_FROM_REPAIR`, `DECLARED`, `EDITED`).
- `SerialUnit(BaseModel)` : `item` FK, `serial_number`, `state`, `condition`, `warehouse` FK null, `supplier` FK `core.Company` null, `received_on`, `warranty_end`, `cumulative_usage`, `usage_since_repair` (Decimal 14,1, défaut 0), `usage_unit` (`HOURS`/`CYCLES`/vide), `notes` ; contraintes `uniq_serial_per_item` (`item`, `Upper(serial_number)`), CHECK `warehouse` non vide ⇔ `state=IN_STOCK` ; index `(item, state)`, `(warehouse, state)` ; permissions par défaut (view, change) + `convert_serial` (« Passer un article au suivi par n° de série »).
- `SerialUnitEvent` immuable (`save`/`delete` comme `StockMovement`) : `unit`, `event_type`, `at`, `by`, `from_state`, `to_state`, `warehouse`, `machine`, `component` (FK `assets.Asset` null), `work_order` (FK null), `movement` (FK `StockMovement` null), `comment` ; ordre `-at, -created_at`.
- `StockMovement.serial_units = ManyToManyField(SerialUnit, related_name="movements", blank=True)`.
- `MountingHistory.serial_unit` (FK null, PROTECT, `related_name="mountings"`), `removal_destination` (`STOCK`, `REPAIR`, `SCRAP`, vide), `usage_at_mount` (Decimal null) ; contrainte partielle `assets_mounting_unit_one_open` (`serial_unit`, `removed_at IS NULL`, `serial_unit IS NOT NULL`).
- Rôles : `view_serialunit` à qui a `view_itemstock` ; `change_serialunit` et `convert_serial` au magasinier et à l'administrateur.

- [ ] **Step 1:** tests `test_serial_number_unique_per_item_case_insensitive`, `test_warehouse_only_when_in_stock`, `test_event_is_immutable`, `test_one_open_mounting_per_unit` (IntegrityError attendue).
- [ ] **Step 2:** modèles, `makemigrations`, `migrate` ; droits dans `system_roles.py` (+ test existant des rôles mis à jour).
- [ ] **Step 3:** `pytest apps/inventory/tests/test_serial_models.py apps/core/tests` → PASS ; `makemigrations --check` propre.

### Task 2: Service des unités et chemins du stock

**Files:**
- Create: `backend/apps/inventory/services/serials.py` ; Modify: `backend/apps/inventory/services/stock.py`, `backend/apps/inventory/services/items.py`
- Test: `backend/apps/inventory/tests/test_serials.py`

**Interfaces — Produces (`serials`):**
- `normalize(numbers: list[str] | str) -> list[str]` (découpe sur virgules, points-virgules, retours à la ligne ; majuscules ; dédoublonnage refusé → `ValidationError({"serial_numbers": …})`).
- `transition(unit, to_state, event_type, *, user, at=None, warehouse=None, condition=None, machine=None, component=None, work_order=None, movement=None, comment="") -> SerialUnit` (seul écrivain de `state`/`warehouse`).
- `units_for_receipt(item, numbers, *, warehouse, user, at, supplier=None, condition=NEW) -> list[SerialUnit]` (nouvelle unité, ou unité `RETURNED` qui revient).
- `pick_in_stock(item, warehouse, units: list) -> list[SerialUnit]` (verrouillées, `IN_STOCK` dans ce magasin, de cet article ; sinon `ValidationError({"serial_units": …})`).
- `check_quantity(item, quantity) -> Decimal` (entier positif pour un article sérialisé).
- `convert_to_serial(item, *, user, numbers_by_warehouse: dict[warehouse_id, list[str]] | None) -> list[SerialUnit]` (n° manquants générés `<CODE>-R0001`… ; `item.tracking = SERIAL` ; événement `CONVERTED`).
- `is_serial(item) -> bool`.

**`stock.py` — nouvelles signatures (mots-clés, défaut `None`):** `receive(…, serial_numbers=None)` ; `issue(…, serial_units=None)` ; `return_to_stock(…, serial_units=None, condition=None)` ; `transfer(…, serial_units=None)` ; `adjust(…, serial_units=None, serial_numbers=None)` ; `scrap(…, serial_units=None)` ; `return_to_supplier(…, serial_units=None)`. `_record(…, units=None)` relie les unités au mouvement. Message de refus d'une sortie sans unités : `SERIAL_ISSUE = "Article suivi par n° de série : il sort du stock en étant posé sur un composant (« Remplacer un composant » dans l'OT)."`. Sortie : unités → `MOUNTED` par l'appelant (Task 4), donc `issue` ne fait que les relier et les sortir du magasin (état laissé à l'appelant via `transition`, dans la même transaction) ; `issue` refuse `serial_units` si `quantity` ≠ nombre d'unités.

**`items.update_item`:** changer `tracking` vers ou depuis `SERIAL` refusé si `ItemStock.qty_on_hand > 0` ou `qty_reserved > 0` sur un magasin, ou si une unité n'est pas `SCRAPPED`/`RETURNED` → `ValidationError({"tracking": ["Stock ou unités existants : utilisez « Passer au suivi par n° de série »."]})`.

- [ ] **Step 1:** tests : `test_serial_invariant_every_movement` (paramétré sur receive, transfer, adjust+, adjust−, scrap, return_to_supplier, return_to_stock d'une unité déposée ; après chaque appel, l'invariant tient sur tous les magasins) ; `test_issue_without_units_refused` ; `test_receive_requires_one_number_per_unit` ; `test_receive_duplicate_number_refused` ; `test_receive_returned_unit_comes_back` ; `test_fractional_quantity_refused` ; `test_adjust_negative_marks_missing_and_positive_finds_it` ; `test_tracking_change_refused_with_stock` ; `test_convert_generates_numbers` ; `test_lot_items_unchanged` (un article par lot passe toujours).
- [ ] **Step 2:** `serials.py` puis branchement dans `stock.py` (garde unique `_serial_guard(line, quantity, units)` appelée par chaque chemin sortant ; entrées par `units_for_receipt`).
- [ ] **Step 3:** `pytest apps/inventory` → PASS.

### Task 3: Appelants du stock (réception, non-conformités, inventaire, pièces d'OT)

**Files:**
- Modify: `backend/apps/purchasing/models/receipts.py` (`ReceiptLine.serial_numbers` JSON, liste), `backend/apps/purchasing/services/receipts.py`, `backend/apps/purchasing/services/nonconformities.py`, `backend/apps/inventory/models/counts.py` (`StockCountLine.counted_serials` JSON null), `backend/apps/inventory/services/counts.py`, `backend/apps/work/services/parts_stock.py` ; migrations purchasing et inventory.
- Test: `backend/apps/purchasing/tests/test_serial_receipts.py`, `backend/apps/inventory/tests/test_serial_counts.py`, `backend/apps/work/tests/test_parts_stock.py` (ajouts)

**Interfaces:**
- Réception : chaque ligne accepte `serial_numbers` (liste) ; `len == quantity_accepted` pour un article sérialisé ; erreurs sous `lines.{i}.serial_numbers` ; fournisseur du BC sur les unités.
- Non-conformité : `record_return(nc, …, serial_units=None)` ; dérogation (`_accept_refused`) : `serial_numbers` exigés pour un article sérialisé (paramètre de `close`).
- Inventaire : `counts.record(line, *, counted_qty=None, counted_serials=None, user)` — article sérialisé : `counted_serials` obligatoire, `counted_qty = len` ; `validate` : manquants → `adjust(−, serial_units)`, présents inconnus ou `MISSING` → `adjust(+, serial_numbers)`, n° d'une unité dans un autre état → `BusinessRuleError` `serial_conflict` listant n° et état.
- `parts_stock.issue_part(part, …, serial_units=None)` : article sérialisé sans unités → `SERIAL_ISSUE` ; `return_part` : article sérialisé → refus « Déposez l'unité avec « Remplacer un composant ». ».

- [ ] **Step 1:** tests `test_receipt_serial_numbers_create_units`, `test_receipt_wrong_count_refused`, `test_nc_return_picks_units`, `test_count_serial_missing_and_found`, `test_count_serial_conflict_blocks_validation`, `test_issue_part_serial_refused`, `test_return_part_serial_refused`.
- [ ] **Step 2:** implémentation ; **Step 3:** `pytest apps/purchasing apps/inventory apps/work/tests/test_parts_stock.py` → PASS.

### Task 4: Règle 5 sérialisée, unité montée, usage

**Files:**
- Modify: `backend/apps/work/services/components.py`, `backend/apps/assets/services/usage.py` ; Create: `backend/apps/assets/services/serial_mounting.py` (déclaration)
- Test: `backend/apps/work/tests/test_components.py` (ajouts), `backend/apps/assets/tests/test_serial_mounting.py`

**Interfaces:**
- `replace_component(work_order, *, user, component, removal_reason, item=None, warehouse=None, quantity=1, removal_comment="", serial_unit=None, removed_serial_number="", removed_unit_destination="", return_warehouse=None) -> MountingHistory`.
  - pièce posée sérialisée : `serial_unit` obligatoire (de l'article posé, `IN_STOCK` dans `warehouse`), quantité 1 ; sortie par `parts_stock.issue_part(part, …, serial_units=[unit])` ; unité → `MOUNTED` (événement `MOUNTED`, machine, composant, OT) ; `usage_unit` pris du composant s'il est vide.
  - pièce déposée : unité de la pose en cours, sinon `removed_serial_number` → unité créée (`DECLARED`, condition `USED`) si l'article déposé est sérialisé ; destination obligatoire si une unité existe ou est créée : `REPAIR` → `REMOVED` ; `STOCK` → `stock.return_to_stock(…, serial_units=[u], condition=USED)` au CUMP du magasin `return_warehouse` (défaut : magasin principal du site), **sans** `work_order_part` ; `SCRAP` → `SCRAPPED`. `STOCK`/`REPAIR` sans n° de série → `ValidationError({"removed_serial_number": …})`.
  - usage : `component.usage_since_install = unit.usage_since_repair` (0 si non sérialisé) ; `mounted.usage_at_mount` = cette valeur ; à la dépose `usage = usage_since_install − (usage_at_mount or 0)` ; contrôle immédiat du seuil (règle 19) par `usage.check_threshold(component, at)`.
- `serial_mounting.declare(component, *, user, serial_number, condition=USED, cumulative_usage=0, usage_since_repair=None) -> SerialUnit` : composant vivant dont la pièce de remplacement est sérialisée et sans unité montée ; crée l'unité `MOUNTED` ; pose en cours complétée (créée si absente, comme au lot 12.1).
- `usage.apply_delta` : ajoute aussi `delta` à `cumulative_usage` et `usage_since_repair` des unités montées (pose ouverte) sur les composants ciblés ; `usage.check_threshold(component, at)` extrait de la boucle actuelle.

- [ ] **Step 1:** tests `test_replace_with_serial_unit_mounts_it`, `test_replace_serial_requires_unit`, `test_removed_unit_to_repair`, `test_removed_unit_to_stock_no_credit_to_work_order` (coût des pièces de l'OT inchangé), `test_removed_unknown_unit_needs_number`, `test_used_unit_carries_its_usage` (règle 19 immédiate), `test_meter_reading_adds_usage_to_mounted_unit`, `test_declare_mounted_unit`.
- [ ] **Step 2:** implémentation ; **Step 3:** `pytest apps/work apps/assets` → PASS.

### Task 5: API

**Files:**
- Create: `backend/apps/inventory/api/serials.py` (+ `urls`) ; Modify: `backend/apps/inventory/api/stock.py`, `backend/apps/inventory/api/items.py`, `backend/apps/inventory/api/counts.py`, `backend/apps/inventory/api/scan.py`, `backend/apps/purchasing/api/…receipts`, `backend/apps/work/api/components.py`, `backend/apps/assets/api/assets.py`
- Test: `backend/apps/inventory/tests/test_serials_api.py`, ajouts aux tests d'API existants.

**Endpoints:**
- `GET /serial-units/` (filtres `item`, `state`, `warehouse`, `site`, `machine`, `search` ; champs : `id, serial_number, item{id,code,name}, state, state_display, condition, warehouse{id,code}, machine{id,code}, component{id,code}, cumulative_usage, usage_since_repair, usage_unit, warranty_end, received_on`) ; `GET/PATCH /serial-units/{id}/` (PATCH : `warranty_end`, `notes`, droit `change_serialunit`, événement `EDITED`) ; `GET /serial-units/{id}/events/` ; `GET /serial-units/{id}/mountings/` ; `POST /serial-units/labels/` `{units}` → PDF (`SN:<code article>:<n°>`).
- `POST /items/{id}/convert-to-serial/` `{numbers: {warehouse_id: [..]}}` (droit `convert_serial`) → `{units: n}`.
- Mouvements (`/stock-movements/receive|transfer|adjust|scrap|return/`) : `serial_numbers` (liste) et `serial_units` (ids). Pas de `serial_units` sur `/stock-movements/issue/` ni sur `/work-orders/{id}/parts/{pid}/issue/`.
- Réception d'un BC : `lines[].serial_numbers`. Inventaire : `POST …/lines/{id}/count/` `{counted_serials}` ; les lignes donnent `tracking`.
- `POST /work-orders/{id}/replace-component/` : `serial_unit`, `removed_serial_number`, `removed_unit_destination`, `return_warehouse` ; `GET …/replaceable-components/` : `tracking`, `mounted_unit{id,serial_number,usage_since_repair}`, `units_available`.
- `POST /assets/{id}/mounted-unit/` (droit de modifier la machine) ; l'arbre des composants donne `mounted_unit`.
- `/scan/` : `SN:…` et n° de série nu → `kind: "serial"` (droit `view_serialunit`).

- [ ] **Step 1:** tests d'API (droits : un technicien lit, ne modifie pas ; cloisonnement par site sur `/serial-units/` ; scan) ; **Step 2:** implémentation ; **Step 3:** `pytest` ciblé puis `spectacular --validate` sans avertissement.

### Task 6: Écrans

**Files:**
- Create: `frontend/src/features/serials/` (`api.ts`, `SerialNumbersInput.tsx`, `SerialUnitPicker.tsx`, `SerialUnitsTab.tsx`, `ConvertToSerialDialog.tsx`, `SerialUnitPage.tsx`, `labels.tsx`, `serials.test.tsx`) ; Modify: `features/items/ItemPage.tsx`, `features/stock/MovementDialogs.tsx`, `features/purchasing/ReceiptDialog.tsx`, `features/stock/CountSheetPage.tsx`, `features/work-orders/ReplaceComponentDialog.tsx`, arbre des composants (`features/assets/…`), `router.tsx`, scan (`ScanField` / page de résolution), `locales/fr|en`.

**Interfaces:**
- `SerialNumbersInput({value: string[], onChange, expected?: number})` : saisie, Entrée ou virgule ajoute, collage d'une liste, scan (`ScanField`) ; puces supprimables ; compteur « 2 / 3 ».
- `SerialUnitPicker({item, warehouse, value: string[], onChange, max?})` : unités en stock du magasin (cases à cocher + recherche + scan).
- Route `/stock/serial-units/:id` (fiche d'unité : en-tête, où elle est, garantie modifiable, usage, frise des événements, poses).

- [ ] **Step 1:** tests Vitest : saisie et collage de n°, compteur ; boîte « Transférer » d'un article sérialisé : choix des unités, quantité = nombre choisi ; assistant de remplacement : unité obligatoire, destination et n° de la pièce déposée ; onglet « Numéros de série » ; fiche d'unité (frise).
- [ ] **Step 2:** implémentation ; **Step 3:** `vitest run`, `tsc`, `eslint`, `prettier --check` → OK.

### Task 7: Jeu de démonstration, vérification, documentation (E74)

**Files:**
- Create: `backend/apps/inventory/seed_serials.py` (inscrit après `seed_phase2b` dans `apps/purchasing/apps.py`) ; Test: `backend/apps/inventory/tests/test_seed_serials.py`
- Modify: `docs/conception/00-synthese.md` (E74), `02-modele-de-donnees.md`, `03-api.md`, `04-ecrans.md`, registre.

- Jeu : 6 articles réparables vitaux utilisés comme pièce de remplacement de composants (moteurs ≥ 11 kW, réducteur planétaire, pompes à palettes et à pistons, variateur) → `convert_to_serial` (n° fabricant générés, déterministes) ; unités montées déclarées sur chaque composant concerné (usage cumulé = usage du composant + historique simulé) ; une entrée de 2 unités neuves ; un remplacement sur un OT en cours avec l'unité déposée « à réparer ». Rejouable : article déjà sérialisé → ignoré.

- [ ] **Step 1:** test `test_seed_serials_invariant_and_idempotent` ; **Step 2:** jeu ; **Step 3:** vérification complète : `ruff check`, `ruff format --check`, `makemigrations --check`, `spectacular --validate`, `pytest` complet, `seed_demo` ×2 sur la base de développement, front `tsc`, `eslint`, `prettier`, `build`, `vitest` ; **Step 4:** E74 et conception.
