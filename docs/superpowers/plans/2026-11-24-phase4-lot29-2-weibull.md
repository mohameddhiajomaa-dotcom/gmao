# Lot 29.2 « Loi de Weibull » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ajuster une loi de Weibull (β, η) sur les temps entre défaillances d'une machine ou d'un type de machine, recommander un intervalle préventif, enregistrer les analyses, les afficher (page « Loi de Weibull », carte de l'onglet Santé) ; livrer le lot 29.

**Architecture:** `reliability/services/weibull.py` (`observations`, `fit_mle`, `fit_rank_regression`, `plot_points`, `r_squared`, `interpret`, `recommended_hours`, `analyse`) ; modèle `WeibullAnalysis` ; vues `WeibullAnalysisViewSet` (liste, création, détail) ; jeu `reliability/seed_weibull.py` ; front `features/reliability/weibull/`.

**Tech Stack:** Django, DRF, numpy, scipy, pytest ; React, TanStack Router/Query, Recharts, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-24-lot29-predictif-weibull-design.md` (choix 10 à 17).

## Global Constraints

- Défaillances = `analytics.services.scope.failures` ; heures de fonctionnement = heures calendaires × `annual_hours(machine)` ÷ 8 760.
- Début d'observation = max(début de période, mise en service, premier OT du site) ; période par défaut 5 ans.
- 3 temps complets au moins, sinon 400 `{"detail": …, "complete": n}`.
- MLE par défaut (`brentq` sur l'équation en β) ; rangs ajustés de Johnson et rangs médians de Bernard (F = (O − 0,3) / (N + 0,4)).
- Bandes : β < 0,9 `INFANT`, ≤ 1,2 `RANDOM`, > 1,2 `WEAR_OUT` ; intervalle seulement pour `WEAR_OUT` : t = η (−ln R)^(1/β), R de 0,50 à 0,99 (0,90 par défaut).
- « Peu de données » sous 10 défaillances.
- Droits : `reliability.view_weibullanalysis` (FMEA_READ), `reliability.add_weibullanalysis` (FMEA_ALL), sur le site.

## Review Focus

1. Temps égaux ou très proches (variance quasi nulle) : β très grand mais fini, pas d'erreur de `brentq` (bornes de recherche élargies ou message 400).
2. Machine mise en service après le début de l'historique, sans panne : une seule suspension depuis la mise en service.
3. Type sans machine sur le site : 400 clair, pas 500.
4. Fiabilité cible hors de 0,50–0,99 : 400.
5. HSE : onglet Santé sans carte Weibull ; pas d'accès à la page.

### Task 1: Calcul et modèle

**Files:** `reliability/models.py` (`WeibullAnalysis` : `organisation, site, asset (null), asset_class (null), period_start, period_end, observed_from, method MLE|RANK_REGRESSION, failure_count, suspension_count, beta, eta_hours, r_squared, target_reliability, recommended_interval_hours, interval_days, interpretation INFANT|RANDOM|WEAR_OUT, mtbf_hours, observed_mtbf_hours, data JSON, created_by, computed_at` ; une seule cible), migration `reliability 0002`, `core/system_roles.py` (droits), `reliability/services/weibull.py`
**Test:** `reliability/tests/test_weibull.py`

- [ ] Tests (rouges) : `test_mle_recovers_known_parameters` (échantillon simulé β = 2, η = 1 000, n = 300, à 10 % près), `test_mle_with_suspensions_matches_scipy`, `test_rank_regression_uses_johnson_adjusted_ranks` (exemple à 2 suspensions calculé à la main), `test_observation_start_is_clamped_to_site_history`, `test_first_interval_counts_only_when_commissioned_after_history_start`, `test_machine_without_failure_adds_one_suspension`, `test_operating_hours_follow_annual_hours`, `test_three_complete_times_are_required`, `test_interpretation_bands_and_recommended_interval`, `test_random_failures_have_no_interval`, `test_near_identical_times_do_not_crash`, `test_type_analysis_pools_its_machines_on_the_site`.
- [ ] Implémenter ; verts.

### Task 2: API

**Files:** `reliability/api.py` (`GET /reliability/weibull/?asset=&asset_class=&site=&for_asset=` — `for_asset` : analyses de la machine puis de son type, la plus récente d'abord ; `POST /reliability/weibull/` `{asset | asset_class + site, period_start?, period_end?, method?, target_reliability?}` → 201 ; `GET /reliability/weibull/{id}/`), urls, `schema.yml`, types du front
**Test:** `reliability/tests/test_weibull_api.py`

- [ ] Tests (rouges) : `test_create_machine_analysis`, `test_create_type_analysis_needs_a_site`, `test_too_few_failures_is_400_with_count`, `test_target_reliability_bounds`, `test_technician_reads_but_cannot_create`, `test_hse_and_requester_have_no_weibull`, `test_for_asset_returns_machine_then_type_analyses`, `test_other_site_is_hidden`.
- [ ] Implémenter ; verts ; schéma ; types.

### Task 3: Jeu

**Files:** `reliability/seed_weibull.py` (repère `demo_weibull` ; analyses PR-250, RS-03, CP-01, type « Robot de soudure » sur son site), enregistrement après le jeu prédictif, test
- [ ] Test (rouge) `test_seed_weibull_twice`.
- [ ] Implémenter ; essai à blanc (β, η, bandes) ; si aucune analyse n'est en usure, décider et consigner.

### Task 4: Écrans

**Files:** `frontend/src/features/reliability/weibull/{api.ts, math.ts, WeibullPage.tsx, WeibullCharts.tsx, WeibullCard.tsx}`, route `/reliability/weibull` (recherche `asset?`, `assetClass?`), `components/layout/modules.ts` (page du module Fiabilité, `reliability.view_weibullanalysis`), `features/health/HealthTab.tsx` (carte masquée sans le droit), `locales/{fr,en}/common.json`
**Test:** `weibull/math.test.ts`, `weibull/weibull-page.test.tsx`

- [ ] Tests (rouges) : `reliability at t and probability-plot coordinates`, `computes an analysis and explains it` (β, η, R², interprétation, intervalle en heures et en jours), `warns when there are few failures`, `shows the 400 message with the count`, `reopens a previous analysis`, `prefills from the machine card`, `hides the card without the right`.
- [ ] Implémenter ; verts ; tsc, eslint, prettier.

### Task 5: Livraison du lot 29

**Files:** `docs/conception/00-synthese.md` (E85, lot 29 livré), `02` § 15 et § 16, `03` § 18 et § 21, `04` § 3.11 et § 3.12, `README.md` (lot 29, parcours, dépendances), `CLAUDE.md`
- [ ] Suites complètes backend et frontend, ruff, eslint, construction de production ; captures (onglet Santé de PR-400 et CP-01, page Weibull) relues.
- [ ] Documentation ; relecture finale.
