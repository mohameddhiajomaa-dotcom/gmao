# Phase 2A — Lot 11.3 : Politiques d'approvisionnement, réapprovisionnement et risques — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. S'exécute après les lots 11.1 (politique par article) et 11.2. Choix du 2026-11-10 : quatre politiques par article (**juste-à-temps**, **méthode calendaire**, **point de commande**, **à la demande**) ; le **juste-à-temps** se déclenche **sur les besoins planifiés** (pièces prévues sur les OT, plus tard les préventifs) moins le délai du fournisseur ; la DA générée par la **règle 9** **reste en brouillon** (l'acheteur ou le magasinier la vérifie et la soumet). Décision du plan, à confirmer : toutes les DA générées automatiquement (les quatre politiques et la règle 10) naissent en brouillon ; celle de la règle 10 est urgente et part avec une alerte de haute priorité.

**Goal:** Donner à chaque politique son comportement : point de commande (quantité fixe, date variable), méthode calendaire (date fixe, quantité variable jusqu'au niveau de recomplètement), juste-à-temps (commande calée sur la date de besoin des OT moins le délai), à la demande (achat du seul besoin non couvert d'un OT) ; calculer les seuils par magasin (stock de sécurité, point de commande, niveau de recomplètement, Poisson pour les faibles rotations, Wilson) que le magasinier applique ou force ; alerter et commander d'urgence une pièce vitale sous son stock de sécurité ; afficher les risques d'approvisionnement.

**Architecture:** Calculs en fonctions pures dans `inventory/services/replenishment.py` (bibliothèque standard), testés sur des jeux connus (D19) ; `ReplenishmentPolicy` par ligne de stock (seuils du magasin), la méthode venant de `classification.effective_policy(item)` (11.1). Le moteur `purchasing/services/auto_requests.py` crée les DA : après chaque mouvement ou réservation qui baisse le disponible (`on_commit`, point de commande et règle 10), à l'ajout d'une pièce d'OT (à la demande) et par une tâche quotidienne (méthode calendaire, juste-à-temps). La règle 11 est un sélecteur de `purchasing`.

**Tech Stack:** existant ; aucune dépendance nouvelle.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 10.4 (paramètres par article et par magasin, calcul assisté, Poisson, Wilson, méthodes au choix), § 11.4 (DA automatique, depuis un OT), § 11.8 (source unique, tableau de bord), règles 9, 10, 11 ; conception : [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 13 (`ReplenishmentPolicy`, notes D19) et tableau des règles ; [04-ecrans](../../conception/04-ecrans.md) § 3.9 (onglet Réapprovisionnement, propositions) et § 3.10 (risques) ; [00-synthese](../../conception/00-synthese.md) D19.

## Global Constraints

- SPEC 10.4 : « Paramètres par article et par magasin : stock min, stock max, stock de sécurité, point de commande. Calcul assisté : point de commande = consommation moyenne × délai fournisseur + stock de sécurité ; SS = z × σ × √L ; pour les pièces à faible rotation, approche basée sur la loi de Poisson ; quantité économique de Wilson en option : Q* = √(2DS/H). »
- Règle 9 : « Quand le stock disponible passe sous le point de commande, une DA est générée automatiquement, sauf si une DA est déjà ouverte. » Règle 10 : « Si le stock disponible d'une pièce vitale passe sous son stock de sécurité : une alerte de haute priorité est émise ; une DA urgente est créée vers le fournisseur principal. » Règle 11 : « Une pièce vitale à source unique apparaît dans le tableau de bord des risques d'approvisionnement. »
- D19 : « Le système propose, le magasinier applique ou force. Recalcul mensuel. » ; taux de service par criticité (vitale 99 %, importante 95 %, standard 90 %) ; faible rotation (demande moyenne sur le délai ≤ 5) → Poisson ; article stratégique : stock de sécurité ≥ 1.
- Quantités arrondies à l'unité supérieure pour les seuils proposés ; montants en TND à 3 décimales.
- Conventions des lots précédents (services seuls à écrire, droits par site, ruff + format, `makemigrations --check`, spectacular sans avertissement, types, i18n FR/EN, jeu idempotent sans e-mail, `docker compose restart backend worker beat`, essai par une vraie page servie par Vite ; ne jamais modifier le code ni ajouter de fichier de test pendant qu'une suite tourne).

## Comportement des quatre politiques (décisions du plan, à valider)

| Politique | Déclenchement | Quantité | Seuils calculés |
|---|---|---|---|
| **Point de commande** (date variable, quantité fixe) | Après un mouvement ou une réservation : disponible + en commande < point de commande (règle 9) | Wilson (sinon quantité fixe saisie, sinon jusqu'au stock max), au moins le minimum du fournisseur | SS = z × σ × √L ; point de commande = d × L + SS (Poisson si d × L ≤ 5) ; max = point de commande + quantité |
| **Méthode calendaire** (date fixe, quantité variable) | Chaque jour : date de revue atteinte (`last_reviewed_on` + période, 30 jours par défaut) | Niveau de recomplètement − (disponible + en commande), si positif | SS = z × σ × √(T + L) ; niveau de recomplètement = d × (T + L) + SS |
| **Juste-à-temps** | Chaque jour : pour une pièce prévue sur un OT approuvé, planifié ou en attente de pièces, date de besoin (début prévu) − délai − 2 jours ouvrés de marge atteinte, besoin non couvert | Le besoin non couvert de la pièce d'OT (prévu − sorti − réservé − disponible) | Aucun stock de sécurité (sauf article stratégique : 1) |
| **À la demande** | À l'ajout d'une pièce sur un OT approuvé ou planifié (ou à l'approbation de l'OT) : besoin non couvert par le stock | Le besoin non couvert | Aucun stock de sécurité (sauf article stratégique : 1) |

- **Règle 10** (toutes politiques) : pièce vitale, disponible < stock de sécurité > 0 → notification `SAFETY_STOCK` (« URGENT — … ») aux magasiniers, acheteurs et responsables maintenance du site, une seule fois tant que la ligne reste sous le seuil ; DA **urgente** d'origine `SAFETY_STOCK` vers le fournisseur principal, sauf DA urgente déjà ouverte.
- **DA déjà ouverte** (point de commande, calendaire) : ligne de DA brouillon, soumise ou approuvée pour l'article et le magasin, ou quantité en commande ; (juste-à-temps, à la demande) : DA ouverte liée à la pièce d'OT.
- **Toutes les DA automatiques naissent en brouillon**, une ligne, fournisseur souhaité = principal, date souhaitée = date de besoin (juste-à-temps, à la demande) ; origines `REORDER` (point de commande), `CALENDAR`, `JUST_IN_TIME`, `ON_DEMAND`, `SAFETY_STOCK` ; demandeur = responsable du magasin, sinon premier magasinier du site, sinon un administrateur.
- Paramètres de l'organisation (`settings["replenishment"]`) : taux de service par criticité, coût de passation 50 TND, taux de possession 20 % du CUMP par an, délai par défaut 14 j, seuil Poisson 5, période calendaire par défaut 30 j, marge juste-à-temps 2 jours ouvrés.

## Review Focus

- **DA en double** : deux sorties sous le point de commande, ou deux passages quotidiens, ne créent qu'une DA ; une pièce d'OT juste-à-temps ou à la demande n'a jamais deux DA ouvertes → tests tâches 3 et 4.
- **Calcul sur peu de données** : aucune consommation → SS 0 (1 si stratégique), pas de division par zéro ; délai inconnu → délai par défaut ; Poisson sans demande → 0 → tests tâche 1.
- **Réglage expert écrasé** : le recalcul mensuel met à jour les propositions, jamais les valeurs appliquées ni forcées ; changer la politique d'un article ne perd pas les valeurs forcées de ses magasins → tests tâche 2.
- **Juste-à-temps hors fenêtre** : rien avant la date de commande calculée ; un OT sans début prévu n'est pas traité ; un besoin couvert par le stock ou une réservation ne déclenche rien → tests tâche 4.
- **Alerte répétée ou source unique mal comptée** : une alerte par passage sous le seuil ; un fournisseur bloqué ou une condition inactive ne compte pas comme source → tests tâches 3 et 5.

## Hors périmètre de ce lot

- **Lot 12** : widgets de l'accueil (stock sous le point de commande, risques, DA automatiques à soumettre) ; livraison 2A.
- **Phase 2B** : besoins des préventifs (gammes et kits) dans le juste-à-temps.
- **Phase 3** : demandes de prix lancées depuis les risques, saisonnalité.

## Écarts à la conception (consignés à la tâche 7, écart E42)

1. Méthode portée par l'article (11.1) ; les seuils restent par ligne de stock ; méthodes `JUST_IN_TIME`, `CALENDAR`, `REORDER_POINT`, `ON_DEMAND` au lieu de `REORDER_POINT`, `PERIODIC_REVIEW`, `NONE`.
2. Méthode calendaire avec niveau de recomplètement calculé sur T + L ; juste-à-temps sur les besoins planifiés des OT ; à la demande sur le besoin non couvert d'un OT.
3. Toutes les DA automatiques en brouillon (choix de l'utilisateur pour la règle 9, étendu aux autres) ; origines `CALENDAR`, `JUST_IN_TIME`, `ON_DEMAND` ajoutées.
4. Alerte de haute priorité = notification `SAFETY_STOCK` ; pas de modèle `Alert`.
5. Risques d'approvisionnement livrés en 2A (règle 11) : sources uniques, pièces vitales sans fournisseur agréé, délais d'import > 60 jours.

## Structure des fichiers

```text
backend/apps/inventory/
├── models/replenishment.py                   # ReplenishmentPolicy
├── services/replenishment.py                 # calculs purs, propositions, appliquer, forcer
├── api/replenishment.py
└── tests/{test_replenishment_math,test_replenishment,test_replenishment_api}.py
backend/apps/purchasing/
├── services/auto_requests.py                 # quatre politiques, règle 10
├── selectors.py                              # supply_risks (règle 11)
├── seed_replenishment.py
└── tests/{test_auto_requests,test_jit_on_demand,test_supply_risks,test_seed_replenishment}.py
frontend/src/features/stock/{ReplenishmentTab,ProposalsPage}.tsx · replenishment.test.tsx
frontend/src/features/purchasing/SupplyRisksPage.tsx
```

---

### Task 1: Calculs (fonctions pures)

**Files:**
- Create: `backend/apps/inventory/services/replenishment.py` (calculs), `tests/test_replenishment_math.py`

**Interfaces:**
- Produces: `z_for(service_level)` (`NormalDist().inv_cdf`) ; `demand_stats(daily) -> (moyenne, écart-type)` (tous les jours, zéros compris) ; `safety_stock(z, sigma, days)` = z × σ × √days ; `reorder_point(daily_mean, lead, safety)` ; `order_up_to(daily_mean, period, lead, safety)` = d × (T + L) + SS ; `poisson_threshold(mean, service_level) -> int` (plus petit *s* tel que P(D ≤ s) ≥ taux de service ; 0 si moyenne nulle) ; `eoq(annual_demand, ordering_cost, holding_cost) -> float | None` ; `propose(*, policy, daily, lead_days, period_days, service_level, strategic, unit_cost, settings) -> dict` (`{daily_mean, sigma, lead_days, period_days, z, model, safety_stock, reorder_point, order_up_to, eoq, max_qty, explanation}` selon la politique ; arrondis à l'unité supérieure ; juste-à-temps et à la demande : SS 0 ou 1 si stratégique, pas de point de commande).

- [ ] **Step 1: Écrire les tests** — `test_replenishment_math.py` : `test_z_by_service_level` (0,99 → 2,326 ; 0,95 → 1,645 ; 0,90 → 1,282) ; `test_reorder_point_case_of_the_conception` (d 0,8, σ 0,6, L 21, 99 % → SS 7, point de commande 24) ; `test_poisson_for_low_rotation` (d 0,1, L 21, 95 % → 5) ; `test_poisson_without_demand_is_zero` ; `test_calendar_order_up_to_level` (d 0,8, σ 0,6, T 30, L 21, 95 % → SS = 1,645 × 0,6 × √51 ≈ 7,05 → 8 ; niveau = 0,8 × 51 + 7,05 ≈ 47,85 → 48) ; `test_eoq` (D 120, S 50, H 5 → 48,99) ; `test_just_in_time_and_on_demand_keep_no_safety_stock` (1 si stratégique) ; `test_explanation_reads_in_plain_words`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire les fonctions.**
- [ ] **Step 4: Les voir passer ; ruff.**

---

### Task 2: Seuils par magasin, propositions, appliquer et forcer

**Files:**
- Create: `backend/apps/inventory/models/replenishment.py`, `api/replenishment.py`, `tests/test_replenishment.py`, `tests/test_replenishment_api.py`, migration
- Modify: `services/replenishment.py`, `models/__init__.py`, `tasks.py` (+ `inventory.recompute_replenishment`, le 1er du mois à 05:00), `backend/config/settings/base.py` (beat, énumérations), `backend/config/api_v1.py`, `apps.py` (audit), `backend/apps/core/system_roles.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: tâche 1 ; `classification.effective_policy(item)` (11.1) ; sorties et retours ; délai du fournisseur principal (`purchasing.SupplierItem` rang 1, à l'appel), sinon délai total du tiers, sinon délai par défaut.
- Produces:
  - `ReplenishmentPolicy(BaseModel)` : `item_stock` (OneToOne), `min_qty`, `max_qty`, `safety_stock`, `reorder_point`, `order_up_to`, `review_period_days`, `order_qty_rule` (`EOQ`, `FIXED`, `UP_TO_MAX` ; défaut `EOQ`), `fixed_order_qty`, `eoq`, `service_level`, `demand_model` (`NORMAL`, `POISSON`), `computed` (JSON), `computed_at`, `is_manual`, `applied_by`, `applied_at`, `last_reviewed_on`, `safety_alert_at`.
  - `replenishment.recompute(item_stock, *, today=None)` (proposition selon la politique effective de l'article ; jamais les valeurs appliquées) ; `recompute_all(org=None)` ; `apply(policy, *, user)` ; `force(policy, *, user, **values)` (valeurs ≥ 0 ; max ≥ point de commande ≥ SS ; `is_manual=True`).
  - API : `GET /stock/{id}/replenishment/` (politique effective de l'article, valeurs appliquées, proposition, explication) ; `POST …/recompute/`, `…/apply/`, `PATCH …/` (forcer) ; dans `/stock/` : `supply_policy`, `reorder_point`, `safety_stock`, `below_reorder_point`, `below_safety_stock` (et filtres).
  - Droits : lecture avec le stock ; écriture (`change_replenishmentpolicy`) au magasinier et à l'administrateur.

- [ ] **Step 1: Écrire les tests** — `test_replenishment.py` : `test_recompute_uses_twelve_months_of_issues_net_of_returns` ; `test_lead_time_comes_from_the_main_supplier` (puis du tiers, puis 14 j) ; `test_service_level_by_criticality` ; `test_proposal_follows_the_item_policy` (point de commande, calendaire, juste-à-temps) ; `test_recompute_never_overwrites_applied_or_forced_values` ; `test_changing_the_item_policy_keeps_forced_values` ; `test_apply_and_force` ; `test_monthly_task`. `test_replenishment_api.py` : `test_storekeeper_applies_and_forces` ; `test_technician_reads_only` ; `test_stock_list_flags_lines_below_thresholds`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire modèle, migration, services, tâche, vues, droits ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `makemigrations --check` ; spectacular.**

---

### Task 3: Point de commande, méthode calendaire et règle 10

**Files:**
- Create: `backend/apps/purchasing/services/auto_requests.py`, `tests/test_auto_requests.py`
- Modify: `backend/apps/inventory/services/stock.py` (contrôle `on_commit` après un mouvement qui baisse le disponible), `backend/apps/work/services/parts_stock.py` (après une réservation), `backend/apps/purchasing/models/requests.py` (`RequestOrigin` + `CALENDAR`, `JUST_IN_TIME`, `ON_DEMAND` ; migration), `backend/apps/core/models/notifications.py` (`EventType.SAFETY_STOCK` ; migration `core`), `backend/apps/purchasing/tasks.py` (+ `purchasing.daily_replenishment`, chaque jour à 06:00), `backend/config/settings/base.py` (beat)

**Interfaces:**
- Produces:
  - `auto_requests.requester(warehouse) -> User` ; `auto_requests.has_open_request(item_stock) -> bool` ; `auto_requests.order_quantity(policy, item_stock) -> Decimal`.
  - `auto_requests.check(item_stock) -> PurchaseRequest | None` : politique **point de commande** (règle 9) et **règle 10** comme décrit ; idempotent, verrou sur la ligne de stock.
  - `auto_requests.calendar_review(today=None) -> int` : lignes en **méthode calendaire** dont la date de revue est atteinte → DA brouillon `CALENDAR` jusqu'au niveau de recomplètement si positif ; `last_reviewed_on` = aujourd'hui dans tous les cas.

- [ ] **Step 1: Écrire les tests** — `test_auto_requests.py` : `test_rule_09_reorder_point_creates_a_draft_request` ; `test_rule_09_no_second_request_while_one_is_open` ; `test_rule_09_quantity_on_order_counts_as_open` ; `test_rule_09_quantity_is_the_eoq_at_least_the_supplier_minimum` ; `test_rule_09_reservation_can_trigger` ; `test_rule_09_other_policies_are_ignored` ; `test_calendar_orders_up_to_the_level_on_its_review_day` ; `test_calendar_does_nothing_before_its_day_and_records_the_review` ; `test_rule_10_vital_item_below_safety_stock_alerts_and_requests_urgently` ; `test_rule_10_alert_once_until_back_above` ; `test_rule_10_no_second_urgent_request` ; `test_requester_falls_back` ; `test_checks_run_after_commit_only`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire le service, les branchements, les origines, l'événement, la tâche.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `makemigrations --check` ; spectacular.**

---

### Task 4: Juste-à-temps et approvisionnement à la demande

**Files:**
- Create: `backend/apps/purchasing/tests/test_jit_on_demand.py`
- Modify: `services/auto_requests.py`, `backend/apps/work/services/parts_stock.py` (à l'ajout ou à l'approbation : contrôle « à la demande » `on_commit`), `tasks.py` (la tâche quotidienne lance aussi le juste-à-temps)

**Interfaces:**
- Consumes: `purchasing.services.requests.from_work_order_part` (lot 9 : besoin non couvert, DA liée à la pièce) ; `classification.effective_policy` ; délai du fournisseur principal ; `apps.common.dates.add_business_days`.
- Produces:
  - `auto_requests.order_by_date(part, *, lead_days, margin_days) -> date | None` (début prévu de l'OT − délai − marge en jours ouvrés ; `None` sans début prévu).
  - `auto_requests.just_in_time(today=None) -> int` : pièces d'OT (approuvé, planifié, en attente de pièces) d'articles en **juste-à-temps**, date de commande atteinte, besoin non couvert, pas de DA ouverte liée → DA brouillon `JUST_IN_TIME`, date souhaitée = début prévu de l'OT.
  - `auto_requests.on_demand(part) -> PurchaseRequest | None` : article **à la demande** (ou non stocké) sur un OT approuvé ou planifié, besoin non couvert, pas de DA ouverte liée → DA brouillon `ON_DEMAND`, date souhaitée = début prévu de l'OT.

- [ ] **Step 1: Écrire les tests** — `test_jit_on_demand.py` : `test_jit_orders_on_the_computed_day_not_before` (début prévu dans 20 j, délai 10 j, marge 2 jours ouvrés) ; `test_jit_ignores_a_work_order_without_planned_start` ; `test_jit_ignores_a_covered_need` ; `test_jit_never_twice_for_a_part` ; `test_jit_request_wants_the_planned_start` ; `test_on_demand_part_on_an_approved_order_creates_a_draft_request` ; `test_on_demand_uses_the_stock_first` ; `test_on_demand_never_twice_for_a_part` ; `test_on_demand_ignores_a_draft_work_order`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire le juste-à-temps, l'à-la-demande et leurs branchements.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff.**

---

### Task 5: Propositions et risques d'approvisionnement (règle 11)

**Files:**
- Create: `backend/apps/purchasing/tests/test_supply_risks.py`
- Modify: `backend/apps/purchasing/selectors.py` (+ `supply_risks`), `backend/apps/purchasing/api/` (risques), `backend/apps/inventory/api/replenishment.py` (propositions, « Créer les DA »), `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `GET /replenishment/proposals/?warehouse&site&policy` : ce qui est à commander aujourd'hui selon chaque politique (sous le point de commande ; revue calendaire due ; juste-à-temps dans sa fenêtre ; besoin à la demande non couvert ; pièce vitale sous son stock de sécurité) : `{item_stock, item_code, item_name, criticality, policy, reason, warehouse_code, qty_available, qty_on_order, threshold, proposed_qty, needed_by, main_supplier_name, open_request: {id, code, status} | null, urgent}` ; `POST /replenishment/proposals/create-requests/` `{keys}` → DA brouillon regroupées par site et par origine pour les lignes sans DA ouverte (droit `purchasing.add_purchaserequest`).
  - `selectors.supply_risks(org, *, site_ids=None) -> dict` : `single_source`, `no_approved_supplier`, `long_lead_time` (> 60 j) ; `GET /supply-risks/` (lecture des achats).

- [ ] **Step 1: Écrire les tests** — `test_supply_risks.py` : `test_rule_11_vital_item_with_one_supplier_is_single_source` ; `test_rule_11_blocked_supplier_or_inactive_condition_does_not_count` ; `test_rule_11_non_vital_item_is_not_listed` ; `test_vital_item_without_approved_supplier` ; `test_long_import_lead_time` ; `test_proposals_cover_each_policy_with_its_reason` ; `test_create_requests_groups_by_site_and_skips_open_ones` ; `test_endpoint_rights`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire sélecteur et vues ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; spectacular.**

---

### Task 6: Écrans

**Files:**
- Create: `frontend/src/features/stock/ReplenishmentTab.tsx`, `ProposalsPage.tsx`, `frontend/src/features/purchasing/SupplyRisksPage.tsx`, `frontend/src/features/stock/replenishment.test.tsx`
- Modify: `frontend/src/features/items/ItemPage.tsx` (onglet « Réapprovisionnement »), `frontend/src/features/stock/{api.ts,StockPage.tsx}` (politique, badges et filtres), `frontend/src/router.tsx` (`/stock/proposals`, `/purchasing/supply-risks`), `frontend/src/components/layout/Sidebar.tsx`, `fixtures.ts`, locales FR/EN, `schema.ts`

**Interfaces:**
- Produces:
  - Fiche article, onglet **« Réapprovisionnement »** : politique de l'article (avec renvoi à la section « Classification et politique » pour la changer) ; par magasin : valeurs appliquées et **proposées** selon la politique, explication en clair, modèle (normal ou Poisson), Wilson, date du calcul ; « Recalculer », « Appliquer », « Forcer mes valeurs » ; badge « Valeurs forcées » ; pour le juste-à-temps et l'à-la-demande : les prochains besoins des OT et leur date de commande.
  - Page `/stock/proposals` **« Propositions de réapprovisionnement »** : regroupées par politique (point de commande, calendaire, juste-à-temps, à la demande, urgent), raison, quantité proposée, date souhaitée, fournisseur principal, DA ouverte en lien, cases et « Créer les DA ».
  - Page `/purchasing/supply-risks` **« Risques d'approvisionnement »** : sources uniques, sans fournisseur agréé, délais d'import longs ; lien vers la fiche article.
  - Page Stock : colonne « Politique », badges « Sous le point de commande » et « Sous le stock de sécurité », filtres.
- [ ] **Step 1: Écrire les tests** — `replenishment.test.tsx` (MSW) : l'onglet affiche l'explication (« z = 2,33 ») et « Appliquer » envoie `POST …/apply/` ; « Forcer mes valeurs » refuse un point de commande sous le stock de sécurité ; un article juste-à-temps montre ses prochains besoins ; « Créer les DA » envoie les lignes cochées ; une ligne avec DA ouverte n'a pas de case ; la page des risques liste la source unique ; le technicien ne voit pas « Appliquer ».
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire écrans, routes, menu, traductions ; `npm run api:types`.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `format:check`, `build`.**

---

### Task 7: Jeu de démonstration, documentation et vérifications finales

**Files:**
- Create: `backend/apps/purchasing/seed_replenishment.py`, `tests/test_seed_replenishment.py`
- Modify: `apps.py` (seeder après les inventaires), `docs/conception/00-synthese.md` (E42, ligne du lot 11), `02-modele-de-donnees.md` § 13 et tableau des règles, `03-api.md`, `04-ecrans.md`, `README.md`, `CLAUDE.md`

**Interfaces:**
- Produces: `seed_replenishment(org) -> str`, idempotent (rien si un seuil existe) : propositions calculées et appliquées pour toutes les lignes stockées, deux lignes forcées ; politiques et moteur évalués une fois : au moins une DA brouillon pour chacune des quatre politiques et une DA urgente `SAFETY_STOCK` avec son alerte (au plus 15 DA automatiques : au-delà, les lignes restent sans seuils appliqués) ; un OT planifié dont une pièce juste-à-temps entre dans sa fenêtre ; au moins une pièce vitale à source unique. Documentation : E42 ; README : écrans, parcours magasinier (appliquer, forcer, propositions) et acheteur (DA automatiques à soumettre, risques) ; `CLAUDE.md` : lot 11 exécuté.
- [ ] **Step 1: Écrire `test_seed_replenishment.py`** : deux passages identiques ; une DA brouillon par politique et une urgente ; au plus 15 DA automatiques ; une source unique ; aucun e-mail.
- [ ] **Step 2: Le voir échouer.**
- [ ] **Step 3: Écrire le jeu et la documentation.**
- [ ] **Step 4: Vérifications finales** : `pytest` complet ; ruff check et format ; `makemigrations --check` ; spectacular ; frontend `test`, `lint`, `typecheck`, `format:check`, `build` ; `migrate`, `seed_demo` deux fois ; `docker compose restart backend worker beat` ; essai de bout en bout par Vite (une sortie qui passe sous le point de commande crée une DA brouillon, une seconde non ; revue calendaire ; pièce juste-à-temps d'un OT planifié ; pièce à la demande ajoutée à un OT approuvé ; pièce vitale sous son stock de sécurité : alerte et DA urgente ; propositions et « Créer les DA » ; risques).
