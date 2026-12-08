# Phase 1 — Lot 7.1 : Indicateurs de maintenance et remontée des coûts — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Choix du 2026-11-09 (« lancer le plan 7 ») : lot 7 en **deux plans** (7.1 indicateurs, 7.2 accueil par rôle et livraison de la phase 1) ; une **page « Indicateurs » de base** dès la phase 1 (la version complète, avec rapports et exports, reste en phase 3). Ce plan consomme l'app `work` des lots 6.1 et 6.2 (coûts enregistrés sur l'OT, arrêts, codes de défaillance, règle 2) et l'historique de 18 mois du jeu de démonstration.

**Goal:** Calculer et afficher les indicateurs de base : défaillances, temps de fonctionnement, MTBF, MTTR, disponibilité, perte de production, délai de prise en charge des DI, machines les plus en panne ; faire remonter les coûts dans la hiérarchie composant → machine → ligne → site (règle 3) ; ajouter à la fiche machine les onglets « Historique OT » et « Coûts », et une page « Indicateurs » filtrable par site, période, ligne et machine.

**Architecture:** Nouvelle app `analytics` (conception, 01 § 2) qui ne fait que lire : un **périmètre** (`Scope` : sites lisibles, machine ou emplacement, période) se traduit en requêtes sur `WorkOrder`, `WorkRequest` et `Asset` ; les calculs sont faits à la demande (pas d'instantanés `KpiSnapshot` : phase 3). Les coûts viennent des montants déjà enregistrés sur l'OT (`labor_cost`, `parts_cost`, `service_cost`, `total_cost`, `production_loss`, lot 6.1), agrégés par préfixe de chemin des arbres de machines et d'emplacements. Le frontend ajoute Recharts (imposé par SPEC) pour les histogrammes de coûts.

**Tech Stack:** existant ; **Recharts 3** (frontend).

**Spec:** [docs/SPEC.md](../../SPEC.md) § 14 (KPI : MTBF, MTTR, disponibilité, coûts par machine et par mois, coût des arrêts, ratio coût / valeur de remplacement, délai de prise en charge des DI), règles 2 et 3, § 12 (Pareto et top 10 : phase 3) ; conception : [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 18 (définitions des KPI) et § 19 (règle 3) ; [03-api](../../conception/03-api.md) § 6 et § 19 ; [04-ecrans](../../conception/04-ecrans.md) § 3.3 (onglets « Historique OT » et « Coûts ») et § 3.13.

## Global Constraints

- SPEC 14 : « MTBF = temps de fonctionnement / nombre de défaillances ; MTTR = temps total de réparation / nombre de réparations ; Disponibilité = MTBF / (MTBF + MTTR) » ; « KPI filtrables par site, période et machine ».
- Règle 2 : « La clôture de l'OT […] alimente les calculs MTBF, MTTR et disponibilité. » Règle 3 : « Les coûts remontent dans la hiérarchie : composant → machine → ligne → site. »
- Conception § 18 : défaillance = OT `CORRECTIVE` clôturé avec codes, sur l'actif ou ses descendants ; temps de fonctionnement = heures annuelles ramenées à la période, moins les arrêts ; MTTR = Σ durées d'arrêt des défaillances ÷ nombre de défaillances ; pertes de production = Σ durée d'arrêt × coût horaire d'arrêt.
- Cloisonnement (règle 18 de la conception) : un utilisateur ne voit que les sites où il lit les OT (`work.view_workorder`).
- Montants en TND à 3 décimales ; heures à 1 décimale ; dates à l'heure du site (`Africa/Tunis`).
- Conventions des lots précédents : tests `test_rule_03_…`, ruff + `ruff format --check`, schéma OpenAPI régénéré et validé, types frontend régénérés, i18n FR/EN.

## Review Focus

- **Rien à diviser** : une période sans défaillance donne MTBF et MTTR vides (affichés « — ») et une disponibilité de 100 % ; un périmètre sans machine donne tout vide, jamais une erreur 500 → tests tâches 1 et 3.
- **Bornes de la période** : une fin de période dans le futur est ramenée à maintenant ; une machine mise en service pendant la période ne compte qu'à partir de cette date ; un arrêt à cheval sur une borne n'est compté que pour sa part dans la période ; un arrêt en cours (sans fin) compte jusqu'à maintenant → tests tâche 1.
- **Double comptage** : un OT sur un composant compte une fois pour le composant, la machine, la ligne et le site ; un OT posé sur un emplacement compte pour cet emplacement et ses parents, pas pour une machine → tests tâche 2 (`test_rule_03_…`).
- **Fuite entre sites** : un OT, une machine ou une DI d'un site que l'utilisateur ne lit pas n'entre dans aucun total ; filtrer sur un site, un emplacement ou une machine qu'il ne lit pas est refusé comme « inconnu » → tests tâche 3.
- **Machine sans données de gestion** : sans heures annuelles, on prend les postes par jour × 1 760 h, sinon 1 760 h (un poste) ; sans coût horaire d'arrêt, la perte de production est nulle ; sans valeur de remplacement, le ratio est vide → tests tâches 1 et 2.

## Hors périmètre de ce lot

- **Lot 7.2** : accueil par rôle et ses widgets (dont « disponibilité et coût des arrêts », « machines en panne »), livraison de la phase 1.
- **Phase 2B** : part du préventif, taux de réalisation des PM, backlog en semaines (capacité), temps de fonctionnement par compteur d'heures de marche.
- **Phase 3** : instantanés `KpiSnapshot` et tâche de nuit, Pareto, MTBF par type de composant, top 10 des machines **critiques** (score), rapports et exports PDF/Excel, indicateurs de stock et de fournisseurs, définitions paramétrables.

## Écarts à la conception (consignés à la tâche 6, écart E34)

1. Définitions retenues (fixes en phase 1) : la défaillance est datée par le début de son arrêt, à défaut par son début réel, à défaut par sa création ; heures annuelles par défaut : postes par jour × 1 760 h, sinon 1 760 h ; les machines réformées sont exclues ; disponibilité = temps de fonctionnement ÷ (temps de fonctionnement + arrêts des défaillances), ce qui est égal à MTBF ÷ (MTBF + MTTR) ; sans défaillance, disponibilité de 100 %.
2. Coûts : un OT compte dans le mois de sa fin réelle, à défaut de son début réel, à défaut de sa création ; les OT annulés comptent (le travail fait a coûté) ; la perte de production est toujours présentée à part.
3. Règle 3 calculée à la demande par préfixe de chemin (pas de table d'agrégats) ; « ligne » = l'emplacement de type Ligne qui contient la machine ; un OT sans ligne est classé « Hors ligne ».
4. API `/kpis/summary/`, `/kpis/costs-by-month/`, `/kpis/top-assets/`, `/kpis/cost-breakdown/` avec les filtres `site`, `location`, `asset`, `include_components`, `from`, `to` ; elles remplacent `/assets/{id}/costs/` et `/assets/{id}/kpis/` (même calcul, un seul point d'entrée) ; l'onglet « Historique OT » utilise le filtre existant `/work-orders/?asset=`.
5. Droit de lecture des indicateurs : `work.view_workorder` sur le site (les coûts des OT sont déjà lisibles par ce droit) ; pas de nouvelle permission.

## Structure des fichiers

```text
backend/apps/analytics/
├── apps.py
├── services/{scope,reliability,costs}.py
├── api/{serializers,views}.py
└── tests/{conftest,test_reliability,test_costs,test_api,test_demo}.py
frontend/src/features/
├── kpis/{api.ts,KpiCards.tsx,CostsChart.tsx,KpiPage.tsx}
└── assets/{WorkHistoryTab,CostsTab}.tsx
```

---

### Task 1: App `analytics`, périmètre et fiabilité (MTBF, MTTR, disponibilité)

**Files:**
- Create: `backend/apps/analytics/__init__.py`, `apps.py`, `services/__init__.py`, `services/scope.py`, `services/reliability.py`, `tests/__init__.py`, `tests/conftest.py`, `tests/test_reliability.py`
- Modify: `backend/config/settings/base.py` (`INSTALLED_APPS` : `apps.analytics` après `apps.work`)

**Interfaces:**
- Consumes: `WorkOrder` (`asset`, `location`, `site`, `wo_type.system_category`, `base_state`, `failure_class`, `actual_start`, `actual_end`, `downtime_start`, `downtime_end`, `production_loss`) ; `WorkRequest` (`requested_at`, `triaged_at`, `site`) ; `Asset` (`path`, `node_type`, `status`, `annual_operating_hours`, `shifts_per_day`, `commissioning_date`, `location`) ; `Location.path` ; `apps.work.selectors.machine_of`.
- Produces:
  - `scope.Scope` (dataclass figée) : `site_ids: tuple`, `start: datetime`, `end: datetime` (ramenée à `min(end, now)`), `asset: Asset | None = None`, `location: Location | None = None`, `include_components: bool = True`.
  - `scope.work_orders(scope) -> QuerySet[WorkOrder]` : OT des sites, puis `asset` → `asset__path__startswith` (ou `asset=` si `include_components` est faux) ; `location` → OT dont la machine est installée sous l'emplacement **ou** posés sur l'emplacement ou dessous.
  - `scope.machines(scope) -> QuerySet[Asset]` : machines non réformées des sites ; `asset` → sa machine (`machine_of`) ; `location` → machines installées dessous.
  - `scope.failures(scope) -> QuerySet[WorkOrder]` : `work_orders(scope)` de catégorie `CORRECTIVE`, `CLOSED`, `failure_class` renseignée, annotées `occurred_at = Coalesce(downtime_start, actual_start, created_at)` dans `[start, end)`.
  - `reliability.annual_hours(machine) -> int` : `annual_operating_hours`, sinon `shifts_per_day × 1760`, sinon `1760`.
  - `reliability.metrics(scope) -> dict` : `{failures: int, operating_hours: float, downtime_hours: float, mtbf_hours: float | None, mttr_hours: float | None, availability: float | None, production_loss: Decimal, request_response_hours: float | None, machines: int}` ; temps de fonctionnement = Σ machines (heures annuelles × jours en service dans la période ÷ 365) − arrêts de tous les OT non annulés de ces machines, rognés à la période (un arrêt sans fin court jusqu'à maintenant) ; `downtime_hours` = arrêts des défaillances (rognés) ; `production_loss` = Σ `production_loss` des OT dont l'arrêt commence dans la période ; `request_response_hours` = moyenne de `triaged_at − requested_at` des DI des sites (et de la cible) demandées dans la période ; heures arrondies à 0,1, disponibilité à 0,0001 ; `availability` vide si aucune machine.
  - `reliability.top_assets(scope, limit=10) -> list[dict]` : machines triées par défaillances puis heures d'arrêt : `{asset_id, code, name, failures, downtime_hours, production_loss}` (seulement celles qui ont au moins une défaillance).
- [ ] **Step 1: Écrire les tests** — `conftest.py` : fixture `make_work_order(asset=None, location=None, category="CORRECTIVE", state="CLOSED", downtime=None, coded=True, costs=None, ended=None)` qui crée l'OT directement par l'ORM (statut de l'état, code `OT-T-n`). `test_reliability.py`, période du 2026-01-01 au 2026-01-31 (30 jours), machine M à 3 650 h/an mise en service en 2020 (base 300 h) :
  - `test_metrics_known_dataset` : défaillances A (arrêt 2 h sur M), B (arrêt 4 h sur un composant de M), C (sans arrêt) ; ne comptent pas : un correctif « Terminé », un correctif clôturé en décembre, un correctif annulé, un correctif clôturé sans codes ; un OT amélioratif clôturé avec 1 h d'arrêt → `failures == 3`, `downtime_hours == 6.0`, `operating_hours == 293.0`, `mtbf_hours == 97.7`, `mttr_hours == 2.0`, `availability == 0.9799`.
  - `test_no_failure_means_full_availability` : `mtbf_hours is None`, `mttr_hours is None`, `availability == 1.0`.
  - `test_no_machine_means_empty` : emplacement vide → `machines == 0`, `availability is None`, pas d'exception.
  - `test_period_end_is_capped_at_now`, `test_commissioned_during_the_period` (mise en service le 16 → 150 h), `test_downtime_straddling_the_period_is_clipped` (arrêt du 31/12 22 h au 1/1 2 h → 2 h), `test_ongoing_stop_counts_until_now`.
  - `test_annual_hours_fallback` (2 postes → 3 520 ; rien → 1 760), `test_decommissioned_machine_excluded`, `test_other_site_ignored`.
  - `test_request_response_time` (DI triées après 1 h et 3 h → 2.0 ; DI non triée ignorée) ; `test_production_loss_sums_work_orders` ; `test_top_assets_order`.
- [ ] **Step 2: Les voir échouer** (`ModuleNotFoundError: apps.analytics`).
- [ ] **Step 3: Écrire l'app, `scope.py`, `reliability.py`.**
- [ ] **Step 4: Les voir passer** — `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/analytics -q` → tous verts ; suite complète verte ; ruff.

---

### Task 2: Règle 3 : remontée des coûts

**Files:**
- Create: `backend/apps/analytics/services/costs.py`, `backend/apps/analytics/tests/test_costs.py`

**Interfaces:**
- Consumes: `scope.Scope`, `scope.work_orders`.
- Produces:
  - `costs.totals(scope) -> dict` : `{labor, parts, services, total, production_loss, work_orders: int}` (`Decimal` à 3 décimales) sur les OT non brouillons du périmètre dont la date de coût `cost_date = Coalesce(actual_end, actual_start, created_at)` tombe dans la période.
  - `costs.by_month(scope) -> list[dict]` : un élément par mois de la période, mois vides compris : `{month: date (1er du mois, heure du site), labor, parts, services, total, production_loss}`.
  - `costs.breakdown(scope, by: Literal["line", "machine"]) -> list[dict]` : `{id, code, name, total, production_loss, work_orders}` triés par total décroissant ; `line` : ligne (emplacement de type `LINE`, ancêtre ou lui-même) de l'emplacement de la machine, ou de l'emplacement de l'OT ; ligne inconnue → `id: None`, `name: "Hors ligne"` ; `machine` : `machine_of(asset)`, OT sans machine exclus.
  - `costs.replacement_ratio(machine, *, now=None) -> float | None` : total des 12 derniers mois (machine et composants) ÷ `replacement_value`, arrondi à 0,0001 ; vide sans valeur de remplacement.
- [ ] **Step 1: Écrire les tests** — `test_costs.py`, jeu : ligne L1 avec les machines M1 (composant C1) et M2, ligne L2 avec M3, un autre site ; OT clôturés : C1 100, M1 200, M2 50, M3 70, un OT posé directement sur L1 30, un OT de l'autre site 999 :
  - `test_rule_03_component_alone` (C1 sans sous-composants → 100) ; `test_rule_03_machine_includes_components` (M1 → 300) ; `test_rule_03_line_rolls_up_machines_and_location_orders` (L1 → 380) ; `test_rule_03_site_rolls_up_everything` (site → 450) ; `test_rule_03_counted_once` (somme de `breakdown(by="line")` == total du site).
  - `test_month_of_a_work_order` (OT commencé en janvier, fini en février → février) ; `test_cancelled_work_order_counts` ; `test_draft_ignored` ; `test_production_loss_kept_apart` (`total` n'inclut pas la perte) ; `test_by_month_has_every_month` (période de 3 mois → 3 éléments, mois vide à zéro).
  - `test_breakdown_without_line` (machine installée hors ligne → « Hors ligne ») ; `test_replacement_ratio` (300 sur 12 mois ÷ 3 000 → 0.1 ; sans valeur → None).
- [ ] **Step 2: Les voir échouer** (`ImportError` sur `costs`).
- [ ] **Step 3: Écrire `costs.py`** (agrégats SQL `Sum` par `TruncMonth(cost_date, tzinfo=Africa/Tunis)`).
- [ ] **Step 4: Les voir passer ; suite complète ; ruff.**

---

### Task 3: API des indicateurs

**Files:**
- Create: `backend/apps/analytics/api/__init__.py`, `api/serializers.py`, `api/views.py`, `backend/apps/analytics/tests/test_api.py`
- Modify: `backend/config/api_v1.py` (`router.register("kpis", KpiViewSet, basename="kpi")`), `backend/schema.yml`

**Interfaces:**
- Consumes: `scope.Scope`, `reliability.metrics`, `reliability.top_assets`, `costs.totals`, `costs.by_month`, `costs.breakdown`, `costs.replacement_ratio` ; `core.rbac.writable_sites(user, "work.view_workorder")`.
- Produces:
  - `KpiQuerySerializer` : `site` (UUID), `location` (UUID), `asset` (UUID), `include_components` (booléen, vrai par défaut), `from` et `to` (dates ; par défaut les 12 derniers mois civils, mois en cours compris : du 1er du mois il y a 11 mois à demain) ; `to` avant `from` → `to` « La fin précède le début. » ; plus de 36 mois → `from` « Période limitée à 36 mois. » ; site, emplacement ou machine non lisible → erreur du champ « Inconnu. » ; `location` et `asset` ensemble → `asset` « Choisissez un emplacement ou une machine. ».
  - `KpiViewSet(viewsets.ViewSet)`, actions `GET` : `summary` → `{period: {from, to}, reliability: <metrics>, costs: <totals>, replacement_ratio: float | None (si asset est une machine)}` ; `costs-by-month` → liste ; `top-assets` (`limit`, 10 par défaut, 50 au plus) → liste ; `cost-breakdown` (`by` = `line` | `machine`, `line` par défaut) → liste. 403 si l'utilisateur ne lit les OT d'aucun site. Réponses typées (`extend_schema`).
- [ ] **Step 1: Écrire les tests** — `test_api.py` : le responsable lit `summary` de son site (200, clés présentes) ; défaut = 12 mois ; le demandeur → 403 ; un technicien de SFX qui filtre sur SOU → 400 `site` ; machine d'une autre organisation → 400 `asset` ; `to < from` → 400 ; 37 mois → 400 ; `costs-by-month` sur 3 mois → 3 lignes ; `top-assets?limit=2` → 2 lignes ; `cost-breakdown?by=machine` ; `replacement_ratio` présent pour une machine, absent pour un emplacement ; l'export du schéma passe `--fail-on-warn`.
- [ ] **Step 2: Les voir échouer** (404 sur `/api/v1/kpis/summary/`).
- [ ] **Step 3: Écrire sérialiseurs, vues, routes ; régénérer `schema.yml` ; `npm run api:types`.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `spectacular --validate --fail-on-warn` ; `makemigrations --check` (aucune migration : l'app n'a pas de modèle).**

---

### Task 4: Frontend : onglets « Historique OT » et « Coûts » de la fiche machine

**Files:**
- Create: `frontend/src/features/kpis/api.ts`, `KpiCards.tsx`, `CostsChart.tsx`, `frontend/src/features/assets/WorkHistoryTab.tsx`, `CostsTab.tsx`, `frontend/src/features/assets/asset-kpis.test.tsx`
- Modify: `frontend/package.json` (`recharts@^3`), `frontend/src/features/assets/AssetPage.tsx` (deux onglets), `frontend/src/locales/{fr,en}/common.json`, MSW (handlers déclarés dans les tests, `frontend/src/test/server.ts`)

**Interfaces:**
- Consumes: `GET /kpis/summary/`, `/kpis/costs-by-month/` (tâche 3) ; `useWorkOrders({asset, …})` (lot 6.1).
- Produces:
  - `kpis/api.ts` : `type KpiFilters = {site?, location?, asset?, includeComponents?, from?, to?}` ; `useKpiSummary(filters)`, `useCostsByMonth(filters)`, `useTopAssets(filters, limit)`, `useCostBreakdown(filters, by)` ; `periodPresets` : `last30`, `last3m`, `last12m` (défaut), `thisYear`, `lastYear` → `{from, to}`.
  - `KpiCards({summary})` : cartes « MTBF », « MTTR », « Disponibilité », « Défaillances », « Perte de production », « Coût total » ; valeur vide → « — » avec l'explication « Aucune défaillance sur la période » ; heures « 97,7 h », disponibilité « 98,0 % », montants « 1 234,500 TND ».
  - `CostsChart({rows})` : histogramme empilé MO / pièces / sous-traitance par mois (Recharts, `ResponsiveContainer`), suivi d'un tableau des mêmes valeurs (mois, MO, pièces, sous-traitance, total, perte de production) : le tableau sert aux lecteurs d'écran et aux tests (jsdom ne mesure pas le graphique).
  - Onglet « Historique OT » (machine et composant, si `work.view_workorder` sur le site) : `KpiCards` sur 12 mois, puis la liste des OT de l'actif et de ses composants (code, titre, type, statut, début réel, arrêt en heures, coût), filtres « Ouverts / Clôturés / Tous » ; chaque ligne mène à l'OT.
  - Onglet « Coûts » : période (préréglages), case « Inclure les composants » (cochée), `CostsChart`, totaux, « Coût / valeur de remplacement (12 mois) » pour une machine.
- [ ] **Step 1: Écrire les tests** — `asset-kpis.test.tsx` : l'onglet « Historique OT » affiche « 97,7 h » et la liste des OT (lien vers l'OT) ; « — » et l'explication quand il n'y a aucune défaillance ; l'onglet « Coûts » affiche le tableau des mois et le ratio ; décocher « Inclure les composants » rappelle l'API avec `include_components=false` ; sans `work.view_workorder` les deux onglets n'apparaissent pas.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Installer Recharts ; écrire hooks, composants, onglets ; libellés FR/EN.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `prettier --check`.**

---

### Task 5: Frontend : page « Indicateurs »

**Files:**
- Create: `frontend/src/features/kpis/KpiPage.tsx`, `frontend/src/features/kpis/kpi-page.test.tsx`
- Modify: `frontend/src/router.tsx` (route `/indicators` avec `validateSearch` : `site`, `location`, `asset`, `period`, `from`, `to`), `frontend/src/components/layout/Sidebar.tsx` (entrée `nav.indicators`, icône `ChartColumn`, permission `work.view_workorder`), locales, MSW

**Interfaces:**
- Consumes: hooks et composants de la tâche 4 ; `GET /locations/?site=&location_type=LINE` ; `AssetPicker` (machines du site).
- Produces: page « Indicateurs » : filtres site (sites où l'utilisateur lit les OT ; le premier par défaut), période (préréglages ou dates libres), ligne, machine (ligne et machine s'excluent) ; filtres gardés dans l'URL (lien partageable) ; `KpiCards` + « Délai moyen de prise en charge des DI » ; `CostsChart` ; « Machines les plus en panne » (10, lien vers la fiche) ; « Coûts par ligne » (règle 3 ; cliquer une ligne la choisit comme filtre et montre « Coûts par machine »).
- [ ] **Step 1: Écrire les tests** — `kpi-page.test.tsx` : la page charge le site par défaut et affiche les cartes ; changer la période met à jour l'URL et rappelle l'API ; cliquer une ligne du tableau « Coûts par ligne » filtre sur cette ligne ; le menu montre « Indicateurs » au responsable et pas au demandeur.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire la page, la route, l'entrée du menu ; libellés FR/EN.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `prettier --check`, `build`.**

---

### Task 6: Indicateurs du jeu de démonstration, documentation et vérification de bout en bout

**Files:**
- Create: `backend/apps/analytics/tests/test_demo.py`
- Modify: `docs/conception/00-synthese.md` (E34), `02-modele-de-donnees.md` § 18 et § 19 (règle 3 telle que livrée), `03-api.md` § 6 et § 19, `04-ecrans.md` § 3.3 et § 3.13, `README.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: tout ce qui précède ; `seed_demo` (lots 1 à 6).
- Produces: un jeu de démonstration dont les indicateurs ont du sens, vérifié par un test.
- [ ] **Step 1: Écrire le test** — `test_demo.py` (organisation de démonstration complète) : sur 12 mois, SFX a au moins 15 défaillances, une disponibilité entre 0,95 et 1, un MTBF et un MTTR renseignés ; PR-250, CP-01 et RS-03 sont dans les 5 premières de `top_assets` ; `by_month` sur 12 mois a au moins 10 mois non nuls ; la somme de `breakdown(by="line")` égale le total du site.
- [ ] **Step 2: Le lancer** — s'il échoue parce que le jeu manque de données (heures annuelles, coût horaire d'arrêt, valeur de remplacement), compléter le jeu de démonstration (`assets/seed.py`) et consigner la décision.
- [ ] **Step 3: Documentation** — E34 (les 5 points ci-dessus, avec leur justification) ; § 18 « définitions retenues en phase 1 » ; règle 3 « `analytics.services.costs` » ; 03 : `/kpis/…` en phase 1, `/assets/{id}/costs/` et `/assets/{id}/kpis/` remplacés ; README : page Indicateurs et onglets de la fiche machine ; CLAUDE.md : lot 7.1 exécuté.
- [ ] **Step 4: Vérification complète** — backend (pytest, ruff check + format --check, makemigrations --check, spectacular) et frontend (test, lint, typecheck, prettier, build) ; `docker compose restart worker beat`.
- [ ] **Step 5: Essai de bout en bout** (proxy Vite) : le responsable lit `summary` de SFX sur 12 mois (défaillances, MTBF, MTTR, disponibilité) ; `costs-by-month` (12 lignes) ; `cost-breakdown` par ligne puis par machine d'une ligne ; `top-assets` ; `summary?asset=<PR-250>` avec le ratio ; le demandeur → 403 ; le technicien sur SOU → 400.

## Contrôles manuels (navigateur)

1. `responsable@demo.gmao` : menu « Indicateurs » ; SFX, 12 mois : cartes renseignées, histogramme des coûts, PR-250 parmi les machines les plus en panne ; cliquer une ligne dans « Coûts par ligne ».
2. Fiche de PR-250 › « Historique OT » : MTBF, MTTR, disponibilité, liste des OT (dont ceux de ses composants) ; « Coûts » : décocher « Inclure les composants », ratio coût / valeur de remplacement.
3. Clôturer un correctif avec arrêt (comme au lot 6.2) puis revenir sur « Indicateurs » : une défaillance de plus.
4. `demandeur@demo.gmao` : pas de menu « Indicateurs ».
