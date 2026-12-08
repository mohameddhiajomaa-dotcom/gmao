# Bloc 2.1 « Coût réel et confidentialité » — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (exécution native, choix de l'utilisateur). Pas de commit (le dossier n'est pas un dépôt Git).

**Goal:** valoriser les heures d'OT au taux individuel (coût standard en secours, signalé) et réserver les montants de main-d'œuvre au responsable maintenance, à la Direction et à l'administrateur.

**Architecture:** `people.services.rates.applicable_rate` et écouteurs de changement de taux (`people` n'importe pas `work`) ; `work.services.labor` valorise et revalorise ; permission `work.view_labor_cost` ; masquage dans les sérialiseurs (`work`, `analytics`) par un utilitaire unique `work.services.cost_visibility`.

**Tech Stack:** Django 5/DRF, React/TS, MSW/Vitest.

**Spec:** `docs/superpowers/specs/2026-11-17-bloc2-couts-personnel-design.md` (choix 1 à 6 et 9).

## Global Constraints

- Code en anglais, interface en français (i18n FR/EN) ; aucun commit ; écart E56 ; montants en TND à 3 décimales ; vitest `--maxWorkers=2`.
- Le masquage se fait côté serveur ; l'interface n'est qu'un reflet (`labor_cost_visible`).
- Le taux individuel reste lisible par l'administrateur seul (E31) ; journal d'accès inchangé.

## Review Focus

1. Lecteur sans `view_labor_cost` : aucun montant de main-d'œuvre dans aucune réponse (OT, coûts, affectations, pointages, export, indicateurs) — ni total qui permettrait de le recalculer.
2. Indicateurs sur plusieurs sites : main-d'œuvre visible seulement si la permission couvre **tous** les sites de la portée.
3. Taux individuel commençant au milieu d'un OT : pointages avant la date au standard, après au taux individuel.
4. Suppression d'un taux individuel : les pointages retombent au standard (`rate_basis = STANDARD`), coûts des OT recalculés.
5. Personne sans métier ni taux : `rate_basis = NONE`, coût incomplet, pas d'erreur.

---

### Task 1: Taux applicable, valorisation et revalorisation

**Files:** `people/services/rates.py` (`applicable_rate(employee, on) -> tuple[Decimal | None, str]`, `RateBasis` `INDIVIDUAL`/`STANDARD`/`NONE` dans `people/models/rates.py` ; `register_rate_listener(fn)`, appel après ajout, modification, suppression d'un taux individuel ou standard et à la fin d'un import, avec `RateChange(organisation_id, employee_id | None, trade_id | None, category | None, start: date, end: date | None)`) ; `work/models/execution.py` (`TimeEntry.rate_basis`, défaut `NONE`), migration work ; `work/services/labor.py` (`_value` et `planned_cost` par `applicable_rate` ; `revalue(entries) -> RevalueResult(count, delta)` puis `costs.refresh` des OT touchés ; écouteur `on_rate_change` inscrit dans `work/apps.py` : taux individuel → pointages de la personne sur la période ; standard → pointages `rate_basis = STANDARD` des personnes de ce métier principal et de cette catégorie sur la période) ; commande `work/management/commands/revalue_labor_costs.py` (`--organisation` facultatif, affiche « N pointages revalorisés, écart X TND ») ; tests `work/tests/test_real_labor_cost.py`.

**Interfaces — Produces:** `applicable_rate`, `RateBasis`, `revalue`, commande `revalue_labor_costs`.

- [ ] Tests : taux individuel 26,800 → pointage de 2 h = 53,600, `INDIVIDUAL` ; sans taux individuel → standard, `STANDARD` ; sans rien → `NONE`, `labor_cost_incomplete` ; taux individuel daté du 2026-06-01 : pointage de mai au standard, de juin au taux ; ajout d'un taux rétroactif → OT clôturé revalorisé (`labor_cost`, `total_cost`) ; suppression → retour au standard ; nouveau coût standard → seules les lignes `STANDARD` changent ; coût prévu d'une affectation nominative au taux individuel, au métier seul au standard Technicien ; commande idempotente (second passage : 0 écart).
- [ ] Échouer, implémenter, passer.

### Task 2: Permission et masquage

**Files:** `work/models/orders.py` (Meta `permissions` + `("view_labor_cost", "Voir les coûts de main-d'œuvre")`), migration ; `core/system_roles.py` (`LABOR_COST_READ = ("work.view_labor_cost",)` au responsable maintenance ; la Direction l'a par `VIEW_ALL`, l'administrateur par `ALL`) ; `work/services/cost_visibility.py` (`can_see_labor(user, site_ids) -> bool`, vrai si la permission couvre tous les sites) ; masquage dans `work/api/orders.py` (`labor_cost`, `estimated_cost`, `total_cost`, `labor_cost_visible` ; `CostsSerializer` : `planned.labor`, `planned.total`, `actual.labor`, `actual.total` ; colonne d'export « Coût total » vide), `work/api/labor.py` (`planned_cost`, `hourly_rate`, `cost`, `rate_basis` visible), `analytics/api/views.py` (résumé, `costs-by-month`, répartition : `labor` et `total` à `null`, `labor_cost_visible`) ; `replacement_ratio` reste visible (ratio sur 12 mois, ne révèle pas un taux) ; synchronisation des rôles (`sync_roles`) ; tests `work/tests/test_labor_cost_visibility.py`, `analytics/tests/test_cost_visibility.py`.

**Interfaces — Produces:** champ `labor_cost_visible` (bool) sur l'OT, le résumé des coûts de l'OT et les réponses d'indicateurs de coûts ; `rate_basis` sur le pointage.

- [ ] Tests : technicien, chef d'équipe, planificateur, magasinier → `null` partout (OT détail et liste, `/costs/`, affectations, pointages, export, `/kpis/summary/`, `/kpis/costs-by-month/`, répartition) mais pièces, sous-traitance, perte de production présentes ; responsable, Direction, administrateur → montants ; responsable limité à un site sur une portée de deux sites → `null` ; rôle Direction a bien `work.view_labor_cost`.
- [ ] Échouer, implémenter, passer ; schéma et `npm run api:types`.

### Task 3: Écrans, jeu, documentation

**Files:** `features/work-orders/CostsTab.tsx` (autorisé : main-d'œuvre par personne — heures, montant, badge « coût standard » si `STANDARD`, « sans taux » si `NONE` ; non autorisé : heures seules, montants « — », total libellé « Total hors main-d'œuvre »), `ResourcesTab.tsx` (coût prévu masqué), `WorkOrdersPage.tsx`, `features/assets/CostsTab.tsx`, `WorkHistoryTab.tsx`, `features/kpis/KpiCards.tsx`, `CostsChart.tsx` (série main-d'œuvre absente, mention « Main-d'œuvre réservée au responsable ») ; `features/employees/CostSummary.tsx` (« Coût appliqué aux OT : taux individuel » pour l'administrateur) ; i18n ; `people/seed.py` (taux individuels des 23 internes, 92 % à 112 % du standard de leur métier, déterministes par matricule, source `CONTRACT`, sans écraser un taux existant) puis `revalue_labor_costs` dans le jeu ; docs : E56 dans `00-synthese.md`, D25 annoté, README ; essai de bout en bout.

- [ ] Tests : onglet Coûts autorisé (lignes par personne, badge « coût standard ») ; non autorisé (heures, « — », « Total hors main-d'œuvre ») ; carte Indicateurs sans main-d'œuvre ; jeu idempotent (23 taux individuels, second passage sans écart).
- [ ] Échouer, implémenter, passer ; vérifications complètes, seed ×2, redémarrage, e2e (technicien vs responsable sur le même OT).
