# Phase 2A — Lot 10.2 : Qualité des commandes et classement des fournisseurs — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. S'exécute après le lot 10.1 (réceptions et historique reconstitué). Demande du 2026-11-10 : « classer les fournisseurs en utilisant une analyse multicritère pour chaque référence » et « avoir des informations sur la qualité de la commande, la qualité que je réceptionne, la quantité conforme et non conforme et la quantité livrée à temps pour chaque commande ». Choix du 2026-11-10 : **AHP + somme pondérée** ; critères **prix, délai, ponctualité, conformité** ; poids **par organisation** ; ponctualité et conformité **du fournisseur** (12 derniers mois, toutes références), prix et délai **de l'article** ; classement **indicatif**, avec un bouton pour faire du premier le fournisseur principal.

> **Ajout de l'utilisateur (2026-11-10, après la première version du plan) :** « ajouter dans la partie des articles l'historique de commande et les fournisseurs, où tu donnes la classification des fournisseurs » → fiche article : nouvel onglet **« Historique des commandes »** (tâches 1 et 4) et, en tête de l'onglet « Fournisseurs et prix », le **classement des fournisseurs** de l'article (tâches 3 et 5).

**Goal:** Mesurer la qualité de chaque BC (commandé, reçu, conforme, non conforme, livré à temps, taux) et de chaque fournisseur (indicateurs de SPEC 11.7 sur 12 mois, évolution mensuelle) ; donner pour chaque article l'historique de ses commandes, fournisseur par fournisseur, en dinars ; pondérer les quatre critères par comparaisons par paires (AHP, contrôle de cohérence) ; classer les fournisseurs de chaque article par somme pondérée, et tous les fournisseurs entre eux (note globale de SPEC 11.7).

**Architecture:** Lecture seule sur les données du lot 10.1, dans `purchasing` : `services/quality.py` (indicateurs), `services/ahp.py` (fonctions pures : matrice, vecteur propre, cohérence), `services/ranking.py` (normalisation, somme pondérée, rangs). Seuls les poids sont stockés (`SupplierScoring`, un par organisation) ; indicateurs et classements se calculent à la demande.

**Tech Stack:** existant (Recharts pour l'évolution mensuelle) ; pas de nouvelle dépendance (AHP en Python pur).

**Spec:** [docs/SPEC.md](../../SPEC.md) § 11.7 (indicateurs, note globale pondérée, classement) ; conception : [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 14.2 (notes : « Évaluation automatique ») et § 14.3 (indicateurs de l'onglet) ; [04-ecrans](../../conception/04-ecrans.md) § 3.10 (onglet Évaluation, classement) ; [01-architecture](../../conception/01-architecture.md) § 3 (matrice : « Demandes de prix, évaluation des fournisseurs ») ; [00-synthese](../../conception/00-synthese.md) § 5.3 (lot 10 élargi, avancé de la phase 3).

## Global Constraints

- SPEC 11.7 : « Indicateurs : taux de livraison à temps ; taux de conformité des réceptions ; écart entre délai réel et délai annoncé ; respect des prix. Note globale pondérée et classement des fournisseurs. »
- Conception § 14.2 : « livraison à l'heure (reçu au plus tard à la **première** date promise, pour qu'un report ne masque pas un retard), conformité (quantité acceptée / reçue), écart de délai (réel − annoncé), respect des prix (prix du BC = prix convenu). Note pondérée (poids dans les paramètres de l'organisation) et classement. »
- Conception § 14.3, indicateurs de l'onglet (12 mois glissants) : « commandes ouvertes (nombre et montant), lignes en retard et à risque, retard moyen, taux de livraison à l'heure, taux de confirmation sous 2 jours, nombre moyen de reports par ligne, délai réel moyen par rapport au délai annoncé, non-conformités ouvertes ».
- AHP : échelle de Saaty (1, 3, 5, 7, 9 et intermédiaires 2, 4, 6, 8, et leurs inverses) ; poids = vecteur propre principal normalisé ; `CI = (λmax − n) / (n − 1)`, `CR = CI / RI`, `RI(4) = 0,90` ; poids refusés si `CR > 0,10`.
- Matrice : évaluation des fournisseurs — Administrateur et Acheteur Tout ; Resp. maint., Méthodes, Direction L.
- Montants en TND à 3 décimales ; taux affichés en % à 1 décimale ; notes sur 100 à 1 décimale ; dates à l'heure du site.
- Conventions des lots précédents (services seuls à écrire, droits par site, ruff + format, spectacular sans avertissement, types, i18n FR/EN, graphique doublé d'un tableau, jeu idempotent, essai par une vraie page servie par Vite).

## Review Focus

- **Division par zéro et données absentes** : un BC sans réception a des taux « — » (pas 0 %, pas d'erreur) ; un fournisseur sans réception sur 12 mois est classé avec les valeurs moyennes des autres et le badge « Sans historique » ; un seul fournisseur pour l'article : rang 1, note calculée ; tous les prix inconnus : critère neutre → tests tâches 1 et 3.
- **Report qui masque un retard** : la ponctualité se mesure à la première date promise, pas à la date reportée → test tâche 1.
- **Prix en devise** : un prix en EUR se compare en TND au taux du dernier BC envoyé dans cette devise ; sans taux connu, le prix est « inconnu » (pas comparé à tort au prix TND) → tests tâche 3.
- **Poids incohérents ou mal saisis** : une matrice incohérente (`CR > 0,10`) est refusée et les poids enregistrés ne changent pas ; une valeur hors de l'échelle de Saaty est refusée ; un utilisateur sans droit ne modifie pas les poids → tests tâche 2.
- **Fournisseur bloqué ou condition inactive** : ni l'un ni l'autre n'est classé ; « Nommer principal » sur un fournisseur bloqué est refusé → tests tâche 3.

## Hors périmètre de ce lot

- **Phase 3** : demandes de prix et offres (critère « prix » tiré des offres), historique mensuel figé des évaluations (`SupplierEvaluation`), risques d'approvisionnement (sources uniques au lot 11).
- **Lot 12** : widgets de l'accueil (fournisseurs à surveiller).

## Écarts à la conception (consignés à la tâche 6, écart E39)

1. Évaluation calculée à la demande sur une période (12 mois glissants par défaut), sans table `SupplierEvaluation` figée ; poids stockés dans `SupplierScoring` (un par organisation) et non dans `Organisation.settings`.
2. Classement **par article** (demande de l'utilisateur) en plus du classement global de SPEC 11.7, avec les mêmes poids AHP : par article, prix TND et délai réel (sinon annoncé) de l'article, ponctualité et conformité du fournisseur ; global, les quatre critères sont des taux (respect des prix, respect du délai annoncé, ponctualité, conformité).
3. Date de référence de la ponctualité : première date promise, sinon date souhaitée de la ligne, sinon livraison souhaitée du BC, sinon date de commande + délai de la condition d'achat.
4. Respect des prix : prix du BC ≤ dernier prix connu de la condition (même devise) avant la date de commande ; sans prix antérieur, la ligne est conforme.
5. Avancé de la phase 3 à la phase 2A (choix de l'utilisateur du 2026-11-10).
6. Fiche article : onglet « Historique des commandes » (lignes de BC de l'article, prix en devise et en TND, conforme, non conforme, à temps, synthèse par fournisseur) ; l'onglet « Fournisseurs et prix » s'ouvre sur le classement des fournisseurs de l'article (demande de l'utilisateur du 2026-11-10).

## Structure des fichiers

```text
backend/apps/purchasing/
├── models/scoring.py                         # SupplierScoring
├── services/{quality,ahp,ranking}.py
├── api/{quality,scoring}.py
└── tests/{test_quality,test_ahp,test_ranking,test_seed_scoring}.py
frontend/src/features/purchasing/
├── OrderQualityCard.tsx · SupplierEvaluationTab.tsx · ItemPurchaseHistoryTab.tsx
├── ScoringPage.tsx · SupplierRankingPage.tsx · ItemRankingSection.tsx
└── purchasing-quality.test.tsx · purchasing-ranking.test.tsx
```

---

### Task 1: Indicateurs de qualité par commande et par fournisseur

**Files:**
- Create: `backend/apps/purchasing/services/quality.py`, `api/quality.py`, `tests/test_quality.py`
- Modify: `api/orders.py` (action `quality/`), `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes (lot 10.1) : `ReceiptLine` (`quantity_received`, `quantity_accepted`, `quantity_rejected`, `receipt.received_at`), `PurchaseOrderLine` (`initial_promised_on`, `promised_on`, `requested_on`, `reschedule_count`, `supplier_item`), `PurchaseOrder` (`ordered_on`, `sent_at`, `confirmed_at`, `requested_delivery_on`, `exchange_rate`), `OrderFollowUp`, `NonConformity`, `selectors.tracked_lines`, `apps.common.dates.business_days_between`, `PriceHistory`.
- Produces:
  - `quality.reference_date(line) -> date | None` (première date promise, sinon date souhaitée de la ligne, sinon livraison souhaitée du BC, sinon `ordered_on` + délai de la condition).
  - `quality.order_quality(order) -> dict` : par ligne et au total, `ordered`, `received`, `accepted` (conforme), `rejected` (non conforme), `on_time` (quantité reçue au plus tard à la date de référence), `late`, `remaining`, `conformity_rate` (accepté / reçu), `on_time_rate` (à temps / reçu), `fill_rate` (accepté / commandé), `open_nonconformities` ; taux `None` sans réception ; totaux en quantités cumulées.
  - `quality.supplier_quality(supplier, *, start, end, site_ids=None) -> dict` : `received_lines`, `on_time_rate` (lignes de réception à temps / lignes de réception), `conformity_rate` (Σ accepté / Σ reçu), `avg_delay_days` (lignes en retard), `lead_time_deviation_days` (moyenne de délai réel − délai annoncé, délai réel = réception − commande), `lead_time_compliance_rate` (délai réel ≤ annoncé), `price_compliance_rate`, `confirmation_rate` (BC envoyés confirmés sous 2 jours ouvrés), `avg_reschedules`, `open_orders` `{count, amount}` (reste à recevoir × prix × taux, TND), `late_lines`, `at_risk_lines`, `open_nonconformities`, `monthly: [{month, received_lines, on_time_rate, conformity_rate}]` (12 mois) ; taux `None` sans donnée.
  - `quality.supplier_rates(organisation, *, start, end) -> dict[supplier_id, dict]` : ponctualité, conformité, respect des prix et du délai, lignes reçues, pour tous les fournisseurs en une passe (utilisé par le classement).
  - `quality.item_purchase_history(item, *, site_ids, start=None, end=None, supplier=None) -> dict` : `lines` = lignes de BC de l'article (BC envoyés et suivants, pas les brouillons ni les annulés sans réception), plus récentes d'abord : `{order_id, order_code, order_status, site_code, supplier, supplier_name, ordered_on, quantity_ordered, quantity_received, quantity_accepted, quantity_rejected, unit_price, currency, unit_cost_tnd, amount_tnd, reference_date, last_receipt_on, on_time (vrai, faux ou `None` si rien reçu), delay_days, tracking_status}` ; `by_supplier` = synthèse par fournisseur sur les mêmes lignes : `{supplier, supplier_name, orders, quantity_ordered, quantity_accepted, quantity_rejected, on_time_rate, conformity_rate, avg_cost_tnd (moyenne pondérée par les quantités), last_cost_tnd, last_ordered_on}`.
  - API `GET /purchase-orders/{id}/quality/` (`view_purchaseorder`) ; `GET /companies/{id}/supplier-quality/?from&to` (12 mois par défaut ; `view_purchaseorder` ; sites de l'utilisateur) ; `GET /items/{id}/purchase-history/?supplier&from&to` (`view_purchaseorder` ; sites de l'utilisateur ; lignes paginées, synthèse sur toute la période filtrée).

- [ ] **Step 1: Écrire les tests** — `test_quality.py` (jeu connu : un BC de 2 lignes, 10 et 4 commandés ; réception 1 à J−2 de la date promise : 10 reçus dont 8 acceptés ; réception 2 à J+3 : 4 reçus, 4 acceptés) :
  - `test_order_quality_counts_conforming_and_on_time` : reçu 14, conforme 12, non conforme 2, à temps 10, en retard 4, conformité 85,7 %, à temps 71,4 %, reste 2.
  - `test_order_without_receipt_has_no_rates` (taux `None`).
  - `test_rescheduling_does_not_hide_a_late_delivery` : promise J, reportée à J+5, reçue J+3 → en retard.
  - `test_reference_date_falls_back` (date souhaitée, puis livraison souhaitée, puis commande + délai).
  - `test_supplier_on_time_and_conformity_rates`, `test_lead_time_deviation` (réel 12 j, annoncé 10 j → +2), `test_price_compliance` (prix du BC au-dessus du dernier prix connu → non conforme ; sans prix antérieur → conforme), `test_confirmation_within_two_business_days`.
  - `test_period_and_sites_filter` (réception hors période ou d'un autre site ignorée).
  - `test_monthly_series_has_twelve_months`.
  - `test_item_purchase_history_lists_orders_newest_first_in_dinars` : deux BC de l'article, l'un à 10,0000 EUR au taux 3,385 → `unit_cost_tnd` 33,8500 ; brouillon et BC d'un autre site absents ; ligne non reçue → `on_time` `None`.
  - `test_item_purchase_history_summarises_by_supplier` : deux fournisseurs → deux lignes de synthèse ; coût moyen pondéré (4 à 30 TND et 6 à 35 TND → 33,000) ; filtre `supplier`.
  - `test_quality_endpoints_need_read_rights` (technicien 403, responsable maintenance 200).
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire le service et les vues ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; spectacular.**

---

### Task 2: Pondération des critères par AHP

**Files:**
- Create: `backend/apps/purchasing/models/scoring.py`, `services/ahp.py`, `api/scoring.py`, `tests/test_ahp.py`, migration
- Modify: `models/__init__.py`, `apps.py` (audit), `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `ahp.CRITERIA = ("PRICE", "LEAD_TIME", "ON_TIME", "CONFORMITY")` ; `ahp.PAIRS` = les 6 paires dans cet ordre (`"PRICE:LEAD_TIME"`, `"PRICE:ON_TIME"`, `"PRICE:CONFORMITY"`, `"LEAD_TIME:ON_TIME"`, `"LEAD_TIME:CONFORMITY"`, `"ON_TIME:CONFORMITY"`) ; `ahp.SCALE` = {1/9, …, 1/2, 1, 2, …, 9} ; valeur `a` d'une paire `A:B` = importance de A par rapport à B.
  - `ahp.matrix(comparisons: dict[str, float]) -> list[list[float]]` (réciproque, diagonale 1 ; paire manquante = 1 ; valeur hors échelle → `ValidationError`) ; `ahp.weights(matrix) -> tuple[list[float], float]` (vecteur propre principal par puissances itérées, somme 1, tolérance 1e-10, 1 000 itérations au plus ; λmax = moyenne de (A·w)ᵢ / wᵢ) ; `ahp.consistency(matrix, weights, lambda_max) -> float` (CR ; 0 pour n ≤ 2) ; `ahp.evaluate(comparisons) -> {"weights": dict, "consistency_ratio": float, "consistent": bool}`.
  - `SupplierScoring(BaseModel)` : `organisation` (OneToOne), `comparisons` (JSON), `weights` (JSON, 4 décimales), `consistency_ratio` (Decimal 6,4) ; `services.ahp.current(organisation) -> SupplierScoring` (créé avec toutes les paires à 1 : poids 0,25, CR 0) ; `ahp.save(organisation, comparisons, *, user) -> SupplierScoring` (refus `inconsistent` si `CR > 0,10`, rien n'est modifié).
  - API `GET /supplier-scoring/` → `{criteria, pairs, comparisons, weights, consistency_ratio, updated_at, updated_by_name, can_edit}` ; `PUT /supplier-scoring/` `{comparisons}` ; `POST /supplier-scoring/preview/` `{comparisons}` → `{weights, consistency_ratio, consistent}` sans enregistrer.
  - Droits : `view_supplierscoring` dans `PURCHASING_READ` ; `change_supplierscoring` à l'acheteur (Administrateur : tout).

- [ ] **Step 1: Écrire les tests** — `test_ahp.py` :
  - `test_consistent_matrix_gives_back_its_weights` : `PRICE:LEAD_TIME=2`, `PRICE:ON_TIME=4`, `PRICE:CONFORMITY=4`, `LEAD_TIME:ON_TIME=2`, `LEAD_TIME:CONFORMITY=2`, `ON_TIME:CONFORMITY=1` → poids 0,5 / 0,25 / 0,125 / 0,125 (à 1e-6), CR 0.
  - `test_equal_comparisons_give_equal_weights` (0,25 chacun).
  - `test_reciprocal_values` (`1/3` saisi pour `A:B` ⇒ B trois fois plus important).
  - `test_inconsistent_matrix_is_refused` : `PRICE:LEAD_TIME=9`, `LEAD_TIME:ON_TIME=9`, `PRICE:ON_TIME=1/9` → `CR > 0,10`, `save` lève `inconsistent`, poids enregistrés inchangés.
  - `test_value_outside_saaty_scale_is_refused` (10 et 2,5).
  - `test_default_scoring_is_created_with_equal_weights`.
  - `test_buyer_saves_weights` (200) ; `test_maintenance_manager_cannot_change_weights` (403) ; `test_preview_does_not_save`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire modèle, migration, service, vues, droits ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `makemigrations --check` ; spectacular.**

---

### Task 3: Classement des fournisseurs par article et classement global

**Files:**
- Create: `backend/apps/purchasing/services/ranking.py`, `tests/test_ranking.py`
- Modify: `api/scoring.py` (classements), `api/conditions.py` (action `make-main/`), `backend/config/api_v1.py` (dont `/items/{id}/supplier-ranking/`), `backend/schema.yml`

**Interfaces:**
- Consumes: `ahp.current` (tâche 2), `quality.supplier_rates` (tâche 1), `SupplierItem`, `conditions.save_supplier_item`.
- Produces:
  - `ranking.exchange_rate(organisation, currency) -> Decimal | None` (1 pour la devise de l'organisation ; sinon taux du dernier BC envoyé dans cette devise).
  - `ranking.rank_item(item, *, today=None, rates=None) -> dict` : candidats = conditions actives de fournisseurs non bloqués ; valeurs : `price_tnd` (prix × taux, `None` sans taux), `lead_time_days` (moyenne réception − commande des lignes de BC de cet article chez ce fournisseur sur 12 mois, à la première réception de chaque ligne ; sinon délai annoncé, `lead_time_source = "ANNOUNCED"`), `on_time_rate` et `conformity_rate` du fournisseur ; notes : prix et délai `min / x` (x = 0 → 1), ponctualité et conformité `x / max` (max = 0 → 0) ; valeur inconnue → moyenne des notes connues du critère (aucune connue → 1), listée dans `estimated` ; `no_history` si aucune réception du fournisseur sur 12 mois ; `total = Σ poids × note` (4 décimales) ; rang par total décroissant, puis prix croissant (inconnu en dernier), puis rang de préférence. Retour `{weights, consistency_ratio, rows: [{supplier_item, supplier, supplier_name, is_main, price_tnd, currency, lead_time_days, lead_time_source, on_time_rate, conformity_rate, scores: {PRICE, LEAD_TIME, ON_TIME, CONFORMITY}, total, rank, no_history, estimated}]}`.
  - `ranking.rank_items(organisation, items, *, today=None) -> list[dict]` (taux des fournisseurs calculés une fois) ; `ranking.rank_suppliers(organisation, *, start, end) -> list[dict]` (fournisseurs avec au moins une réception sur la période ; critères `PRICE` = respect des prix, `LEAD_TIME` = respect du délai annoncé, `ON_TIME`, `CONFORMITY` ; inconnu → moyenne ; `total`, `rank`, `received_lines`, `avg_delay_days`, `lead_time_deviation_days`, `open_nonconformities`).
  - API : `GET /items/{id}/supplier-ranking/` (`view_supplieritem`) ; `GET /supplier-rankings/` (articles ayant au moins deux fournisseurs classés : `{item, item_code, item_name, candidates, main_supplier_name, main_total, best_supplier_item, best_supplier_name, best_total, main_is_best}` ; filtres `category`, `search`, `mismatch=true` ; pagination) ; `GET /supplier-evaluation/?from&to` (classement global) ; `POST /supplier-items/{id}/make-main/` (rang 1 par `save_supplier_item`, droit `change_supplieritem` sur tous les sites comme au lot 9 ; fournisseur bloqué ou condition inactive refusés).

- [ ] **Step 1: Écrire les tests** — `test_ranking.py` (poids 0,5 / 0,25 / 0,125 / 0,125 de la tâche 2) :
  - `test_weighted_sum_on_a_known_case` : A 100 TND, 10 j, 90 %, 100 % ; B 80 TND, 20 j, 100 %, 95 % → notes A (0,8 ; 1 ; 0,9 ; 1) total 0,8875 ; B (1 ; 0,5 ; 1 ; 0,95) total 0,86875 ; A rang 1.
  - `test_euro_price_uses_the_last_order_rate` (100 EUR, dernier BC EUR à 3,4 → 340 TND) ; `test_euro_price_without_rate_is_unknown_and_estimated`.
  - `test_supplier_without_history_gets_the_average_and_a_badge`.
  - `test_real_lead_time_beats_announced` ; `test_announced_lead_time_when_never_received`.
  - `test_blocked_supplier_and_inactive_condition_are_not_ranked` ; `test_single_supplier_is_ranked_first`.
  - `test_ties_break_on_price_then_preference`.
  - `test_rankings_list_flags_main_is_not_best` (filtre `mismatch=true`).
  - `test_global_evaluation_ranks_suppliers_with_rates`.
  - `test_make_main_sets_rank_one` (l'ancien principal passe au rang 2) ; `test_make_main_on_blocked_supplier_is_refused` ; `test_storekeeper_cannot_make_main` (403).
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire le service et les vues ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; spectacular.**

---

### Task 4: Écrans de la qualité (fiche BC, onglet Évaluation, historique des commandes de l'article)

**Files:**
- Create: `frontend/src/features/purchasing/OrderQualityCard.tsx`, `SupplierEvaluationTab.tsx`, `ItemPurchaseHistoryTab.tsx`, `purchasing-quality.test.tsx`
- Modify: `frontend/src/features/purchasing/{api.ts,PurchaseOrderPage.tsx}`, `frontend/src/features/companies/CompanyPage.tsx` (onglet « Évaluation »), `frontend/src/features/items/ItemPage.tsx` (onglet « Historique des commandes », droit `purchasing.view_purchaseorder`), `frontend/src/test/fixtures.ts`, locales FR/EN, `frontend/src/api/schema.ts`

**Interfaces:**
- Consumes: API de la tâche 1.
- Produces:
  - Fiche BC, carte **« Qualité de la commande »** (dès la première réception) : par ligne et au total, commandé, reçu, conforme, non conforme, à temps, en retard, reste ; taux de conformité, de livraison à temps et de service en badges (vert ≥ 95 %, ambre ≥ 80 %, rouge en dessous) ; « — » sans réception ; lien vers les non-conformités ouvertes.
  - Fiche tiers, onglet **« Évaluation »** (fournisseurs) : période (12 mois par défaut, bornes modifiables) ; tuiles : livraison à l'heure, conformité, retard moyen, écart de délai, respect des prix, confirmation sous 2 jours, reports par ligne, commandes ouvertes (nombre et montant TND), lignes en retard et à risque, non-conformités ouvertes ; courbe mensuelle (ponctualité et conformité, Recharts) doublée d'un tableau ; rang dans le classement global.
  - Fiche article, onglet **« Historique des commandes »** : synthèse par fournisseur en tête (commandes, commandé, conforme, non conforme, à temps %, conformité %, coût moyen et dernier coût **en TND**, dernière commande) ; puis les lignes (BC en lien, date, site, fournisseur, commandé, conforme, non conforme, prix dans la devise du BC et **coût TND**, montant TND, « À temps » ou « Retard N j », statut de suivi) ; filtres fournisseur et période ; lien « Voir le classement » vers l'onglet « Fournisseurs et prix ».
- [ ] **Step 1: Écrire les tests** — `purchasing-quality.test.tsx` (MSW) : la carte montre « Non conforme 2 » et « À temps 71,4 % » ; un BC sans réception n'affiche pas la carte ; l'onglet Évaluation affiche les tuiles et le tableau mensuel ; changer la période relance la requête avec `from` et `to` ; l'onglet « Historique des commandes » de l'article montre la synthèse par fournisseur et « 33,850 TND » pour une ligne en euros ; le filtre fournisseur envoie `supplier=` ; sans droit de lecture des BC, l'onglet n'apparaît pas.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire les composants et traductions ; `npm run api:types`.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `format:check`, `build`.**

---

### Task 5: Écrans de la pondération et des classements

**Files:**
- Create: `frontend/src/features/purchasing/ScoringPage.tsx`, `SupplierRankingPage.tsx`, `ItemRankingSection.tsx`, `purchasing-ranking.test.tsx`
- Modify: `frontend/src/features/purchasing/{api.ts,SupplierItemsTab.tsx}` (section « Classement » de l'onglet « Fournisseurs et prix » de la fiche article), `frontend/src/router.tsx`, `frontend/src/components/layout/Sidebar.tsx` (« Classement des fournisseurs »), `fixtures.ts`, locales, `schema.ts`

**Interfaces:**
- Consumes: API des tâches 2 et 3.
- Produces:
  - Page `/purchasing/scoring` **« Pondération des critères »** : une ligne par paire (« Prix » face à « Délai », etc.), liste de 17 choix de l'échelle de Saaty (« … extrêmement plus important », 9 ; « très fortement », 7 ; « fortement », 5 ; « modérément », 3 ; « égal », 1 ; intermédiaires 2, 4, 6, 8 ; puis l'autre critère) ; aperçu en direct par `preview/` (poids en barres et en %, ratio de cohérence avec « Cohérent (≤ 0,10) » ou « Incohérent : revoyez les comparaisons ») ; « Enregistrer » désactivé si incohérent ou sans droit ; dernière modification (qui, quand).
  - Page `/purchasing/supplier-ranking` **« Classement des fournisseurs »** : onglet « Par article » (article, nombre de fournisseurs, principal et sa note, meilleur et sa note, badge « Principal ≠ meilleur », filtre de ce badge, recherche, famille ; un clic ouvre le classement de l'article) ; onglet « Global » (rang, fournisseur, note /100, respect des prix, du délai, ponctualité, conformité, lignes reçues) ; lien vers « Pondération des critères ».
  - Fiche article, onglet « Fournisseurs et prix », section **« Classement des fournisseurs »**, **en tête de l'onglet** (avant les conditions d'achat et la courbe des prix) : rang, fournisseur, note /100, prix TND, délai (badge « annoncé »), ponctualité, conformité, notes par critère au survol, badges « Principal », « Sans historique », « Estimé » ; « Nommer principal » sur la première ligne quand elle n'est pas le principal (droit `change_supplieritem`) ; poids rappelés en tête.
- [ ] **Step 1: Écrire les tests** — `purchasing-ranking.test.tsx` (MSW) : changer une comparaison appelle `preview/` et affiche les nouveaux poids ; une matrice incohérente désactive « Enregistrer » ; le classement d'un article affiche « Sans historique » ; « Nommer principal » appelle `make-main/` puis recharge ; le filtre « Principal ≠ meilleur » envoie `mismatch=true` ; le magasinier ne voit pas « Nommer principal ».
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire pages, section, routes, menu, traductions ; `npm run api:types`.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `format:check`, `build`.**

---

### Task 6: Jeu de démonstration, documentation et vérifications finales

**Files:**
- Create: `backend/apps/purchasing/tests/test_seed_scoring.py`
- Modify: `backend/apps/purchasing/seed_tracking.py` (ou un `seed_scoring` enregistré après lui), `docs/conception/00-synthese.md` (E39, ligne du lot 10), `02-modele-de-donnees.md` § 14 (« Livré au lot 10.2 »), `03-api.md` § 14, `04-ecrans.md` § 3.10, `README.md`, `CLAUDE.md`

**Interfaces:**
- Produces: poids de démonstration de l'organisation (`PRICE:LEAD_TIME=2`, `PRICE:ON_TIME=1`, `PRICE:CONFORMITY=1/2`, `LEAD_TIME:ON_TIME=1/2`, `LEAD_TIME:CONFORMITY=1/3`, `ON_TIME:CONFORMITY=1/2` : conformité d'abord, délai en dernier), idempotent ; documentation : E39 ; README : écrans de la qualité, de l'historique des commandes de l'article, de la pondération et des classements, parcours acheteur et magasinier ; `CLAUDE.md` : lot 10.2 exécuté.
- [ ] **Step 1: Écrire `test_seed_scoring.py`** : poids enregistrés cohérents (`CR ≤ 0,10`), conformité en tête ; au moins un article dont le meilleur fournisseur n'est pas le principal ; au moins un fournisseur « Sans historique » ; deux passages identiques.
- [ ] **Step 2: Le voir échouer.**
- [ ] **Step 3: Écrire le jeu (ajuster au besoin les profils de fournisseurs du lot 10.1 pour obtenir ces cas) et la documentation.**
- [ ] **Step 4: Vérifications finales** : `pytest` complet ; ruff check et format ; `makemigrations --check` ; spectacular `--fail-on-warn` ; frontend `test`, `lint`, `typecheck`, `format:check`, `build` ; `migrate`, `seed_demo` deux fois ; `docker compose restart backend worker beat` ; essai de bout en bout par Vite (qualité d'un BC reçu avec refus, onglet Évaluation, historique des commandes d'un article acheté en euros avec ses coûts TND, pondération incohérente refusée puis cohérente enregistrée, classement d'un article, « Nommer principal », classement global).
