# Lot 21.1 « Demandes de prix, offres et choix (API) » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task (exécution native ; aucun commit).

**Goal:** Une demande de prix part vers plusieurs fournisseurs (PDF par e-mail), l'acheteur saisit les offres, les compare (prix en TND, délai, conditions, rang du classement 10.2) et retient une offre par ligne : BC brouillon pour les lignes issues de DA, condition d'achat et historique des prix dans tous les cas.

**Architecture:** modèles `apps/purchasing/models/rfqs.py` ; service `apps/purchasing/services/rfqs.py` (création, envoi, offres, choix, clôture), comparatif `apps/purchasing/services/rfq_comparison.py`, PDF dans `services/pdf.py` ; `orders.from_request_lines` gagne le paramètre `quote` (seul chemin vers un BC) et refuse les lignes de DA en consultation ; API `apps/purchasing/api/rfqs.py` ; widget `analytics/widgets_rfqs.py` ; jeu `apps/purchasing/seed_rfqs.py`.

**Tech Stack:** Django 5 + DRF, PostgreSQL 16, Celery (e-mail après validation), WeasyPrint, pytest.

**Spec:** `docs/superpowers/specs/2026-11-21-lot21-demandes-de-prix-design.md` (choix 1 à 13) ; conception `02-modele-de-donnees.md` § 14.2, `03-api.md` (demandes de prix), `04-ecrans.md` § 3.10.

## Global Constraints

- Un BC ne naît que de lignes de DA approuvées (E37) : `orders.from_request_lines` reste l'unique fabrique ; une ligne directe ne crée jamais de BC.
- Fournisseur bloqué : refusé à l'ajout, à l'envoi, à la relance et au choix ; « en évaluation » accepté.
- Une ligne de DA est dans une seule demande de prix ouverte (brouillon ou envoyée) ; « Créer le BC » la refuse tant qu'elle y est.
- Montants en TND à 3 décimales, prix à 4 décimales ; taux à 6 décimales ; devise de l'organisation = taux 1.
- Verrous `select_for_update(of=("self",))` sur les lignes de DA et la demande de prix dans les services qui les changent.
- i18n FR (messages `gettext`) ; aucun commit ; commandes backend dans Docker (`docker compose run --rm -e RUN_MIGRATIONS=0 backend …`) ; jamais pytest et Vitest en même temps.

## Review Focus

1. Ligne de DA prise deux fois : dans deux demandes ouvertes, ou dans un BC pendant la consultation (« Créer le BC ») — refus explicite avec le code DP ; libérée à l'annulation ou à la clôture.
2. Offre en devise sans taux : le comparatif n'invente pas de TND (montants en devise, « taux manquant », hors meilleur total) et « Retenir » est refusé.
3. Choix partiel : une ligne non cotée ou déjà attribuée n'entre pas dans le BC ; deux « Retenir » sur deux fournisseurs = deux BC, chaque ligne de DA commandée une fois.
4. Fournisseur bloqué après l'envoi : relance et choix refusés.
5. Le PDF envoyé à un fournisseur ne contient ni prix ni nom d'un autre fournisseur consulté.

---

### Task 1: Modèles, droits, cibles de documents, migrations

**Files:** Create `backend/apps/purchasing/models/rfqs.py`, `backend/apps/purchasing/tests/test_rfq_models.py` ; Modify `models/__init__.py`, `models/orders.py` (`PurchaseOrder.quote`), `apps/core/system_roles.py`, `apps/purchasing/apps.py` (`targets.register(Rfq, …)`), `config/settings/base.py` (ENUM_NAME_OVERRIDES) ; migration `purchasing/0011_lot21_rfqs`.

**Interfaces — Produces:**
- `RfqStatus` DRAFT/SENT/CLOSED/CANCELLED, `OPEN_RFQ_STATES = (DRAFT, SENT)` ; `Rfq(organisation, site, code, status, buyer, response_due_on, sent_at, closed_at, notes, cancel_reason)` ; contrainte `purchasing_rfq_code_uniq` (organisation, code).
- `RfqLine(rfq→lines, position, item null, description, quantity, unit null, needed_by null, request_lines M2M PurchaseRequestLine related_name="rfq_lines")`.
- `InvitationStatus` INVITED/RESPONDED/DECLINED ; `RfqSupplier(rfq→suppliers, supplier→Company, contact null, status, sent_at, reminder_count, last_sent_at, decline_reason)` ; contrainte `purchasing_rfq_supplier_uniq` (rfq, supplier).
- `QuoteStatus` RECEIVED/SELECTED/REJECTED ; `Quote(rfq→quotes, rfq_supplier OneToOne related_name="quote", reference, received_on, valid_until, currency, exchange_rate null, incoterm, payment_terms, shipping_fee, lead_time_days null, status, notes)` ; propriété `supplier`.
- `QuoteLine(quote→lines, rfq_line→quote_lines, offered_item null, quantity null, unit_price, lead_time_days null, comment, awarded bool)` ; contraintes `purchasing_quote_line_uniq` (quote, rfq_line) et `purchasing_rfq_line_one_award` (rfq_line, condition awarded=True).
- `PurchaseOrder.quote` FK `Quote` null, SET_NULL, related_name `purchase_orders`.
- Droits : `RFQ_READ = ("purchasing.view_rfq",)` au responsable maintenance et aux méthodes ; `RFQ_ALL = RFQ_READ + add/change/delete_rfq` dans `PURCHASING_ALL` (acheteur) ; Direction par `VIEW_ALL`, administrateur par `ALL`.

- [ ] **Step 1: tests** `test_rfq_models.py` : `test_rfq_code_unique_per_organisation`, `test_supplier_consulted_once`, `test_one_quote_line_per_rfq_line`, `test_rfq_line_awarded_once` (IntegrityError), `test_rfq_permissions_by_role` (acheteur : add_rfq et change_rfq ; responsable maintenance : view_rfq sans add_rfq ; magasinier : sans view_rfq).
- [ ] **Step 2:** lancer → FAIL (modèles absents).
- [ ] **Step 3:** modèles, droits, cible de documents, ENUM_NAME_OVERRIDES (`RfqStatusEnum`, `InvitationStatusEnum`, `QuoteStatusEnum`), `makemigrations purchasing -n lot21_rfqs`.
- [ ] **Step 4:** `pytest apps/purchasing/tests/test_rfq_models.py` → PASS ; `makemigrations --check` → No changes.

### Task 2: Création, lignes, fournisseurs et garde dans les deux sens

**Files:** Create `backend/apps/purchasing/services/rfqs.py`, `tests/test_rfqs.py` ; Modify `services/orders.py`.

**Interfaces — Produces:**
- `rfqs.create(*, site, user, request_lines=(), items=(), suppliers=(), response_due_on=None, notes="") -> Rfq` ; `items` : `[{"item": Item, "quantity": Decimal, "needed_by": date|None}]`. Lignes de DA : approuvées, sans ligne de BC, pas dans une demande ouverte, du site `site` ; regroupées par (article, unité) ; hors catalogue : une ligne chacune ; `needed_by` = plus tôt des DA. Lignes directes : article actif du catalogue de l'organisation, quantité > 0. `response_due_on` par défaut aujourd'hui + 7.
- `rfqs.add_lines(rfq, *, user, request_lines=(), items=())`, `rfqs.remove_line(line, *, user)` (brouillon), `rfqs.update(rfq, *, user, response_due_on=…, notes=…)` (brouillon ou envoyée).
- `rfqs.add_supplier(rfq, supplier, *, user, contact=None) -> RfqSupplier` (brouillon ou envoyée ; non bloqué ; même organisation) ; `rfqs.remove_supplier(row, *, user)` (non envoyé, sans offre).
- `rfqs.open_rfq_of(request_line) -> Rfq | None` ; `rfqs.suggest_suppliers(rfq) -> list[dict]` (fournisseurs des conditions actives des articles, non bloqués : `supplier`, `supplier_name`, `status`, `items` couverts, meilleur rang 10.2 de l'article, déjà consulté).
- `orders.from_request_lines(lines, *, supplier, user, quote=None)` : refuse une ligne en consultation (`"%(code)s est en demande de prix %(rfq)s."`) sauf si `quote` appartient à cette demande.

- [ ] **Step 1: tests RED** (`test_rfqs.py`) : `test_create_groups_request_lines_of_the_same_item` (2 DA du même article → 1 ligne, quantité somme, 2 lignes de DA liées) ; `test_create_refuses_unapproved_ordered_or_other_site_lines` ; `test_request_line_in_one_open_rfq_only` ; `test_order_refuses_line_under_consultation` (`orders.from_request_lines` → ValidationError avec « DP- ») ; `test_cancelled_rfq_releases_request_lines` (après `rfqs.cancel`, `from_request_lines` passe — `cancel` est écrit dans cette tâche : brouillon ou envoyée, motif obligatoire, refus si une ligne est retenue) ; `test_blocked_supplier_refused_under_evaluation_accepted` ; `test_direct_line_needs_an_active_item`.
- [ ] **Step 2:** lancer → FAIL (module absent), puis vérifier que `test_order_refuses_line_under_consultation` échoue pour la bonne raison une fois `rfqs.create` écrit (garde absente).
- [ ] **Step 3:** service et garde.
- [ ] **Step 4:** `pytest apps/purchasing/tests/test_rfqs.py apps/purchasing/tests/test_orders.py` → PASS.

### Task 3: Envoi, PDF, relance, déclin

**Files:** Modify `services/rfqs.py`, `services/pdf.py`, `tasks.py` ; Create `templates/purchasing/rfq.html` (gabarit de `purchase_order.html`), `tests/test_rfq_sending.py`.

**Interfaces — Produces:**
- `rfqs.recipients(row: RfqSupplier) -> list[str]` (contact choisi, sinon contact principal avec adresse, sinon un contact avec adresse, sinon adresse du tiers).
- `rfqs.send(rfq, *, user, notify=True) -> Rfq` : brouillon → envoyée ; au moins une ligne et un fournisseur ; échéance obligatoire ; refus groupé si un fournisseur est bloqué ou sans adresse (noms donnés) ; `sent_at` partout ; e-mail par fournisseur après validation (`transaction.on_commit` → tâche `purchasing.send_rfq(rfq_supplier_id)`).
- `rfqs.send_to(row, *, user, notify=True) -> RfqSupplier` : demande envoyée ; premier envoi d'un fournisseur ajouté après coup, sinon relance (`reminder_count += 1`, `last_sent_at`) ; refusé s'il a répondu, décliné ou est bloqué.
- `rfqs.decline(row, *, user, reason) -> RfqSupplier` (motif obligatoire, pas d'offre retenue).
- `pdf.rfq_html(row) -> str`, `pdf.rfq_pdf(row) -> bytes` : organisation, site, n°, date, échéance, fournisseur et contact, lignes (code, référence fournisseur si condition, désignation, quantité, unité, date souhaitée), notes ; ni prix ni autre fournisseur.

- [ ] **Step 1: tests RED** : `test_send_marks_every_supplier_and_mails_each_one` (`django_capture_on_commit_callbacks(execute=True)`, `mailoutbox` : 2 e-mails, PDF joint, copie à l'acheteur) ; `test_send_refuses_supplier_without_address_naming_it` ; `test_send_refuses_blocked_supplier` ; `test_pdf_shows_neither_prices_nor_other_suppliers` (le HTML ne contient pas le nom de l'autre fournisseur ni le prix de la condition) ; `test_send_to_late_supplier_then_reminder_counts` ; `test_reminder_refused_once_blocked` ; `test_decline_needs_a_reason`.
- [ ] **Step 2:** lancer → FAIL.
- [ ] **Step 3:** implémentation.
- [ ] **Step 4:** `pytest apps/purchasing/tests/test_rfq_sending.py` → PASS.

### Task 4: Offres

**Files:** Modify `services/rfqs.py` ; Create `tests/test_quotes.py`.

**Interfaces — Produces:**
- `rfqs.record_quote(row: RfqSupplier, *, user, lines: list[dict], reference="", received_on=None, valid_until=None, currency=None, exchange_rate=None, incoterm="", payment_terms="", shipping_fee=0, lead_time_days=None, notes="") -> Quote` : demande envoyée ; crée ou remplace l'offre (refus si une de ses lignes est retenue) ; `lines` = `[{"rfq_line", "unit_price", "quantity"?, "lead_time_days"?, "offered_item"?, "comment"?}]`, au moins une ligne, prix ≥ 0, ligne de cette demande, une fois chacune ; devise par défaut celle du fournisseur (sinon de l'organisation) ; taux : 1 en devise de l'organisation, sinon celui saisi, sinon `ranking.exchange_rate` (peut rester vide) ; `offered_item` : équivalence déclarée avec l'article de la ligne (`ItemEquivalence` dans un sens, ou l'inverse si `two_way`) ; le fournisseur passe « a répondu ».

- [ ] **Step 1: tests RED** : `test_record_quote_sets_responded_and_lines` ; `test_quote_currency_defaults_and_rate_proposed_from_last_order` (fournisseur EUR + BC envoyé en EUR au taux 3,4 → taux proposé 3,4 ; sans BC en EUR → None) ; `test_quote_replaced_until_a_line_is_awarded` ; `test_equivalent_must_be_declared` ; `test_quote_refused_on_draft_or_closed_rfq` ; `test_negative_price_refused`.
- [ ] **Step 2:** lancer → FAIL. **Step 3:** implémentation. **Step 4:** `pytest apps/purchasing/tests/test_quotes.py` → PASS.

### Task 5: Comparatif

**Files:** Create `services/rfq_comparison.py`, `tests/test_rfq_comparison.py`.

**Interfaces — Produces:** `rfq_comparison.compare(rfq, *, today=None) -> dict` :
- `suppliers` (ordre de consultation) : `rfq_supplier`, `supplier`, `supplier_name`, `supplier_status`, `invitation_status`, `sent_at`, `reminder_count`, `quote` (en-tête ou `None` : `id`, `reference`, `received_on`, `valid_until`, `expired`, `currency`, `exchange_rate`, `incoterm`, `payment_terms`, `shipping_fee`, `lead_time_days`, `status`), `quoted_lines`, `complete`, `total` (devise, frais de port compris), `total_tnd` (`None` sans taux), `rank`, `score` (0–100, classement global 12 mois) ou `no_history`, `best_total` (le plus petit `total_tnd` parmi les offres complètes).
- `lines` : `rfq_line`, `item`, `item_code`, `item_name`, `description`, `quantity`, `unit_code`, `estimated_unit_price` (TND, moyenne pondérée des lignes de DA, sinon coût de référence de l'article), `request_codes`, `awarded_quote`, `cells` (une par fournisseur, même ordre, `None` si non coté) : `quote_line`, `unit_price`, `unit_price_tnd`, `amount_tnd`, `lead_time_days` (ligne, sinon offre), `quantity`, `offered_item`, `offered_item_code`, `comment`, `best_price`, `awarded`, `gap_percent` (écart du prix TND à l'estimation).

- [ ] **Step 1: tests RED** : `test_prices_converted_and_best_price_flagged` ; `test_partial_quote_not_complete_and_out_of_best_total` ; `test_missing_rate_gives_no_tnd_and_no_best_total` ; `test_expired_quote_flagged` ; `test_global_rank_or_no_history` ; `test_gap_to_request_estimate`.
- [ ] **Step 2:** lancer → FAIL. **Step 3:** implémentation. **Step 4:** `pytest apps/purchasing/tests/test_rfq_comparison.py` → PASS.

### Task 6: Retenir une offre → BC et conditions d'achat ; clôture

**Files:** Modify `services/rfqs.py`, `services/orders.py` ; Create `tests/test_rfq_selection.py`.

**Interfaces — Produces:**
- `rfqs.select(quote, *, user, rfq_line_ids=None) -> dict` → `{"purchase_order": PurchaseOrder | None, "supplier_items": [SupplierItem]}` : demande envoyée ; fournisseur non bloqué ; taux exigé hors devise de l'organisation ; lignes = lignes cotées de l'offre (filtrées par `rfq_line_ids`), non attribuées (refus si une ligne demandée est déjà attribuée ou non cotée) ; pour chaque ligne : `awarded=True` ; condition d'achat (article = équivalent proposé sinon article de la ligne) créée au rang suivant ou mise à jour (prix, devise, délai, validité `valid_until`, réactivée) par `conditions.save_supplier_item` puis `PriceHistory(source=QUOTE, source_object_id=quote.pk)` ; lignes de DA des lignes retenues → `orders.from_request_lines(lines, supplier=…, user=…, quote=quote)` ; offre « retenue » ; demande close quand toutes les lignes sont attribuées.
- `orders.from_request_lines(…, quote=…)` : devise, taux, incoterm, conditions de paiement de l'offre ; frais de port de l'offre sur son premier BC seulement ; prix et article (équivalent) de la ligne d'offre retenue qui couvre la ligne de DA ; `order.quote = quote`.
- `rfqs.close(rfq, *, user) -> Rfq` (envoyée → close ; offres sans ligne retenue → « non retenues ») ; `rfqs.cancel` refuse une demande dont une ligne est retenue.

- [ ] **Step 1: tests RED** : `test_select_creates_draft_order_with_quote_terms` (devise EUR, taux, incoterm, paiement, port, prix, `order.quote`, DA « commandée ») ; `test_split_award_creates_two_orders_each_request_line_once` ; `test_direct_line_updates_condition_without_order` (nouveau fournisseur au rang suivant, `PriceHistory` QUOTE) ; `test_existing_condition_updated_and_reactivated` ; `test_equivalent_is_ordered_and_conditioned` ; `test_select_refused_without_rate_or_blocked_supplier` ; `test_select_refuses_awarded_or_unquoted_line` ; `test_rfq_closes_when_every_line_is_awarded` ; `test_close_rejects_quotes_without_award` ; `test_cancel_refused_once_a_line_is_awarded`.
- [ ] **Step 2:** lancer → FAIL. **Step 3:** implémentation. **Step 4:** `pytest apps/purchasing/tests/test_rfq_selection.py apps/purchasing/tests/test_orders.py` → PASS.

### Task 7: API et schéma

**Files:** Create `api/rfqs.py`, `tests/test_rfqs_api.py` ; Modify `config/api_v1.py`, `api/orders.py` (`quote`, `rfq_id`, `rfq_code` en lecture), `api/requests.py` (ligne de DA : `open_rfq_id`, `open_rfq_code`).

**Interfaces — Produces (routes) :**
- `GET/POST /rfqs/` (filtres `status`, `site`, `supplier`, `open=true`, `overdue=true`, recherche `code`) ; `GET/PATCH /rfqs/{id}/` (`response_due_on`, `notes`) ; POST `{site, request_line_ids, items:[{item, quantity, needed_by}], supplier_ids, response_due_on, notes}`.
- `POST /rfqs/{id}/send/`, `/close/`, `/cancel/` `{reason}` ; `GET /rfqs/{id}/comparison/`, `GET /rfqs/{id}/suggestions/` ; `POST /rfqs/{id}/lines/` `{request_line_ids, items}`, `DELETE /rfqs/{id}/lines/{line_id}/`.
- `POST /rfqs/{id}/suppliers/` `{supplier, contact}`, `DELETE /rfqs/{id}/suppliers/{row_id}/`, `POST …/suppliers/{row_id}/send/`, `POST …/suppliers/{row_id}/decline/` `{reason}`, `GET …/suppliers/{row_id}/pdf/`.
- `POST /rfqs/{id}/quotes/` `{rfq_supplier, …en-tête, lines:[…]}` (crée ou remplace) ; `POST /quotes/{id}/select/` `{rfq_line_ids?}` → `{purchase_order, purchase_order_code, supplier_items}`.
- Détail : en-tête, `site_code`, `buyer_name`, `lines` (avec `request_codes`, `awarded_quote`), `suppliers` (avec `supplier_status`, `quote` résumée), `is_overdue`, `responses` / `invited`, `purchase_orders` (code et id des BC issus).
- Droits : `view_rfq` (lecture), `add_rfq` (création), `change_rfq` (le reste) sur le site de la demande (`SiteScopedViewSet`).

- [ ] **Step 1: tests RED** : `test_buyer_full_flow_through_the_api` (créer depuis une DA, ajouter 2 fournisseurs, envoyer sans e-mail réel, saisir 2 offres, comparatif, retenir → BC brouillon, demande close) ; `test_manager_reads_but_cannot_create` ; `test_storekeeper_has_no_access` ; `test_other_site_hidden` ; `test_pdf_endpoint_returns_pdf` ; `test_order_and_request_line_show_the_rfq`.
- [ ] **Step 2:** lancer → FAIL. **Step 3:** implémentation ; `spectacular --validate --fail-on-warn`. **Step 4:** `pytest apps/purchasing/tests/test_rfqs_api.py` → PASS.

### Task 8: Widget « Demandes de prix en cours »

**Files:** Create `apps/analytics/widgets_rfqs.py` ; Modify `analytics/widgets.py` (enregistrement, modèle acheteur), `analytics/api/dashboard.py` (type d'élément `rfq`), tests `analytics/tests/test_dashboard.py`, `purchasing/tests/test_supply_widgets.py` (modèle acheteur) et nouveau `purchasing/tests/test_rfq_widget.py`.

**Interfaces — Produces:** `rfqs_in_progress(user, filters) -> dict` (format commun) : demandes brouillon ou envoyées des sites lisibles (`purchasing.view_rfq`), en retard de réponse d'abord, puis échéance ; élément `rfq` (code, première ligne, « réponses n / N », date = échéance, `overdue`) ; valeurs « En retard de réponse », « Envoyées », « Brouillons ». Modèle acheteur : `["purchase_requests_to_process", "rfqs_in_progress", "late_orders", "supply_risks"]`.

- [ ] **Step 1: tests RED** : `test_rfq_widget_lists_overdue_first` ; mise à jour de `test_buyer_default_layout` (ou équivalent) → FAIL. **Step 3:** implémentation. **Step 4:** les trois fichiers → PASS.

### Task 9: Jeu de démonstration

**Files:** Create `apps/purchasing/seed_rfqs.py`, `tests/test_seed_rfqs.py` ; Modify `apps/purchasing/apps.py` (après `seed_repairs`).

**Interfaces — Produces:** `seed_rfqs(org) -> str`, rejouable (rien si une demande existe) : (a) **brouillon** directe sur une pièce vitale à source unique, 2 fournisseurs proposés ; (b) **envoyée en retard de réponse** (DA approuvée existante de Sfax, envoyée il y a 10 jours, échéance dépassée de 3 jours, 2 fournisseurs, aucune offre) ; (c) **envoyée avec trois offres** sur une nouvelle DA approuvée de 4 contacteurs (ELE-CON-00001 à 00004) : fournisseur principal en TND complet, fournisseur à l'import en EUR complet (taux du dernier BC EUR), « Électro-Maintenance du Sahel » 7 % moins cher sur 3 lignes ; (d) **close** : DA approuvée existante de Sousse, 2 offres, la moins chère retenue → BC brouillon. Envoi sans e-mail (`notify=False`).

- [ ] **Step 1: test RED** `test_seed_rfqs_twice` (4 demandes aux états attendus, un BC issu de (d), second passage sans doublon) → FAIL. **Step 3:** implémentation. **Step 4:** PASS ; `seed_demo` ×2 sur la base de développement ; tests de jeu existants (`test_seed*.py` des achats, `test_demo_supply`) → PASS.

### Task 10: Documentation

`00-synthese.md` (E76 ; § 5.5 lot 21 « 21.1 livré ») ; notes « Livré au lot 21 » dans `02` § 14.2, `03` (routes : `/rfqs/{id}/quotes/` crée ou remplace l'offre d'un fournisseur ; `/quotes/{id}/select/` par lignes), `04` § 3.10. Vérification backend complète : ruff, format, `makemigrations --check`, `spectacular --validate`, pytest complet (seul, sans Vitest en parallèle).
