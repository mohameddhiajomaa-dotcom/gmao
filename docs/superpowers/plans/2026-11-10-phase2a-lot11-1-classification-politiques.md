# Phase 2A — Lot 11.1 : Classification multicritère des articles et politiques d'approvisionnement — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Lot 10 validé le 2026-11-10 (« Lot 11 »). Demande du 2026-11-10 : « pas une simple classification ABC mais une approche plus moderne et plus approfondie » ; « ajouter à chaque article sa politique d'approvisionnement (le juste-à-temps, la méthode calendaire, le point de commande, l'approvisionnement à la demande) » ; inventaire paramétrable par article. Choix du 2026-11-10 : classification **multicritère pondérée par AHP** (classes A/B/C d'importance), **croisée avec XYZ** (régularité de la demande) **et FSN** (rapide, lente, sans mouvement) en segments ; politique **par article, proposée d'après le segment**, confirmée ou changée par le magasinier, les seuils restant calculés par magasin (lot 11.3) ; **fréquence de comptage par article** (lot 11.2). Lot 11 en trois plans : 11.1 classification et politiques ; 11.2 inventaires ; 11.3 approvisionnement.

**Goal:** Classer chaque article par une note multicritère (valeur consommée, criticité de la pièce, criticité des machines qui l'utilisent, délai, risque fournisseur, substituabilité) aux poids fixés par comparaisons par paires (AHP), le croiser avec la régularité de sa demande (XYZ) et sa fréquence de mouvement (FSN), et en déduire un segment (ex. `A-X-F`), une politique d'approvisionnement proposée et une fréquence de comptage proposée, que le magasinier confirme ou change article par article.

**Architecture:** Les fonctions AHP pures passent dans `apps/common/ahp.py` (critères en paramètre), partagées par la pondération des fournisseurs (lot 10.2) et celle des articles. Dans `inventory` : `ItemScoring` (poids, un par organisation), `ItemClassification` (résultat du calcul mensuel, un par article), et sur `Item` les choix de l'utilisateur (`supply_policy`, `count_frequency_days`). `services/classification.py` calcule à partir des mouvements, des nomenclatures, des équivalences et des conditions d'achat (lues à l'appel, sans dépendance de modèle vers `purchasing`).

**Tech Stack:** existant ; aucune dépendance nouvelle.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 10.1 (criticité, type stratégique, mode de gestion), § 10.4 (méthodes de réapprovisionnement), § 10.7 (classes ABC croisées avec la criticité, rotation, stock dormant) ; conception : [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 13 ; [00-synthese](../../conception/00-synthese.md) D19 et § 5.3 ; lot 10.2 (AHP des fournisseurs, E39).

## Global Constraints

- SPEC 10.7 : « Classes ABC (valeur consommée), croisées avec la criticité. Taux de rotation, stock dormant (aucun mouvement depuis X mois). »
- SPEC 10.1 : criticité « vitale / importante / standard » ; type « stratégique (stock de sécurité obligatoire même à faible rotation), consommable ou réparable » ; « stockée ou non stockée (achat à la demande) ».
- Demande de l'utilisateur (2026-11-10) : quatre politiques d'approvisionnement : **juste-à-temps**, **méthode calendaire**, **point de commande**, **approvisionnement à la demande**.
- AHP : échelle de Saaty 1/9 à 9 ; poids = vecteur propre principal ; `CR = CI / RI(n)` (`RI(6) = 1,24`) ; refus si `CR > 0,10`.
- Fenêtre d'analyse : 12 mois glissants ; montants en TND à 3 décimales.
- Matrice : stock et catalogue — Magasinier et Administrateur Tout ; Resp. maint., Méthodes, Acheteur, Direction L.
- Conventions des lots précédents (services seuls à écrire, ruff + format, `makemigrations --check`, spectacular sans avertissement, types, i18n FR/EN, graphique doublé d'un tableau, jeu idempotent, `docker compose restart backend worker beat`, essai par une vraie page servie par Vite ; ne jamais modifier le code ni ajouter de fichier de test pendant qu'une suite tourne).

## Définitions (décisions du plan, à valider)

- **Critères de la note** (chaque note de critère entre 0 et 1, 1 = article plus important à surveiller) :
  - `VALUE` valeur consommée sur 12 mois (sorties − retours, au coût) : rang centile parmi les articles stockés (robuste aux très grandes valeurs) ;
  - `CRITICALITY` criticité de l'article : vitale 1 ; importante 0,6 ; standard 0,2 ; +0,2 pour un article stratégique (plafond 1) ;
  - `ASSET_CRITICALITY` criticité la plus haute des machines qui l'utilisent (nomenclatures) : A 1 ; B 0,6 ; C 0,2 ; aucune 0 ;
  - `LEAD_TIME` délai du fournisseur principal (sinon délai total du tiers) : délai / plus long délai ;
  - `SUPPLY_RISK` fournisseurs actifs non bloqués : 0 → 1 ; 1 → 0,8 ; 2 → 0,4 ; 3 et plus → 0,1 ;
  - `SUBSTITUTABILITY` équivalents : aucun → 1 ; partiel seulement → 0,5 ; un équivalent total → 0.
- **Classes d'importance** : note = Σ poids × note de critère ; A = les 20 % d'articles les mieux notés, B les 30 % suivants, C le reste (`settings["item_classes"]`).
- **XYZ** (régularité, sur la consommation mensuelle des 12 mois) : coefficient de variation ≤ 0,5 → X ; ≤ 1,0 → Y ; au-delà ou aucune consommation → Z.
- **FSN** (fréquence) : consommé au moins 6 mois sur 12 → F ; 1 à 5 mois → S ; aucun → N.
- **Segment** : `classe-XYZ-FSN`, ex. `A-X-F`.
- **Politique proposée**, dans cet ordre :
  1. sans mouvement (N) : pièce vitale ou stratégique → point de commande ; sinon → à la demande ;
  2. pièce non vitale, délai ≤ 7 jours et au moins 60 % de la consommation sortie pour des OT planifiés → juste-à-temps ;
  3. demande erratique (Z) : classe A ou pièce vitale → point de commande ; sinon → à la demande ;
  4. demande régulière et fréquente (X et F) → méthode calendaire ;
  5. sinon → point de commande.
- **Fréquence de comptage proposée** : A 30 jours ; B 90 ; C 180 ; sans mouvement 365 ; une pièce vitale au plus 90.
- Chaque proposition porte sa **raison en clair** (« demande régulière (CV 0,32) et fréquente (11 mois sur 12) → méthode calendaire »).

## Review Focus

- **Article sans historique** : aucune consommation, aucun fournisseur, aucune machine → notes définies (pas de division par zéro), classe C, `Z`, `N`, politique « à la demande » sauf pièce vitale ou stratégique → tests tâches 2 et 3.
- **Choix de l'utilisateur écrasé** : le recalcul mensuel met à jour les propositions, jamais la politique ni la fréquence choisies ; « Confirmer les propositions » ne touche que les articles cochés → tests tâche 3.
- **Pondération incohérente** : refusée (`CR > 0,10`), poids inchangés ; la pondération des fournisseurs du lot 10.2 continue de marcher après le déplacement des fonctions AHP → tests tâche 1.
- **Égalités de note** : le découpage A/B/C en centiles reste stable et déterministe (départage par valeur consommée puis code) → tests tâche 2.
- **Droits** : seul qui gère le stock (magasinier, administrateur) change les poids, confirme ou change une politique → tests tâches 1 et 3.

## Hors périmètre de ce lot

- **11.2** : inventaires (tournants selon la fréquence de chaque article, annuel, à la demande), comptage, validation des écarts.
- **11.3** : comportement des quatre politiques (DA du point de commande, de la méthode calendaire, du juste-à-temps et de l'approvisionnement à la demande), calcul des seuils par magasin (D19), règles 9 à 11.
- **Phase 3** : analyses avancées (taux de rotation détaillé, stock dormant en valeur, pièces obsolètes), saisonnalité.

## Écarts à la conception (consignés à la tâche 5, écart E40)

1. Classification par article (et non par ligne de stock) : note multicritère AHP + XYZ + FSN en segments, au lieu d'un ABC sur la seule valeur consommée.
2. Politique d'approvisionnement portée par l'article (`Item.supply_policy` : `JUST_IN_TIME`, `CALENDAR`, `REORDER_POINT`, `ON_DEMAND`), proposée par la classification, confirmée par l'utilisateur ; les seuils par magasin restent dans `ReplenishmentPolicy` (11.3).
3. Fonctions AHP déplacées dans `apps/common/ahp.py`, critères en paramètre.

## Structure des fichiers

```text
backend/apps/common/ahp.py · tests/test_ahp_math.py
backend/apps/purchasing/services/ahp.py      # s'appuie sur apps.common.ahp (API inchangée)
backend/apps/inventory/
├── models/classification.py                  # ItemScoring, ItemClassification
├── services/classification.py
├── api/classification.py
├── tasks.py                                  # classement mensuel
├── seed_classification.py
└── tests/{test_item_scoring,test_classification,test_policies,test_seed_classification}.py
frontend/src/features/purchasing/ScoringPage.tsx  # rendue générique (critères en paramètre)
frontend/src/features/stock/
├── ClassificationPage.tsx · ItemScoringPage.tsx · ItemPolicySection.tsx
└── classification.test.tsx
```

---

### Task 1: AHP partagé et pondération des critères des articles

**Files:**
- Create: `backend/apps/common/ahp.py`, `backend/apps/common/tests/test_ahp_math.py`, `backend/apps/inventory/models/classification.py` (`ItemScoring`), `api/classification.py`, `tests/test_item_scoring.py`, migration
- Modify: `backend/apps/purchasing/services/ahp.py` (s'appuie sur `apps.common.ahp`), `backend/apps/inventory/models/__init__.py`, `apps.py` (audit), `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `apps.common.ahp` : `pairs(criteria) -> tuple[str, ...]` ; `normalize(comparisons, criteria) -> dict` ; `matrix(comparisons, criteria) -> list[list[float]]` ; `weights(table) -> (list[float], float)` ; `consistency(table, vector, lambda_max) -> float` ; `evaluate(comparisons, criteria) -> {weights, consistency_ratio, consistent}` ; `RANDOM_INDEX` jusqu'à 9 critères.
  - `purchasing.services.ahp` garde ses noms (`CRITERIA`, `PAIRS`, `matrix`, `evaluate`, `current`, `save`) en appelant `apps.common.ahp`.
  - `ItemScoring(BaseModel)` : `organisation` (OneToOne), `comparisons`, `weights`, `consistency_ratio` ; `classification.CRITERIA = ("VALUE", "CRITICALITY", "ASSET_CRITICALITY", "LEAD_TIME", "SUPPLY_RISK", "SUBSTITUTABILITY")` ; `classification.current_scoring(org)` (créée à égalité : 1/6 chacun) ; `classification.save_scoring(org, comparisons, *, user)` (refus `inconsistent`).
  - API `GET · PUT /item-scoring/`, `POST /item-scoring/preview/` (même forme que `/supplier-scoring/`) ; lecture avec la lecture du catalogue, écriture (`change_itemscoring`) avec un rôle sur tous les sites (magasinier, administrateur).

- [ ] **Step 1: Écrire les tests** — `test_ahp_math.py` : matrice cohérente à 6 critères (poids 0,4 / 0,2 / 0,1 / 0,1 / 0,1 / 0,1 : rapports 2, 4 et 1, tous sur l'échelle de Saaty) rendue à 1e-6 avec CR 0 ; `RI(6) = 1,24` ; valeur hors échelle refusée. `test_item_scoring.py` : `test_default_item_weights_are_equal` ; `test_inconsistent_item_weights_are_refused` ; `test_storekeeper_saves_item_weights` (200) ; `test_buyer_reads_item_weights_only` (403 en écriture) ; la suite `purchasing/tests/test_ahp.py` du lot 10.2 reste verte.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire le module commun, le modèle, la migration, les vues, les droits ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `makemigrations --check` ; spectacular.**

---

### Task 2: Classification multicritère, XYZ, FSN et segments

**Files:**
- Create: `backend/apps/inventory/services/classification.py`, `tests/test_classification.py`
- Modify: `models/classification.py` (+ `ItemClassification`, migration), `tasks.py` (+ `inventory.classify_items`, le 1er du mois à 04:30), `backend/config/settings/base.py` (beat, énumérations), `api/classification.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: `ItemScoring` (tâche 1) ; mouvements de stock ; `assets.BomLine` + `Asset.criticality` ; `ItemEquivalence` ; `purchasing.SupplierItem` (importé à l'appel).
- Produces:
  - `ItemClassification(BaseModel)` : `item` (OneToOne), `values` (JSON : valeur consommée, criticités, délai, fournisseurs, équivalents, consommation mensuelle, part planifiée), `scores` (JSON par critère), `score` (Decimal 6,4), `importance` (`A`, `B`, `C`), `xyz` (`X`, `Y`, `Z`), `fsn` (`F`, `S`, `N`), `segment` (« A-X-F »), `proposed_policy`, `proposed_count_days`, `reason` (texte), `computed_at`.
  - `classification.criteria_values(org, *, today) -> dict[item_id, dict]` (une passe par source de données) ; `classification.score_items(values, weights) -> dict[item_id, (score, scores)]` ; `classification.importance_classes(scores, settings) -> dict[item_id, str]` (centiles 20 % / 30 % / 50 %, départage par valeur consommée puis code) ; `classification.xyz(monthly: list[Decimal]) -> str` ; `classification.fsn(monthly) -> str` ; `classification.classify(org, *, today=None) -> dict` (écrit les `ItemClassification` des articles stockés et non stockés actifs, renvoie les comptes par classe, XYZ, FSN).
  - API : `GET /item-classifications/` (filtres `importance`, `xyz`, `fsn`, `segment`, `policy_mismatch`, `search`, `category` ; champs : article, criticité, note, classes, segment, politique proposée et choisie, fréquence proposée et choisie, raison) ; `GET /item-classifications/matrix/` (importance × XYZ : nombre et valeur consommée ; et répartition FSN) ; `POST /item-classifications/recompute/` (droit `change_itemscoring`).

- [ ] **Step 1: Écrire les tests** — `test_classification.py` (jeu connu de 10 articles) : `test_value_score_is_a_percentile_rank` ; `test_criticality_and_strategic_bonus` ; `test_asset_criticality_takes_the_most_critical_machine` ; `test_supply_risk_by_number_of_suppliers` (bloqué et inactif non comptés) ; `test_substitutability_by_equivalents` ; `test_weighted_score_on_a_known_case` ; `test_importance_classes_by_percentile_with_stable_ties` (2 A, 3 B, 5 C) ; `test_xyz_by_coefficient_of_variation` ; `test_fsn_by_months_with_consumption` ; `test_item_without_history_is_c_z_n` ; `test_segment_code` ; `test_matrix_and_filters` (API) ; `test_recompute_needs_change_rights`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire modèle, migration, service, tâche, vues ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `makemigrations --check` ; spectacular.**

---

### Task 3: Politique d'approvisionnement et fréquence de comptage par article

**Files:**
- Create: `backend/apps/inventory/tests/test_policies.py`
- Modify: `backend/apps/inventory/models/items.py` (`Item.supply_policy`, `supply_policy_confirmed_at`, `supply_policy_confirmed_by`, `count_frequency_days` ; migration), `services/classification.py` (propositions), `api/classification.py` (confirmer, régler), `backend/apps/inventory/api/items.py` (champs en lecture), `backend/config/settings/base.py` (énumération `SupplyPolicyEnum`), `backend/schema.yml`

**Interfaces:**
- Produces:
  - `SupplyPolicy` : `JUST_IN_TIME` « Juste-à-temps », `CALENDAR` « Méthode calendaire », `REORDER_POINT` « Point de commande », `ON_DEMAND` « À la demande » ; `Item.supply_policy` (vide tant que non confirmée), `Item.count_frequency_days` (null = fréquence proposée).
  - `classification.propose(item, classification_values, *, settings) -> (policy, count_days, reason)` selon les définitions du plan (dans l'ordre) ; écrit par `classify` dans `ItemClassification`.
  - `classification.effective_policy(item) -> str` (choisie, sinon proposée, sinon `ON_DEMAND` pour un article non stocké) ; `classification.effective_count_days(item) -> int` (choisie, sinon proposée, sinon 180) — utilisées par 11.2 et 11.3.
  - `classification.confirm(items, *, user) -> int` (politique choisie = proposée pour les articles donnés ; la fréquence choisie reste vide) ; `classification.set_policy(item, *, user, supply_policy=None, count_frequency_days=None)` (valeurs contrôlées : politique connue ; fréquence de 7 à 730 jours ou vide).
  - API `POST /item-classifications/confirm/` `{items: [...]}` ; `PATCH /items/{id}/supply-policy/` `{supply_policy?, count_frequency_days?}` (droit `inventory.change_item` sur tous les sites, comme le catalogue) ; `supply_policy`, `count_frequency_days`, `effective_policy`, `effective_count_days` dans la fiche article.

- [ ] **Step 1: Écrire les tests** — `test_policies.py` : une proposition par règle (`test_non_moving_vital_item_keeps_a_reorder_point`, `test_non_moving_item_is_bought_on_demand`, `test_planned_short_lead_item_is_just_in_time`, `test_erratic_a_item_keeps_a_reorder_point`, `test_erratic_c_item_is_bought_on_demand`, `test_regular_frequent_item_is_calendar`, `test_default_is_reorder_point`) ; `test_count_days_by_class_and_vital_cap` ; `test_reason_reads_in_plain_words` ; `test_recompute_never_overwrites_the_chosen_policy` ; `test_confirm_only_touches_the_given_items` ; `test_frequency_bounds` ; `test_effective_values_fall_back` ; `test_storekeeper_sets_a_policy_and_technician_cannot` (403).
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire champs, migration, propositions, vues ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `makemigrations --check` ; spectacular.**

---

### Task 4: Écrans de la classification et des politiques

**Files:**
- Create: `frontend/src/features/stock/ClassificationPage.tsx`, `ItemScoringPage.tsx`, `ItemPolicySection.tsx`, `classification.test.tsx`
- Modify: `frontend/src/features/purchasing/ScoringPage.tsx` (formulaire générique : critères, libellés, appels en paramètre ; la page des fournisseurs l'utilise), `frontend/src/features/items/ItemPage.tsx` (section « Classification et politique » dans l'onglet Stock), `frontend/src/router.tsx` (`/stock/classification`, `/stock/classification/weights`), `frontend/src/components/layout/Sidebar.tsx` (« Classification des articles »), `fixtures.ts`, locales FR/EN, `schema.ts`

**Interfaces:**
- Consumes: API des tâches 1 à 3.
- Produces:
  - Page `/stock/classification` **« Classification des articles »** : matrice importance × XYZ (nombre d'articles et valeur consommée, un clic filtre la liste) et répartition FSN ; tableau des articles (code, désignation, criticité, note /100, segment, politique proposée, politique choisie, fréquence de comptage, raison au survol) ; filtres (classe, XYZ, FSN, segment, « politique à confirmer », recherche) ; cases à cocher et « Confirmer les propositions » ; « Recalculer » ; lien « Pondération des critères ».
  - Page `/stock/classification/weights` : le formulaire de pondération (15 paires, aperçu des poids et de la cohérence) pour les 6 critères des articles.
  - Fiche article, onglet Stock, section **« Classification et politique »** : segment et note, note de chaque critère (barres), raison ; politique choisie (liste des quatre politiques, avec « proposée : … ») et fréquence de comptage (vide = proposée) ; « Enregistrer » (droit).
- [ ] **Step 1: Écrire les tests** — `classification.test.tsx` (MSW) : la matrice montre « A-X » et un clic filtre la liste (`importance=A&xyz=X`) ; « Confirmer les propositions » envoie les articles cochés ; la fiche article montre « Segment A-X-F » et la raison ; changer la politique en « Juste-à-temps » envoie `PATCH …/supply-policy/` ; la page des poids des articles montre 15 comparaisons ; le technicien ne voit ni « Confirmer » ni « Enregistrer » ; la page de pondération des fournisseurs (10.2) fonctionne toujours.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire écrans, routes, menu, traductions ; `npm run api:types`.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `format:check`, `build`.**

---

### Task 5: Jeu de démonstration, documentation et vérifications finales

**Files:**
- Create: `backend/apps/inventory/seed_classification.py`, `tests/test_seed_classification.py`
- Modify: `apps.py` (seeder enregistré après les achats), `docs/conception/00-synthese.md` (E40, ligne du lot 11), `02-modele-de-donnees.md` § 13, `03-api.md`, `04-ecrans.md`, `README.md`, `CLAUDE.md`

**Interfaces:**
- Produces: `seed_classification(org) -> str`, idempotent (rien si une pondération des articles existe) : poids de démonstration (criticité des machines et de la pièce en tête, puis valeur, risque fournisseur, délai, substituabilité ; `CR ≤ 0,10`) ; classification calculée ; propositions confirmées pour la plupart des articles, quelques choix manuels (une politique juste-à-temps, une fréquence de comptage forcée), une dizaine d'articles laissés « à confirmer ». Documentation : E40 ; README : écrans et parcours magasinier ; `CLAUDE.md` : lot 11.1 exécuté.
- [ ] **Step 1: Écrire `test_seed_classification.py`** : deux passages identiques ; chaque article stocké a une classification ; les quatre politiques sont présentes ; au moins un article « à confirmer » ; poids cohérents.
- [ ] **Step 2: Le voir échouer.**
- [ ] **Step 3: Écrire le jeu et la documentation.**
- [ ] **Step 4: Vérifications finales** : `pytest` complet ; ruff check et format ; `makemigrations --check` ; spectacular ; frontend `test`, `lint`, `typecheck`, `format:check`, `build` ; `migrate`, `seed_demo` deux fois ; `docker compose restart backend worker beat` ; essai de bout en bout par Vite (matrice et filtres, pondération des articles, confirmer des propositions, changer la politique d'un article, la pondération des fournisseurs toujours bonne).
