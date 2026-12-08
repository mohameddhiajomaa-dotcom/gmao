# Phase 2A — Lot 10.1 : Suivi des commandes, réceptions et non-conformités — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Lot 9 validé le 2026-11-10 (« Plan 10 »). Choix du 2026-11-10 pour le lot 10 : **deux plans** (10.1 suivi et réceptions ; 10.2 qualité et classement des fournisseurs) ; **expéditions simples** (mode de transport, transporteur en texte, n° et lien de suivi, arrivée prévue, statut douane pour l'import, quantités par ligne ; réception pré-remplie depuis l'envoi).

**Goal:** Suivre chaque ligne de BC jusqu'à sa réception : accusé de réception et dates promises, reports motivés, relances automatiques par e-mail, expéditions annoncées ; réceptionner en totalité ou en partie avec contrôle de conformité (seule la quantité acceptée entre en stock, au CUMP converti en TND) ; non-conformités avec réclamation au fournisseur, retour et résolution ; retards visibles sur les OT en attente de pièces ; un **espace « Réceptions » pour le magasinier** (arrivées attendues, réception, réceptions faites) ; **coûts en dinars** partout où un prix est en devise.

> **Ajout de l'utilisateur (2026-11-10, après la première version du plan) :** « une partie pour le magasinier qui concerne la réception de commande + coût en dinars » → tâches 4, 6 et 8.

**Architecture:** Tout reste dans l'app `purchasing`. Le suivi est **par ligne de BC** (statut de suivi recalculé à chaque événement, journal `OrderFollowUp`). La réception appelle `inventory.services.stock.receive` (seul écrivain du stock) et lie chaque ligne de réception à son mouvement. Les relances sont une tâche Celery quotidienne, idempotente. Retard et risque se calculent à la lecture (non stockés).

**Tech Stack:** existant.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 11.6 (BC, suivi, relances automatiques, retards visibles sur les OT, réception totale ou partielle, CUMP, conformité, réclamation, retour fournisseur) ; conception : [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 14.2 et § 14.3, règle 22 ; [03-api](../../conception/03-api.md) § 14 ; [04-ecrans](../../conception/04-ecrans.md) § 3.10 ; [01-architecture](../../conception/01-architecture.md) § 3 (matrice : « BC, réceptions, non-conformités », « Suivi des commandes ») ; [00-synthese](../../conception/00-synthese.md) § 5.3.

## Global Constraints

- SPEC 11.6 : « Suivi : date promise et relances automatiques. Les retards de livraison sont visibles directement sur les OT en attente de pièces. » ; « Réception totale ou partielle, qui met à jour le stock et le CUMP. » ; « Contrôle de conformité à la réception. Une non-conformité génère une réclamation et un retour fournisseur. »
- Conception § 14.3 : « Accusé de réception : l'acheteur enregistre le n° de confirmation du fournisseur et la date promise de chaque ligne. La première date promise est conservée dans `initial_promised_on`. » ; « Report de date : changer `promised_on` exige un motif. Il incrémente `reschedule_count`, écrit un `OrderFollowUp` `DATE_CHANGED` (ancienne et nouvelle date) et notifie l'acheteur ainsi que les responsables des OT qui attendent la pièce. » ; « Ligne à risque : arrivée prévue (`expected_on`) postérieure à la date de besoin (DA ou début prévu de l'OT lié). »
- Relances (conception § 14.3) : « demande de confirmation si aucun accusé de réception 2 jours ouvrés après l'envoi ; rappel 3 jours avant la date promise ; relance le jour de la date promise, puis tous les 2 jours ouvrés tant que la ligne n'est pas reçue ; escalade au responsable de l'acheteur après 3 relances sans réponse. Chaque relance part par e-mail au contact du BC, avec l'acheteur en copie, et s'inscrit dans le journal (`is_automatic`). »
- Règle 22 : « Relances automatiques idempotentes (une seule par ligne et par jour). »
- Réception (conception § 14.2) : « seule la quantité acceptée entre en stock. Une quantité refusée crée une `NonConformity` (réclamation) ; un retour après coup crée un mouvement `RETURN_TO_SUPPLIER`. » CUMP : « (qté × CUMP + qté reçue × prix converti en devise de l'organisation) / (qté + qté reçue) ».
- Matrice : BC, réceptions, non-conformités — Acheteur Tout, Resp. maint. L, Méthodes L, Magasinier « Réceptions, non-conformités », Direction L ; Suivi des commandes — Acheteur Tout, Resp. maint. L, Méthodes L, Chef d'équipe L, Magasinier « L ; expéditions », Direction L.
- Quantités des lignes de DA et de BC en **unité de stock** (comme au lot 9) : pas de conversion par `purchase_factor` à la réception.
- Jours ouvrés : lundi à vendredi (week-end tunisien) ; pas de jours fériés avant les calendriers de la phase 2B.
- Montants en TND à 3 décimales, coûts unitaires à 4, taux à 6 ; dates à l'heure du site.
- **Coûts en dinars** (demande de l'utilisateur) : tout prix d'un BC en devise s'affiche aussi en TND au taux du BC (coût unitaire = prix × taux, valeur = quantité × coût unitaire) ; sans taux saisi, le coût TND est « — », jamais converti à un taux deviné.
- Conventions des lots précédents (services seuls à écrire, droits par site, ruff + format, `makemigrations --check`, spectacular sans avertissement, types `npm run api:types`, i18n FR/EN, jeu idempotent sans e-mail, `docker compose restart backend worker beat`, essai par une vraie page servie par Vite).

## Review Focus

- **Réception en double ou au-delà du reste** : deux réceptions simultanées du même BC ne dépassent pas la quantité commandée (verrou sur le BC) ; une quantité acceptée au-delà du reste à recevoir est refusée ; une réception dont une ligne échoue (lot manquant) n'écrit rien, ni stock ni quantité → tests tâche 4.
- **Coût en devise** : une ligne à 10,0000 EUR au taux 3,385 entre en stock à 33,8500 TND et le CUMP se recalcule avec ce coût ; une ligne en TND entre à son prix → tests tâche 4.
- **Relance envoyée deux fois ou un jour chômé** : la tâche lancée deux fois le même jour n'envoie qu'un e-mail par BC et une relance par ligne ; rien le samedi ni le dimanche ; rien pour un BC brouillon, annulé, clôturé ou reçu ; l'escalade ne part qu'une fois → tests tâche 2.
- **Ponctualité masquée par un report** : un report garde `initial_promised_on` ; un report sans motif est refusé ; une date promise antérieure à l'envoi est refusée → tests tâche 1.
- **Retour d'une quantité déjà en stock** : le retour sort la quantité au CUMP du magasin (mouvement `RETURN_TO_SUPPLIER`), la ligne redevient à recevoir et le BC repasse « reçu en partie » ; un retour sans stock suffisant est refusé ; annuler un BC déjà réceptionné est refusé → tests tâches 4 et 5.

## Hors périmètre de ce lot

- **Lot 10.2** : indicateurs de qualité par commande et par fournisseur (commandé, reçu, conforme, non conforme, livré à temps, taux), indicateurs de l'onglet « Suivi des commandes » (12 mois), poids AHP, classement des fournisseurs par article et classement global.
- **Lot 11** : DA automatiques, réapprovisionnement, sources uniques. **Lot 12** : widgets « commandes en retard », « arrivées attendues ».
- **Phase 3** : demandes de prix, numéros de série à la réception, réparations externes de rotables, interrogation automatique des transporteurs, transporteurs et transitaires choisis parmi les tiers.
- **Plus tard** : politique de relance propre à un fournisseur (`reminder_policy`) et écran des paramètres de relance ; frais de port répartis dans le CUMP ; factures fournisseurs.

## Écarts à la conception (consignés à la tâche 9, écart E38)

1. Suivi par ligne : `next_reminder_on` et `is_at_risk` ne sont pas stockés ; ils se calculent (comme le retard). Paramètres de relance de l'organisation dans `Organisation.settings["purchase_reminders"]` (valeurs par défaut dans le code, sans écran) ; pas de politique par fournisseur.
2. Expéditions simples : transporteur et transitaire en texte (pas de tiers `CARRIER` / `FORWARDER`) ; statut douane `NOT_REQUIRED` par défaut pour un fournisseur local, `PENDING` pour un fournisseur à l'import.
3. `PurchaseOrderLine.quantity_received` = quantité **acceptée** cumulée (celle qui solde la commande et entre en stock) ; reçu et refusé se lisent sur les lignes de réception. Une quantité refusée reste à livrer tant que le BC n'est pas clôturé.
4. Non-conformité : statuts `OPEN` → `CLAIMED` → `RETURNED` → `CLOSED` (le statut `RESOLVED` de la conception est fusionné dans `CLOSED`, qui porte la résolution) ; déclarée à la réception (quantité refusée, jamais entrée en stock) ou après coup (quantité en stock, retour par mouvement `RETURN_TO_SUPPLIER`).
5. Réception d'une ligne destinée à un OT (article non stocké ou hors catalogue) : pas de mouvement de stock ; la pièce d'OT liée prend le prix reçu en TND et le responsable de l'OT est notifié.
6. Route du report : `POST /purchase-orders/{id}/lines/{line_id}/reschedule/` (lignes imbriquées comme au lot 9) ; suivi d'un fournisseur : `/order-tracking/?supplier=` (pas de route `/companies/{id}/order-tracking/`).

## Structure des fichiers

```text
backend/apps/common/dates.py                  # jours ouvrés
backend/apps/purchasing/
├── models/{tracking,receipts}.py             # OrderFollowUp, Shipment(+Line) ; Receipt(+Line), NonConformity
├── services/{tracking,reminders,shipments,receipts,nonconformities}.py
├── selectors.py                              # lignes suivies : retard, risque, date de besoin, prochaine relance
├── api/{tracking,receipts,nonconformities}.py
├── templates/purchasing/{reminder,claim}_email.txt
├── seed_tracking.py
└── tests/{test_tracking,test_reminders,test_shipments,test_receipts,test_nonconformities,test_order_tracking,test_seed_tracking}.py
frontend/src/features/purchasing/
├── OrderTrackingSection.tsx · ShipmentsSection.tsx · ReceiptDialog.tsx · ReceiptsSection.tsx
├── OrderTrackingPage.tsx · NonConformitiesPage.tsx · NonConformityDialog.tsx
├── ReceptionsPage.tsx                        # espace du magasinier : à réceptionner, réceptions faites
└── purchasing-tracking.test.tsx · purchasing-receipts.test.tsx
```

---

### Task 1: Accusés de réception, dates promises, reports et journal de suivi

**Files:**
- Create: `backend/apps/purchasing/models/tracking.py`, `services/tracking.py`, `selectors.py`, `api/tracking.py`, `tests/test_tracking.py`, migration
- Modify: `models/orders.py`, `services/orders.py` (`send`, `cancel`), `api/orders.py`, `apps.py` (audit), `backend/config/api_v1.py`, `backend/config/settings/base.py` (`ENUM_NAME_OVERRIDES`), `backend/schema.yml`

**Interfaces:**
- Produces:
  - `PurchaseOrder` + `supplier_order_ref` (60, vide), `confirmed_at` ; `PurchaseOrderLine` + `initial_promised_on`, `promised_on`, `expected_on`, `reschedule_count` (0), `tracking_status` (`LineTracking` : `AWAITING_CONFIRMATION`, `CONFIRMED`, `SHIPPED`, `AT_CUSTOMS`, `PARTIALLY_RECEIVED`, `RECEIVED`, `CANCELLED` ; vide en brouillon), `reminder_count` (0, relances sans réponse), `last_reminder_at`.
  - `OrderFollowUp(BaseModel)` : `purchase_order`, `line` (null = tout le BC), `event_type` (`SENT`, `CONFIRMATION_REQUESTED`, `CONFIRMED`, `REMINDER`, `DATE_CHANGED`, `SHIPPED`, `CUSTOMS_UPDATE`, `DELIVERED`, `ESCALATED`, `NOTE`), `channel` (`EMAIL`, `PHONE`, `VISIT`, `OTHER`, vide), `is_automatic`, `contact` (FK `core.CompanyContact`, null), `old_date`, `new_date`, `comment`, `author`, `occurred_at` ; ordre `-occurred_at`.
  - `services.tracking` : `log(order, event_type, *, user=None, line=None, automatic=False, channel="", contact=None, old_date=None, new_date=None, comment="", at=None) -> OrderFollowUp` ; `refresh_line(line) -> None` (statut de suivi : BC annulé → `CANCELLED` ; accepté ≥ commandé → `RECEIVED` ; expédition active → `AT_CUSTOMS` ou `SHIPPED` ; accepté > 0 → `PARTIALLY_RECEIVED` ; date promise → `CONFIRMED` ; sinon `AWAITING_CONFIRMATION` ; `expected_on` = plus tôt des arrivées prévues des expéditions actives, sinon `promised_on`) ; `confirm(order, *, user, supplier_order_ref, lines: list[tuple[PurchaseOrderLine, date]]) -> PurchaseOrder` ; `reschedule(line, *, user, new_date, reason) -> PurchaseOrderLine` ; `add_note(order, *, user, event_type, channel, comment, line=None, contact=None) -> OrderFollowUp` (seulement `NOTE` ou `REMINDER` manuel).
  - `orders.send` écrit `SENT` et met les lignes à `AWAITING_CONFIRMATION` ; `orders.cancel` met les lignes à `CANCELLED`.
  - `selectors.tracked_lines(queryset, *, today) ` annote chaque ligne : `needed_on` (date souhaitée de la ligne, sinon `needed_by` de la DA, sinon début prévu de l'OT lié), `late_days` (non reçue : aujourd'hui − `promised_on` si > 0 ; sinon 0), `is_at_risk` (`expected_on` > `needed_on`, non reçue).
  - API : `POST /purchase-orders/{id}/confirm/` `{supplier_order_ref, lines: [{id, promised_on}]}` ; `POST /purchase-orders/{id}/lines/{line_id}/reschedule/` `{new_promised_on, reason}` ; `GET · POST /purchase-orders/{id}/follow-ups/` ; lignes du BC enrichies (`tracking_status`, dates, `reschedule_count`, `late_days`, `is_at_risk`, `needed_on`).
  - Droits : lecture = `view_purchaseorder` ; confirmer, reporter, noter = `change_purchaseorder` sur le site du BC.

- [ ] **Step 1: Écrire les tests** — `test_tracking.py` :
  - `test_sending_logs_the_order_and_awaits_confirmation` : après `send`, un `SENT` et toutes les lignes `AWAITING_CONFIRMATION`.
  - `test_confirming_keeps_the_first_promise` : `confirm` avec `AR-55821` et une date par ligne → BC `CONFIRMED`, `confirmed_at`, `initial_promised_on == promised_on`, journal `CONFIRMED`.
  - `test_a_partial_confirmation_leaves_the_order_sent` : une ligne sur deux datée → BC `SENT`, l'autre ligne `AWAITING_CONFIRMATION`.
  - `test_a_promise_before_sending_is_refused` (400, `promised_on`).
  - `test_confirming_a_draft_or_cancelled_order_is_refused`.
  - `test_rule_22_reschedule_needs_a_reason` (400) ; `test_rule_22_reschedule_keeps_the_initial_promise` : `promised_on` change, `initial_promised_on` non, `reschedule_count == 1`, `DATE_CHANGED` avec l'ancienne et la nouvelle date, `reminder_count` remis à 0.
  - `test_rule_22_reschedule_notifies_buyer_and_work_order_lead` : l'acheteur et l'utilisateur du responsable de l'OT lié (pièce de la DA) reçoivent `PO_LATE`.
  - `test_reconfirming_a_promised_line_is_refused` (il faut reporter : code `already_promised`).
  - `test_late_days_and_risk` : promise il y a 3 jours, non reçue → `late_days == 3` ; arrivée prévue après la date souhaitée → `is_at_risk`.
  - `test_storekeeper_reads_but_does_not_confirm` (200 / 403) ; `test_buyer_adds_a_phone_note` (201, `channel=PHONE`, non automatique) ; `test_only_notes_and_manual_reminders_can_be_added` (400 pour `CONFIRMED`).
- [ ] **Step 2: Les voir échouer** (champs et routes absents).
- [ ] **Step 3: Écrire modèles, migration, services, sélecteur, vues ; brancher `send` et `cancel` ; noms d'énumérations (`LineTrackingStatusEnum`, `FollowUpEventEnum`, `FollowUpChannelEnum`) ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `makemigrations --check` ; spectacular.**

---

### Task 2: Relances automatiques

**Files:**
- Create: `backend/apps/common/dates.py`, `backend/apps/purchasing/services/reminders.py`, `templates/purchasing/reminder_email.txt`, `tests/test_reminders.py`, `backend/apps/common/tests/test_dates.py`
- Modify: `backend/apps/purchasing/tasks.py`, `backend/config/settings/base.py` (beat), `api/tracking.py` (`remind/`), `selectors.py` (`next_reminder_on`)

**Interfaces:**
- Consumes: `services.tracking.log`, champs de suivi (tâche 1), `orders.recipients(order)`, `apps.core.rbac.users_with_perm`, `notify`.
- Produces:
  - `apps.common.dates` : `is_business_day(day) -> bool` (lundi à vendredi), `add_business_days(day, n) -> date`, `business_days_between(start, end) -> int` (jours ouvrés après `start` jusqu'à `end` inclus).
  - `services.reminders` : `DEFAULT_POLICY = {"enabled": True, "confirmation_after": 2, "before_due": 3, "repeat_every": 2, "escalate_after": 3}` ; `policy(organisation) -> dict` (fusion avec `settings["purchase_reminders"]`) ; `due_kind(line, today) -> str | None` (`CONFIRMATION_REQUESTED` : sans date promise, ≥ 2 jours ouvrés depuis l'envoi ou la dernière relance ; `REMINDER` : 3 jours calendaires avant la date promise, le jour même, puis tous les 2 jours ouvrés depuis la dernière relance tant que la ligne n'est pas reçue) ; `next_reminder_on(line, today) -> date | None` ; `send_due_reminders(today=None) -> int` (BC envoyés, confirmés ou reçus en partie ; un seul e-mail par BC et par jour regroupant ses lignes dues ; chaque ligne : `REMINDER` ou `CONFIRMATION_REQUESTED` automatique, `reminder_count += 1`, `last_reminder_at` ; ligne déjà relancée aujourd'hui : rien ; rien un jour non ouvré) ; escalade : quand `reminder_count` atteint `escalate_after`, un `ESCALATED` et une notification `PO_LATE` au responsable de l'acheteur (utilisateur du `manager` de sa fiche personnel), à défaut aux détenteurs de `work.approve_workorder` sur le site ; une seule fois tant que le compteur n'est pas remis à zéro (confirmation, report, expédition, réception) ; `remind_now(order, *, user, comment="") -> int` (e-mail immédiat pour toutes les lignes ouvertes, `REMINDER` manuel, canal `EMAIL`).
  - Tâche `purchasing.send_order_reminders` (beat tous les jours à 08:00) ; envoi `EmailMessage` au contact du BC, copie à l'acheteur, corps listant code, ligne, quantité restante, date promise.
  - API `POST /purchase-orders/{id}/remind/` `{comment?}` (`change_purchaseorder`) ; lignes enrichies de `next_reminder_on`.

- [ ] **Step 1: Écrire les tests** — `test_dates.py` : vendredi + 1 jour ouvré = lundi ; `business_days_between(vendredi, mardi) == 2`. `test_reminders.py` (dates figées, `mailoutbox`) :
  - `test_confirmation_is_requested_two_business_days_after_sending` : envoyé jeudi → rien vendredi, demande lundi.
  - `test_reminder_three_days_before_the_promise`, `test_reminder_on_the_promised_day_then_every_two_business_days`.
  - `test_rule_22_running_twice_the_same_day_sends_once` : un e-mail, une relance par ligne.
  - `test_one_email_per_order_groups_its_lines`.
  - `test_nothing_on_saturday`, `test_nothing_for_draft_cancelled_closed_or_received_orders`, `test_nothing_when_disabled_in_the_organisation_settings`.
  - `test_escalation_after_three_reminders_once` : 3ᵉ relance → `ESCALATED` et notification au responsable ; 4ᵉ : pas de seconde escalade.
  - `test_confirmation_resets_the_reminder_count`.
  - `test_remind_now_sends_and_logs_a_manual_reminder` (201, `is_automatic=False`) ; `test_storekeeper_cannot_remind` (403).
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire `dates.py`, le service, le gabarit, la tâche, le beat, l'action.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; spectacular.**

---

### Task 3: Expéditions

**Files:**
- Create: `backend/apps/purchasing/services/shipments.py`, `tests/test_shipments.py`
- Modify: `models/tracking.py` (+ `Shipment`, `ShipmentLine`, migration), `api/tracking.py`, `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/config/settings/base.py` (énumérations)

**Interfaces:**
- Consumes: `tracking.log`, `tracking.refresh_line` (tâche 1).
- Produces:
  - `Shipment(BaseModel)` : `purchase_order`, `supplier_shipment_ref`, `shipped_on`, `transport_mode` (`ROAD`, `SEA`, `AIR`, `EXPRESS`, `SUPPLIER_DELIVERY`), `carrier_name`, `tracking_number`, `tracking_url`, `forwarder_name`, `customs_status` (`NOT_REQUIRED`, `PENDING`, `CLEARED`, `HELD`), `customs_ref`, `eta`, `arrived_on`, `status` (`ANNOUNCED`, `IN_TRANSIT`, `AT_CUSTOMS`, `DELIVERED`, `CANCELLED`) ; `ShipmentLine` : `shipment`, `purchase_order_line`, `quantity` (> 0).
  - `services.shipments` : `announce(order, *, user, lines: list[tuple[PurchaseOrderLine, Decimal]], **fields) -> Shipment` (BC envoyé, confirmé ou reçu en partie ; quantité ≤ reste à recevoir − quantités des autres expéditions actives ; douane par défaut `PENDING` si `supplier.is_import`, sinon `NOT_REQUIRED` ; journal `SHIPPED` ; lignes rafraîchies ; `reminder_count` remis à 0) ; `update(shipment, *, user, **fields) -> Shipment` (changement de `customs_status` → `CUSTOMS_UPDATE` ; `HELD` → notification `PO_LATE` à l'acheteur ; `AT_CUSTOMS` ⇒ lignes `AT_CUSTOMS`) ; `cancel(shipment, *, user) -> Shipment`.
  - API `GET · POST /purchase-orders/{id}/shipments/`, `PATCH /purchase-orders/{id}/shipments/{shipment_id}/`, `POST …/{shipment_id}/cancel/`.
  - Droits : `add_shipment`, `change_shipment` à l'acheteur et au magasinier ; `view_shipment` dans `PURCHASING_READ`.

- [ ] **Step 1: Écrire les tests** — `test_shipments.py` : `test_announcing_ships_the_lines` (lignes `SHIPPED`, `expected_on = eta`, journal `SHIPPED`) ; `test_an_import_supplier_starts_customs_pending` ; `test_more_than_the_remaining_quantity_is_refused` (y compris avec une autre expédition active) ; `test_lines_at_customs` ; `test_held_customs_notifies_the_buyer` ; `test_cancelling_a_shipment_restores_the_promise` (`expected_on` revient à `promised_on`, statut `CONFIRMED`) ; `test_storekeeper_announces_a_shipment` (201) ; `test_shipment_on_a_draft_order_is_refused`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire modèles, migration, service, vues, droits ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `makemigrations --check` ; spectacular.**

---

### Task 4: Réceptions et entrée en stock

**Files:**
- Create: `backend/apps/purchasing/models/receipts.py`, `services/receipts.py`, `api/receipts.py`, `tests/test_receipts.py`, migration
- Modify: `services/orders.py` (`cancel` refuse un BC réceptionné ; `close` accepte un BC reçu ou reçu en partie), `services/on_order.py` (rafraîchi après réception), `backend/apps/core/system_roles.py`, `backend/apps/core/models/notifications.py` (`EventType.PART_RECEIVED` « Pièce reçue » ; migration `core`), `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: `inventory.services.stock.receive(item, warehouse, quantity, unit_cost, *, user, lot_number, expires_on, performed_at, comment)`, `next_code(org, ObjectType.RCPT, site=)` (`REC-AAAA-NNNNN`), `tracking.log` / `refresh_line`, `on_order.refresh_order`, `Shipment` (tâche 3).
- Produces:
  - `Receipt(BaseModel)` : `purchase_order`, `shipment` (null), `code`, `received_at`, `received_by`, `delivery_note_ref`, `comment`. `ReceiptLine(BaseModel)` : `receipt`, `purchase_order_line`, `quantity_received`, `quantity_accepted`, `quantity_rejected` (= reçu − accepté, contrainte), `unit_cost` (TND, 4 décimales), `lot_number`, `expires_on`, `stock_movement` (OneToOne `inventory.StockMovement`, null, `related_name="receipt_line"`).
  - `services.receipts.receive(order, *, user, lines: list[dict], delivery_note_ref="", shipment=None, received_at=None, comment="") -> Receipt` — atomique (tout ou rien), BC verrouillé ; chaque `dict` : `line`, `quantity_received` (> 0), `quantity_accepted` (0 ≤ accepté ≤ reçu et ≤ reste à recevoir), `nc_type` et `nc_description` (obligatoires si refus), `lot_number`, `expires_on`. Coût unitaire TND = prix × taux (1 en TND), arrondi à 4 décimales. Ligne vers un magasin : `stock.receive` de la quantité acceptée, mouvement lié. Ligne vers un OT : pas de mouvement ; la pièce d'OT liée (par la ligne de DA) prend ce coût, notification `PART_RECEIVED` au responsable de l'OT. Ensuite : `quantity_received += accepté`, non-conformité ouverte pour chaque refus (tâche 5 : `nonconformities.open_at_receipt`), statut du BC (`RECEIVED` si toutes les lignes sont soldées, sinon `PARTIALLY_RECEIVED`), lignes rafraîchies (`reminder_count` à 0), journal `DELIVERED`, expédition `DELIVERED` avec `arrived_on`, quantités en commande.
  - API `GET · POST /purchase-orders/{id}/receipts/` (`POST` : `{delivery_note_ref, shipment?, received_at?, comment?, lines: [{line, quantity_received, quantity_accepted, nc_type?, nc_description?, lot_number?, expires_on?}]}`) ; lignes du BC enrichies de `quantity_rejected` (somme des refus).
  - **Toutes les réceptions** (espace du magasinier) : `GET /receipts/` (réceptions des sites de l'utilisateur, plus récentes d'abord ; filtres `site`, `supplier`, `purchase_order`, `from`, `to`, `search` sur le code et le bon de livraison ; `{id, code, received_at, received_by_name, purchase_order, order_code, supplier_name, site_code, delivery_note_ref, lines_count, rejected_lines, value_tnd}`) et `GET /receipts/{id}/` (lignes : article, désignation, reçu, accepté, refusé, lot, `unit_cost` TND, `value_tnd` = accepté × coût, magasin, non-conformité liée).
  - **Coûts en dinars** : ligne de BC `unit_cost_tnd` (prix × taux, 4 décimales ; `null` en devise sans taux) et `amount_tnd` ; BC `total_excl_tax_tnd` et `total_incl_tax_tnd` (`null` sans taux) ; réception `value_tnd`.
  - Droits : `add_receipt` à l'acheteur et au magasinier ; `view_receipt` dans `PURCHASING_READ`.

- [ ] **Step 1: Écrire les tests** — `test_receipts.py` :
  - `test_a_full_receipt_enters_stock_and_closes_the_lines` : stock +10, mouvement lié, BC `RECEIVED`, lignes `RECEIVED`, quantité en commande 0.
  - `test_a_partial_receipt` : BC `PARTIALLY_RECEIVED`, reste 4, en commande 4.
  - `test_cump_uses_the_converted_price` : stock 10 à 30,0000 TND, réception de 10 à 10,0000 EUR au taux 3,385 → mouvement à 33,8500, CUMP 31,9250.
  - `test_only_the_accepted_quantity_enters_stock` : reçu 10, accepté 8 → stock +8, `quantity_rejected == 2`, reste 2.
  - `test_a_refusal_needs_a_reason` (400 `nc_type`).
  - `test_accepting_more_than_the_remaining_is_refused` ; `test_two_receipts_never_exceed_the_order` (seconde réception au-delà du reste refusée).
  - `test_receipt_is_all_or_nothing` : ligne 2 d'un article suivi par lot sans n° de lot → 400, aucun mouvement, quantités inchangées, aucun code consommé visible (pas de `Receipt`).
  - `test_a_line_for_a_work_order_costs_the_part` : pas de mouvement ; pièce d'OT au coût TND ; notification `PART_RECEIVED`.
  - `test_receipt_from_a_shipment_delivers_it`.
  - `test_cancelling_a_received_order_is_refused` (code `received`) ; `test_closing_a_partially_received_order_frees_on_order`.
  - `test_storekeeper_receives` (201) ; `test_a_technician_cannot_receive` (403) ; `test_receipt_on_a_draft_order_is_refused`.
  - `test_order_lines_show_cost_in_dinars` : 10,0000 EUR au taux 3,385 → `unit_cost_tnd` 33,8500, total TND du BC ; BC en EUR sans taux → `null`.
  - `test_receipts_list_shows_value_in_dinars` : 8 acceptés à 33,8500 → `value_tnd` 270,800 ; filtres `supplier` et `from` ; réception d'un autre site absente.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire modèles, migration, service, vues, droits, événement ; schéma.** (L'appel à `open_at_receipt` est posé à la tâche 5 ; ici le refus est seulement enregistré sur la ligne de réception.)
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `makemigrations --check` ; spectacular.**

---

### Task 5: Non-conformités, réclamations et retours

**Files:**
- Create: `backend/apps/purchasing/services/nonconformities.py`, `api/nonconformities.py`, `templates/purchasing/claim_email.txt`, `tests/test_nonconformities.py`
- Modify: `models/receipts.py` (+ `NonConformity`, migration), `services/receipts.py` (ouvre la non-conformité), `tasks.py` (`purchasing.send_claim`), `backend/apps/inventory/models/stock.py` (`MovementType.RETURN_TO_SUPPLIER` « Retour fournisseur », migration `inventory`), `backend/apps/inventory/services/stock.py` (+ `return_to_supplier`), `backend/apps/core/models/numbering.py` (`ObjectType.NC`), `backend/apps/core/services/reference_data.py` (`NC-{YYYY}-{SEQ:5}`, annuel), `backend/apps/core/models/notifications.py` (`EventType.NONCONFORMITY` « Non-conformité à la réception »), `apps.py` (audit, `targets.register` pour les photos), `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`

**Interfaces:**
- Consumes: `ReceiptLine` (tâche 4), `orders.recipients`, `stock.line_for`, `on_order.refresh_order`, `tracking.refresh_line`.
- Produces:
  - `NonConformity(BaseModel)` : `organisation`, `site`, `code` (`NC-AAAA-NNNNN`), `receipt_line`, `purchase_order`, `supplier`, `item` (null), `nc_type` (`QUANTITY`, `QUALITY`, `WRONG_ITEM`, `DAMAGED`, `DOCUMENTATION`), `quantity` (> 0), `description`, `in_stock` (déclarée après coup), `status` (`OPEN`, `CLAIMED`, `RETURNED`, `CLOSED`), `claimed_at`, `returned_at`, `return_ref`, `return_movement` (FK mouvement, null), `resolution` (`CREDIT_NOTE`, `REPLACEMENT`, `ACCEPTED_WITH_DEROGATION`, vide), `resolution_comment`, `closed_at`, `closed_by`.
  - `stock.return_to_supplier(item, warehouse, quantity, *, user, lot=None, comment="", performed_at=None) -> StockMovement` (sortie au CUMP, refus si stock insuffisant, lot de la réception pour un article suivi par lot).
  - `services.nonconformities` : `open_at_receipt(receipt_line, *, nc_type, description, user)` (quantité = refusée ; notification `NONCONFORMITY` à l'acheteur) ; `declare(receipt_line, *, nc_type, quantity, description, user)` (après coup : quantité ≤ acceptée − déjà déclarée après coup sur la ligne ; `in_stock=True`) ; `claim(nc, *, user)` (`OPEN` → `CLAIMED`, e-mail au fournisseur après validation, copie à l'acheteur, journal `NOTE` sur le BC) ; `record_return(nc, *, user, return_ref="", returned_on=None)` (`OPEN` ou `CLAIMED` → `RETURNED` ; en stock : mouvement `RETURN_TO_SUPPLIER`, `quantity_received −= quantité`, BC repassé `PARTIALLY_RECEIVED`, lignes et quantités en commande rafraîchies) ; `close(nc, *, user, resolution, comment="")` (résolution obligatoire ; `ACCEPTED_WITH_DEROGATION` refusée après un retour ; dérogation sur une quantité refusée à la réception : elle entre en stock au coût de la ligne de réception, dans la limite du reste à recevoir).
  - API `/non-conformities/` (liste, détail, filtres `status`, `supplier`, `site`, `purchase_order`, `nc_type` ; `POST` = déclaration après coup `{receipt_line, nc_type, quantity, description}`), actions `claim/`, `return/` `{return_ref?, returned_on?}`, `close/` `{resolution, comment?}`, `history/` ; pièces jointes `purchasing.nonconformity:<id>`.
  - Droits : `view_nonconformity` dans `PURCHASING_READ` ; `add_nonconformity`, `change_nonconformity` à l'acheteur et au magasinier.

- [ ] **Step 1: Écrire les tests** — `test_nonconformities.py` :
  - `test_a_refusal_opens_a_nonconformity` (code `NC-…`, quantité 2, `OPEN`, notification à l'acheteur).
  - `test_claim_emails_the_supplier_after_commit` (`django_capture_on_commit_callbacks`, un e-mail, copie à l'acheteur, statut `CLAIMED`).
  - `test_returning_a_refused_quantity_moves_no_stock`.
  - `test_declaring_after_receipt_then_returning_takes_stock_out` : stock −3 au CUMP (mouvement `RETURN_TO_SUPPLIER`), reste à recevoir +3, BC `PARTIALLY_RECEIVED`, en commande +3.
  - `test_a_return_without_enough_stock_is_refused` ; `test_declaring_more_than_accepted_is_refused`.
  - `test_closing_needs_a_resolution` ; `test_derogation_after_a_return_is_refused` ; `test_derogation_on_a_refused_quantity_enters_stock`.
  - `test_storekeeper_declares_and_claims` (201 / 200) ; `test_maintenance_manager_reads_only` (403 sur `claim/`) ; `test_photos_attach_to_a_nonconformity`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire modèle, migrations (`purchasing`, `inventory`, `core`), services, tâche, vues, droits ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `makemigrations --check` ; spectacular.**

---

### Task 6: Suivi de tous les fournisseurs et retards sur les OT

**Files:**
- Create: `backend/apps/purchasing/tests/test_order_tracking.py`
- Modify: `selectors.py`, `api/tracking.py` (`OrderTrackingViewSet`), `backend/apps/work/api/resources.py` (champ `supply` de la pièce), `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: `selectors.tracked_lines` (tâches 1 et 2).
- Produces:
  - `GET /order-tracking/` : lignes des BC envoyés, confirmés ou reçus en partie, non soldées, des sites de l'utilisateur ; champs `{id, order_id, order_code, supplier, supplier_name, buyer_name, site_code, item_code, description, warehouse_code, quantity_ordered, quantity_received, remaining, unit_price, currency, unit_cost_tnd, requested_on, needed_on, initial_promised_on, promised_on, expected_on, shipment_status, tracking_status, late_days, is_at_risk, reschedule_count, reminder_count, next_reminder_on, work_orders: [{id, code}]}` ; filtres `supplier`, `buyer`, `site`, `warehouse`, `tracking_status`, `late=true`, `at_risk=true`, `expected_before` (date : arrivées attendues jusqu'à ce jour, retards compris — liste « À réceptionner » du magasinier) ; ordre : à risque puis en retard (retard décroissant), puis arrivée prévue.
  - `WorkOrderPartSerializer.supply` : `null` ou `{order_id, order_code, tracking_status, promised_on, expected_on, late_days}` de la ligne de BC qui sert la pièce (pièce → ligne de DA → ligne de BC).

- [ ] **Step 1: Écrire les tests** — `test_order_tracking.py` : `test_late_and_at_risk_lines_come_first` ; `test_filters_late_and_supplier` ; `test_received_and_cancelled_lines_are_hidden` ; `test_other_sites_are_hidden` ; `test_a_work_order_part_shows_its_order_delay` (`supply.late_days == 5` sur la pièce de l'OT en attente de pièces) ; `test_team_leader_sees_supply_on_the_work_order` (lecture de l'OT suffit) ; `test_expected_before_lists_what_the_storekeeper_awaits` (arrivée prévue dans 3 jours et ligne en retard présentes avec `expected_before` = J+7 ; arrivée dans 20 jours absente) ; `test_storekeeper_reads_tracking_with_cost_in_dinars`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire la vue et le champ ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; spectacular.**

---

### Task 7: Écrans du suivi (BC, tous fournisseurs, fiche fournisseur, OT)

**Files:**
- Create: `frontend/src/features/purchasing/OrderTrackingSection.tsx`, `ShipmentsSection.tsx`, `OrderTrackingPage.tsx`, `purchasing-tracking.test.tsx`
- Modify: `frontend/src/features/purchasing/{api.ts,labels.tsx,PurchaseOrderPage.tsx}`, `frontend/src/features/companies/CompanyPage.tsx` (onglet « Suivi des commandes »), `frontend/src/features/work-orders/{ResourcesTab,WorkOrderPage}.tsx` (colonne « Approvisionnement », bandeau), `frontend/src/router.tsx`, `frontend/src/components/layout/Sidebar.tsx` (« Suivi des commandes »), `frontend/src/test/fixtures.ts`, locales FR/EN, `frontend/src/api/schema.ts`

**Interfaces:**
- Consumes: API des tâches 1, 2, 3 et 6.
- Produces:
  - Fiche BC : bandeau « AR » (n° du fournisseur, confirmé le) ; bouton « Accusé de réception » (dialogue : n°, date promise par ligne) ; colonnes des lignes : promise, arrivée prévue, statut de suivi (badge), « En retard de N j » (rouge), « À risque » (ambre), bouton « Reporter » (dialogue : nouvelle date, motif obligatoire) ; « Relancer maintenant » (confirmation, commentaire) ; **journal de suivi** (frise : événement, automatique ou non, canal, contact, ancienne et nouvelle date, commentaire, auteur) avec « Noter un échange » ; section **Expéditions** (« Annoncer une expédition » : référence, date, mode, transporteur, n° et lien de suivi, transitaire, douane, arrivée prévue, quantités par ligne pré-remplies au reste ; « Mettre à jour » : statut, douane, arrivée ; « Annuler » ; lien de suivi ouvert dans un nouvel onglet).
  - Page `/purchasing/tracking` « Suivi des commandes » (filtres fournisseur, acheteur, statut de suivi, « En retard », « À risque » ; lignes triées comme l'API ; lien vers le BC et les OT) ; le même tableau dans l'onglet « Suivi des commandes » de la fiche tiers (filtré sur le fournisseur).
  - OT : colonne « Approvisionnement » de l'onglet Ressources (code du BC, date promise ou arrivée prévue, « retard N j ») ; sur un OT `WAITING_PARTS`, un bandeau liste les pièces attendues et leur retard.
- [ ] **Step 1: Écrire les tests** — `purchasing-tracking.test.tsx` (MSW) : l'accusé de réception envoie le n° et les dates ; le report sans motif ne part pas ; le journal affiche « Report » avec les deux dates ; le suivi filtre « En retard » ; l'OT en attente de pièces montre « retard 5 j » ; le magasinier ne voit pas « Accusé de réception » mais voit « Annoncer une expédition ».
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire écrans, routes, menu, traductions ; `npm run api:types`.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `format:check`, `build`.**

---

### Task 8: Espace « Réceptions » du magasinier, réception et non-conformités

**Files:**
- Create: `frontend/src/features/purchasing/ReceiptDialog.tsx`, `ReceiptsSection.tsx`, `ReceptionsPage.tsx`, `NonConformitiesPage.tsx`, `NonConformityDialog.tsx`, `purchasing-receipts.test.tsx`
- Modify: `PurchaseOrderPage.tsx` (coûts TND), `api.ts`, `labels.tsx`, `frontend/src/router.tsx` (`/stock/receptions`, `/purchasing/non-conformities`), `Sidebar.tsx` (« Réceptions » dans la section principale juste après « Stock », droit `purchasing.view_receipt` ; « Non-conformités » dans « Achats »), libellé du mouvement « Retour fournisseur » (pages Stock), `fixtures.ts` (magasinier), locales, `schema.ts`

**Interfaces:**
- Consumes: API des tâches 4, 5 et 6.
- Produces:
  - **Page `/stock/receptions` « Réceptions »** (espace du magasinier ; aussi pour l'acheteur) :
    - onglet **« À réceptionner »** : lignes de `/order-tracking/` regroupées par BC (code, fournisseur, magasin de destination, arrivée prévue, expédition et douane, badges « En retard de N j » et « À risque »), filtres site, magasin, fournisseur, « Attendues jusqu'au » (aujourd'hui + 7 jours par défaut) ; bouton « Réceptionner » par BC (ouvre le dialogue de réception) ; coût unitaire en TND sur chaque ligne ;
    - onglet **« Réceptions faites »** : code, date, BC, fournisseur, par qui, bon de livraison, lignes refusées, **valeur TND** ; filtres période, fournisseur, recherche ; un clic ouvre le détail (lignes : reçu, accepté, refusé, lot, coût unitaire TND, valeur TND, lien vers la non-conformité).
  - « Réceptionner » (BC envoyé, confirmé ou reçu en partie ; acheteur, magasinier ; depuis l'espace Réceptions ou la fiche BC) : dialogue par ligne — reçu (pré-rempli au reste, ou à la quantité de l'expédition choisie), accepté (pré-rempli au reçu), refusé calculé ; si refus : type et description obligatoires ; n° de lot et péremption pour un article suivi par lot ; n° de bon de livraison ; **prix du BC dans sa devise et coût unitaire en TND**, valeur acceptée en TND par ligne et total TND en pied ; erreurs de l'API sur la bonne ligne. Section « Réceptions » de la fiche BC : code, date, par qui, bon de livraison, lignes (reçu, accepté, refusé, lot, valeur TND).
  - Fiche BC en devise : colonne « Coût TND » des lignes et totaux HT et TTC en TND sous les totaux en devise (« — » sans taux).
  - Page `/purchasing/non-conformities` (filtres statut, fournisseur, type ; badge de statut) ; fiche en dialogue : BC, réception, article, quantité, description, photos (pièces jointes), boutons selon l'état et les droits : « Envoyer la réclamation », « Enregistrer le retour » (n° de retour), « Clôturer » (résolution obligatoire : avoir, remplacement, acceptée par dérogation) ; historique. « Déclarer une non-conformité » depuis une ligne de réception (après coup).
- [ ] **Step 1: Écrire les tests** — `purchasing-receipts.test.tsx` : le magasinier voit « Réceptions » dans le menu, pas « Accusé de réception » ; « À réceptionner » envoie `expected_before` et montre la ligne en retard en tête ; le dialogue affiche « 10,0000 EUR » et « 33,850 TND » pour une ligne en euros, et le total TND ; « Réceptions faites » affiche la valeur TND et ouvre le détail ; la réception pré-remplit le reste ; un refus sans type bloque l'envoi ; un article suivi par lot exige le n° ; l'erreur de l'API s'affiche sur sa ligne ; « Envoyer la réclamation » passe la NC à « Réclamée » ; « Clôturer » sans résolution est désactivé.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire écrans, routes, menu, traductions ; `npm run api:types`.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `format:check`, `build`.**

---

### Task 9: Jeu de démonstration, documentation et vérifications finales

**Files:**
- Create: `backend/apps/purchasing/seed_tracking.py`, `tests/test_seed_tracking.py`
- Modify: `apps.py` (`register_seeder(seed_tracking)` après `seed_purchasing`), `docs/conception/00-synthese.md` (E38, ligne du lot 10), `02-modele-de-donnees.md` § 14 (« Livré au lot 10.1 »), `03-api.md` § 14, `04-ecrans.md` § 3.10, `README.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: tout ce qui précède ; mouvements « Réapprovisionnement » du stock reconstitué (lot 8).
- Produces: `seed_tracking(org) -> str`, idempotent (rien si l'organisation a déjà une réception), sous `notifications.suppressed()`, sans e-mail :
  - **Historique sur 18 mois** : derrière chaque recomplètement trimestriel du stock (mouvements « Réapprovisionnement »), un BC reconstitué par magasin, fournisseur et date, chez le fournisseur principal de l'article (un quart chez celui de rang 2 quand il existe) ; commandé au délai de la condition avant l'entrée, accusé de réception 1 à 3 jours après, date promise ; profils de fournisseurs déterministes (ponctualité 60 à 95 %, conformité 85 à 100 %) ; quelques reports avec motif ; la réception est liée au mouvement existant (aucun nouveau mouvement : le stock du lot 8 ne change pas) ; un refus ⇒ BC commandé pour la quantité reçue, non-conformité clôturée en avoir et BC clôturé ; journal (envoi, confirmation, relances pour les retards, réception). Codes : années passées par `format_code` du motif à la date de commande avec un compteur du jeu ; année en cours par `next_code`. Pas de DA derrière ces BC.
  - **En cours** : un BC envoyé du lot 9 confirmé, dont une ligne promise il y a 5 jours non reçue (2 relances, 1 report) et liée à un OT passé en attente de pièces ; le BC en EUR avec une expédition maritime en douane ; un BC reçu en partie avec une non-conformité ouverte et une réclamée ; un BC en attente d'accusé de réception envoyé il y a 4 jours ouvrés.
  - Documentation : E38 (écarts ci-dessus) ; README : écrans du suivi, de l'espace « Réceptions », des réceptions et des non-conformités, parcours acheteur et magasinier, coûts en dinars, paramètres de relance sans écran ; `CLAUDE.md` : lot 10.1 exécuté.
- [ ] **Step 1: Écrire `test_seed_tracking.py`** : deux passages donnent les mêmes comptes ; stock du lot 8 inchangé (somme des `qty_on_hand` identique avant et après) ; au moins 40 BC reçus sur 18 mois ; au moins une ligne en retard sur un OT en attente de pièces ; une non-conformité ouverte ; aucun e-mail (`mailoutbox` vide).
- [ ] **Step 2: Le voir échouer** (`ImportError: seed_tracking`).
- [ ] **Step 3: Écrire le jeu et la documentation.**
- [ ] **Step 4: Vérifications finales** : `pytest` complet ; ruff check et format ; `makemigrations --check` ; spectacular `--fail-on-warn` ; frontend `test`, `lint`, `typecheck`, `format:check`, `build` ; `migrate` puis `seed_demo` deux fois sur la base de développement ; `docker compose restart backend worker beat` ; essai de bout en bout par Vite (accusé, report, expédition, magasinier : « À réceptionner » puis réception partielle en EUR avec refus et coût TND, réclamation dans Mailpit, retour après coup, relance manuelle dans Mailpit, OT en attente de pièces avec son retard).
