# Phase 2A — Lot 12.2 : Widgets stock et achats, livraison de la phase 2A — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit** (le dossier n'est pas un dépôt Git). S'exécute après le lot 12.1 et sa validation. Ce plan termine la phase 2A.

**Goal:** Donner au magasinier, à l'acheteur, au responsable maintenance et à la direction les widgets d'accueil de la phase 2A : stock sous les seuils, arrivées attendues, inventaires à faire, DA à traiter, DA à approuver, commandes en retard ou à risque, risques d'approvisionnement, livraisons à temps. Puis livrer la phase 2A : jeu de démonstration complet, README de fin de phase, conception à jour, vérifications de bout en bout par rôle.

**Architecture:** Les widgets suivent le registre existant (`analytics/widgets.py`, E35, E43) : chaque widget a un code, un titre, une fonction `(user, filters) -> {code, total, items, values}`, une condition d'accès et des champs de filtre. Les fonctions des huit nouveaux widgets vivent dans `analytics/widgets_supply.py`, importé par le registre. Elles réutilisent les sélecteurs existants : `purchasing.selectors.tracked_lines` et `supply_risks`, `purchasing.services.approvals.can_approve`, `purchasing.services.quality._receipt_lines` et `_receipt_metrics` (rendus publics), et les seuils de `/stock/`. Côté écran, `WidgetCard` apprend quatre nouveaux types d'éléments et leurs « Voir tout ».

**Tech Stack:** existant ; aucune dépendance nouvelle.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 14 (« widgets : mes OT, OT en retard, approbations en attente, stock bas, PM de la semaine, habilitations à renouveler, commandes en retard ») ; conception : [04-ecrans](../../conception/04-ecrans.md) § 3.1 (widgets par rôle : Magasinier « Stock sous le point de commande et sous le stock de sécurité, réservations à préparer, arrivées attendues, inventaires à faire » ; Acheteur « DA à traiter, commandes en retard ou à risque, demandes de prix en cours, sources uniques » ; Responsable maintenance « approbations en attente (OT, DA, paramètres critiques) » ; Direction « livraisons fournisseurs à temps, risques d'approvisionnement ») ; [00-synthese](../../conception/00-synthese.md) § 5.3 (lot 12), E35, E43.

## Global Constraints

- Format commun des widgets (E35) : `{code, total, items, values}`, 10 éléments au plus ; valeurs en « % » pour un ratio de 0 à 1, « TND » ou sans unité.
- Les cartes partagées ont le bouton « ▼ Filtre » (E43) : chaque nouveau widget déclare ses champs. Un widget sans machine n'offre que `site` (et `period` pour les livraisons à temps).
- Mêmes définitions que les écrans du lot 11.3 (retours du 2026-11-16) : « sous le point de commande » = disponible + en commande < point de commande ; « sous le stock de sécurité » = disponible < stock de sécurité.
- Les modèles par rôle s'appliquent sans casser les dispositions enregistrées : une disposition personnelle garde ses choix, et les widgets du modèle qu'elle n'a pas s'ajoutent visibles. Une vue nommée active les reçoit masqués (`analytics.services.dashboard`, inchangé).
- Conventions des lots précédents (droits par site, ruff + format, spectacular sans avertissement, `npm run api:types`, i18n FR/EN, jeu idempotent sans e-mail, `docker compose restart backend worker beat`, ne jamais modifier le code ni ajouter de fichier de test pendant qu'une suite tourne).

## Les widgets (décisions du plan, à valider)

| Code | Titre | Accès | Éléments (10 au plus) | Valeurs | « Voir tout » |
|---|---|---|---|---|---|
| `stock_alerts` | Stock sous les seuils | `inventory.view_itemstock` | Lignes sous le stock de sécurité (pièces vitales d'abord), puis sous le point de commande ; `Disponible 2 · PC 5 · MAG-P` | Sous le stock de sécurité ; sous le point de commande | `/stock?below_reorder_point=true` |
| `expected_receipts` | Arrivées attendues | `purchasing.view_receipt` | Lignes de BC ouvertes attendues d'ici 7 jours ou en retard, par date ; reste à recevoir, fournisseur | En retard ; cette semaine | `/stock/receptions` |
| `counts_to_do` | Inventaires à faire | `inventory.view_stockcount` | Inventaires brouillon, en cours ou comptés (à valider), par date | Lignes dues au tournant | `/stock/counts` |
| `purchase_requests_to_process` | DA à traiter | `purchasing.change_purchaserequest` | DA automatiques en brouillon et DA approuvées sans BC, urgentes d'abord | Brouillons automatiques ; approuvées à commander | `/purchasing/requests` |
| `purchase_request_approvals` | DA à approuver | titulaire d'un niveau d'approbation (`approvals.holders`) | DA soumises que l'utilisateur peut approuver à leur niveau courant (`approvals.can_approve`) | — | `/purchasing/requests` |
| `late_orders` | Commandes en retard ou à risque | `purchasing.view_purchaseorder` | Lignes de BC `late_days > 0` ou `is_at_risk`, les plus en retard d'abord | En retard ; à risque | `/purchasing/tracking` |
| `supply_risks` | Risques d'approvisionnement | `purchasing.view_supplieritem` | Pièces vitales à source unique, puis sans fournisseur agréé | Sources uniques ; sans fournisseur agréé ; délais longs | `/purchasing/supply-risks` |
| `supplier_on_time` | Livraisons fournisseurs à temps | `purchasing.view_receipt` | — | Ponctualité (%) ; conformité (%) ; lignes reçues ; période par défaut 12 mois glissants | `/purchasing/supplier-ranking` |

Modèles par rôle (ajouts en gras) :
- Magasinier : **`stock_alerts`**, `parts_to_prepare`, **`expected_receipts`**, **`counts_to_do`** ;
- Acheteur : **`purchase_requests_to_process`**, **`late_orders`**, **`supply_risks`** (le message d'attente disparaît) ;
- Responsable maintenance : **`purchase_request_approvals`** juste après `pending_approvals` ;
- Direction : **`supplier_on_time`**, **`supply_risks`** à la suite.

Demandes de prix (phase 3), paramètres critiques (2B) et habilitations (2B) restent hors périmètre.

## Review Focus

- **Fuite entre sites** : un magasinier d'un seul site ne voit ni les lignes, ni les BC, ni les inventaires, ni les DA d'un autre site, dans les éléments comme dans les totaux → un test par widget dans la tâche 1 ou 2 (`test_<code>_is_limited_to_readable_sites`).
- **Widget vide ou sans données** (organisation neuve, aucune réception sur la période) : `total` 0, valeurs `null` et pas d'erreur. Ponctualité sans réception → `null`, jamais 0 % → tests tâches 1 et 2.
- **Requêtes qui grossissent** : l'accueil d'un acheteur avec 50 lignes de BC ouvertes reste en un nombre fixe de requêtes par widget → `test_supply_widgets_query_count` (tâche 2).
- **Disposition existante** : un magasinier qui a déjà une disposition enregistrée voit les nouveaux widgets de son modèle ajoutés, visibles, sans perdre ses choix → `test_saved_layout_receives_the_new_role_widgets` (tâche 3).
- **Lien d'un élément** : chaque type d'élément ouvre la bonne fiche (pièce, DA, BC, inventaire) et non l'OT (le type `item` des pièces à préparer mène à l'OT) → tests tâche 3.

---

### Task 1: Widgets du magasinier

**Files:**
- Create: `backend/apps/analytics/widgets_supply.py`, `backend/apps/analytics/tests/test_supply_widgets.py`
- Modify: `backend/apps/analytics/widgets.py` (registre, `ROLE_DEFAULTS["storekeeper"]`), `backend/apps/inventory/selectors.py` (créer s'il manque : `below_thresholds(queryset)`, avec les annotations et filtres utilisés par `/stock/`, déplacés depuis `inventory/api/stock.py` qui les importe ensuite), `backend/apps/inventory/services/counts.py` (rendre public `due_lines(warehouse)` = l'actuel `_candidates`)

**Interfaces:**
- Consumes: `Widget`, `_result`, `_value`, `_site_ids`, `LIMIT` de `analytics/widgets.py` ; `purchasing.selectors.tracked_lines` (lot 10.1) ; `CountStatus`, `OPEN_STATUSES`.
- Produces:
  - `inventory.selectors.below_thresholds(queryset) -> QuerySet[ItemStock]` : annote `effective_reorder_point`, `effective_safety_stock`, `is_below_reorder_point`, `is_below_safety_stock` ; utilisé par `/stock/` et le widget (mêmes résultats qu'avant pour `/stock/`).
  - `widgets_supply.stock_alerts(user, filters)`, `expected_receipts(user, filters)`, `counts_to_do(user, filters)` au format commun. Nouveaux types d'éléments : `spare_part` (id = article), `purchase_order` (id = BC), `stock_count` (id = inventaire). `state` : `SAFETY` / `REORDER` (couleurs `red` / `amber`), `overdue` pour une arrivée en retard.

- [ ] **Step 1: Écrire les tests** — `test_supply_widgets.py` : `test_stock_alerts_lists_safety_first_then_reorder_point` (pièce vitale sous le SS en tête ; valeurs 1 et 2) ; `test_stock_alerts_is_limited_to_readable_sites` ; `test_expected_receipts_within_seven_days_or_late` (une ligne à J+3, une en retard marquée `overdue`, une à J+10 absente, une ligne soldée absente) ; `test_expected_receipts_is_limited_to_readable_sites` ; `test_counts_to_do_lists_open_counts_and_due_lines` ; `test_counts_to_do_is_limited_to_readable_sites` ; `test_storekeeper_default_layout` (ordre du modèle) ; `test_empty_organisation_gives_zero_totals`. Et dans `inventory/tests/test_replenishment_api.py`, les tests des filtres `below_reorder_point` et `below_safety_stock` restent verts.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire le sélecteur, les trois widgets, le registre et le modèle.**
- [ ] **Step 4: Les voir passer ; suites `apps/analytics apps/inventory` ; ruff.**

---

### Task 2: Widgets de l'acheteur, du responsable et de la direction

**Files:**
- Modify: `backend/apps/analytics/widgets_supply.py`, `widgets.py` (registre, `ROLE_DEFAULTS` buyer, maintenance_manager, management), `backend/apps/purchasing/services/quality.py` (rendre publics `receipt_lines` et `receipt_metrics`, appelants mis à jour), `backend/apps/analytics/tests/test_supply_widgets.py`

**Interfaces:**
- Consumes: `seed_replenishment.AUTO_ORIGINS` (à déplacer dans `purchasing/models/requests.py` comme `AUTO_ORIGINS`, importé par le jeu) ; `approvals.holders(rule, site_id)`, `approvals.can_approve(user, request)`, `approvals.rules_for(org)` ; `selectors.tracked_lines(queryset)`, `selectors.supply_risks(org, site_ids=…)` ; `quality.receipt_lines(start=, end=, site_ids=)`, `quality.receipt_metrics(rows)`.
- Produces: `purchase_requests_to_process`, `purchase_request_approvals`, `late_orders`, `supply_risks_widget`, `supplier_on_time` au format commun ; type d'élément `purchase_request` (id = DA). `purchase_request_approvals` est accessible si l'utilisateur détient le rôle d'au moins une règle d'approbation sur un site. Pour `supplier_on_time`, période = filtre de la carte, sinon 12 mois glissants jusqu'à aujourd'hui.

- [ ] **Step 1: Écrire les tests** — `test_requests_to_process_shows_automatic_drafts_and_approved_without_order` (une DA manuelle en brouillon absente ; urgente en tête ; valeurs) ; `test_request_approvals_only_at_my_level` (DA de niveau 2 absente pour un approbateur de niveau 1) ; `test_late_orders_late_then_at_risk` ; `test_supply_risks_widget_counts` ; `test_supplier_on_time_rates_and_empty_period_is_null` ; `test_<code>_is_limited_to_readable_sites` pour chacun ; `test_buyer_manager_and_management_default_layouts` ; `test_supply_widgets_query_count` (10 puis 50 lignes de BC ouvertes : même nombre de requêtes pour `late_orders` et `expected_receipts`).
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire les widgets, les modèles par rôle ; rendre publiques les fonctions de qualité.**
- [ ] **Step 4: Les voir passer ; suite backend complète ; ruff ; spectacular (le schéma des widgets reste générique ; régénérer `schema.yml` si l'énumération des codes y figure).**

---

### Task 3: Accueil

**Files:**
- Modify: `frontend/src/features/home/WidgetCard.tsx` (`SEE_ALL`, lien selon le type), `dashboard-api.ts` (type `WidgetItem.kind`), `home.test.tsx`, locales FR/EN (titres courts et libellés des valeurs si traduits côté écran), `frontend/src/api/schema.d.ts`
- Modify (backend test): `backend/apps/analytics/tests/test_dashboard.py` (`test_saved_layout_receives_the_new_role_widgets`)

**Interfaces:**
- Consumes: types d'éléments `spare_part` → `/items/$itemId` ; `purchase_request` → `/purchasing/requests/$requestId` ; `purchase_order` → `/purchasing/orders/$orderId` ; `stock_count` → `/stock/counts/$countId` ; « Voir tout » du tableau des widgets, avec la recherche `below_reorder_point: true` pour `stock_alerts`.

- [ ] **Step 1: Écrire les tests** — `home.test.tsx` (MSW) : la carte « Stock sous les seuils » mène à la fiche de la pièce, et son « Voir tout » à `/stock` filtré ; « DA à traiter » mène à la DA ; « Commandes en retard ou à risque » mène au BC ; « Inventaires à faire » mène à l'inventaire ; « Livraisons fournisseurs à temps » affiche « 92 % » ; l'acheteur ne voit plus le message d'attente. Backend : `test_saved_layout_receives_the_new_role_widgets`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire les liens, les « Voir tout », les traductions ; `npm run api:types`.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `format:check`, `build`.**

---

### Task 4: Livraison de la phase 2A

**Files:**
- Create: `backend/apps/analytics/tests/test_demo_supply.py`
- Modify: `README.md` (récapitulatif de la phase 2A, lancement, comptes de démonstration, parcours par rôle, ce qui reste), `docs/conception/00-synthese.md` (E45, lot 12 livré, « Phase 2A livrée »), `04-ecrans.md` § 3.1 (« Livré en phase 2A »), `03-api.md`, `CLAUDE.md` (lot 12 exécuté, phase 2A livrée en attente de validation), `tools/obsidian/build_graph.py` (statuts) puis régénération du graphe

**Interfaces:**
- Produces: un jeu complet qui remplit chaque nouveau widget pour son rôle de démonstration.

- [ ] **Step 1: Écrire `test_demo_supply.py`** : après tous les seeders (ordre de `seed_demo`), `stock_alerts`, `expected_receipts`, `counts_to_do` du magasinier, `purchase_requests_to_process`, `late_orders`, `supply_risks` de l'acheteur, `purchase_request_approvals` du responsable et `supplier_on_time` de la direction ont tous `total > 0` (ou une ponctualité non nulle).
- [ ] **Step 2: Le voir échouer ou passer.** S'il passe dès le départ, le jeu remplit déjà les widgets : le noter dans le registre. S'il échoue, compléter le jeu du lot concerné (par exemple une DA soumise au niveau du responsable) sans changer les totaux vérifiés par les tests des jeux existants.
- [ ] **Step 3: Écrire la documentation de fin de phase.**
  - README : ce que la phase 2A apporte, lot par lot (8 à 12). Pour chaque rôle de démonstration (magasinier, acheteur, technicien, responsable, direction), un parcours en cinq à huit étapes avec les pages à ouvrir.
  - « Ce qui reste », trois listes : la phase 2B, la phase 3, et les questions ouvertes (question 16 du lot 11.2 : masquer le solde pendant un comptage).
  - Les petits défauts laissés de côté, repris des registres des lots 8 à 12.
- [ ] **Step 4: Vérifications finales.**
  - Tests et contrôles : `pytest` complet ; ruff check et format ; `makemigrations --check` ; spectacular. Frontend : `test`, `lint`, `typecheck`, `format:check`, `build`.
  - Jeu et services : `migrate`, `seed_demo` deux fois (résumés identiques) ; `docker compose restart backend worker beat`.
  - Essai de bout en bout par Vite, pour chaque compte de démonstration : connexion, accueil chargé avec ses widgets, et le premier élément de chaque nouvelle carte ouvre la bonne fiche.
