# Lot 16.2 « Prévisionnel, routes, plans des modèles et historique » — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (exécution native, choix de l'utilisateur). Pas de commit (le dossier n'est pas un dépôt Git).

**Goal:** compléter le préventif : prévisionnel 12 mois avec taux de réalisation, aperçu des prochaines échéances et historique d'un plan, routes d'inspection, plans préventifs des modèles de machine, 18 mois d'OT préventifs de démonstration (environ 300 OT au total).

**Architecture:** tout reste dans l'app `preventive` (01-architecture § 2.3) ; `assets` expose un second registre (copie d'une version de modèle) à côté de celui de la création de machine ; `work` gagne `WorkOrderTask.asset` (arrêt d'une route, prévu par 02).

**Tech Stack:** Django 5/DRF, PostgreSQL, React/TS, TanStack Query, MSW/Vitest.

**Spec:** SPEC.md § 7 (préventif), conception 02 § 9, 03 (préventif), 04 § 3.6 ; plan 16.1 et écart E51.

## Global Constraints

- Code en anglais, interface en français (i18n FR/EN), tutoiement dans les échanges.
- Commandes backend : `docker compose run --rm -e RUN_MIGRATIONS=0 backend <cmd>` ; vitest `--maxWorkers=2`.
- Aucun commit ; écart E52 consigné dans 00-synthese.
- Jeu idempotent, sans e-mail, déterministe à partir du deuxième passage.

## Choix (à vérifier par l'utilisateur)

1. **Fenêtre du prévisionnel** : 12 mois commençant le 1er du mois, 5 mois avant le mois courant (passé et à venir sur la même vue) ; boutons « ◀ ▶ » de 3 mois.
2. **États d'une échéance** : `DONE` (OT terminé ou clôturé), `LATE` (échéance passée, OT ouvert ou pas encore généré), `SKIPPED` (OT annulé), `PLANNED` (à venir, OT généré), `FORECAST` (à venir, projetée). **Taux de réalisation** = réalisées / échéances passées de la fenêtre (réalisées + en retard + sautées).
3. **Projection** : à partir de la prochaine échéance, chaque déclencheur propose sa suivante en supposant la réalisation à la date de l'échéance (date fixe : occurrence suivante ; glissante : + intervalle ; compteur : + intervalle ÷ moyenne journalière) ; la plus proche l'emporte.
4. **Vue calendrier** faite main (grille du mois) : FullCalendar arrivera avec le planning (lot 17).
5. **Route** : site, code, nom, **zone** (emplacement, cible de l'OT), arrêts ordonnés (machine + consigne) ; un plan cible une machine, un emplacement **ou** une route ; l'OT d'une route a une tâche par arrêt et par tâche de gamme (`WorkOrderTask.asset` = machine de l'arrêt), le kit multiplié par le nombre d'arrêts.
6. **Plan d'un modèle** : niveau machine seulement (pas de nœud), **un** déclencheur à plat (calendrier ou heures de marche) au lieu d'une liste JSON ; modifiable seulement en brouillon, copié avec une nouvelle version ; à la création d'une machine, un plan par ligne : code `PM-<machine>-T<n>`, première échéance un intervalle après la création, compteur = compteur d'heures de la machine (ligne ignorée si la machine n'en a pas).
7. **Historique de démonstration** : OT préventifs écrits directement « Clôturé » (sans le circuit, comme la génération), avec pointage (coûts), tâches « OK », dates réelles ; environ 5 % annulés, 7 % réalisés en retard, et quelques échéances récentes encore ouvertes (en retard) ; sans pièces (le stock historique est celui du lot 8).

## Review Focus

1. Plan suspendu ou gamme obsolète : pas de projection `FORECAST` (rien ne sera généré).
2. Compteur sans moyenne journalière : pas de date projetée, la ligne reste sans échéance (pas d'erreur).
3. Route sans arrêt : refusée à l'enregistrement d'un plan qui la cible.
4. Modèle publié : ses plans ne se modifient pas (`409`/`400` comme la nomenclature).
5. Prévisionnel d'un utilisateur limité à un site : ne voit que les plans de ses sites.

---

### Task 1: Prévisionnel et échéancier d'un plan (backend)

**Files:** Create `preventive/services/forecast.py`, `preventive/tests/test_forecast.py` ; Modify `preventive/api.py`.

**Interfaces — Produces:**
- `project(plan, *, after: date, until: date, limit: int | None = None) -> list[date]`
- `forecast(plans, *, start: date, months: int = 12, today: date | None = None) -> dict` → `{"start", "months": ["YYYY-MM"...], "rows": [{"plan", "code", "name", "site_code", "target_code", "job_plan_code", "status", "occurrences": [{"date", "status", "work_order", "work_order_code"}]}], "summary": {"due", "done", "late", "skipped", "rate"}}`
- `plan_schedule(plan, *, today=None) -> {"next": [date ×≤5], "history": [{"id", "code", "pm_due_date", "base_state", "actual_end"}]}`
- API : `GET /pm-plans/forecast/?site=&start=YYYY-MM-DD&months=12`, `GET /pm-plans/{id}/schedule/`.

- [ ] Tests (`test_forecast.py`) : mensuel à date fixe projeté 12 fois sur 12 mois ; OT clôturé → `DONE`, OT annulé → `SKIPPED`, OT ouvert échu → `LATE`, OT ouvert à venir → `PLANNED` ; taux = 1/3 avec un fait, un en retard, un sauté ; plan suspendu sans `FORECAST` ; compteur sans moyenne sans projection ; `plan_schedule` donne 5 dates croissantes et l'historique ; API : forecast filtré par site, schedule 200.
- [ ] Les voir échouer, implémenter, les voir passer.

### Task 2: Routes d'inspection

**Files:** Modify `preventive/models.py` (+ `InspectionRoute`, `RouteStop`, `PMPlan.route`, contrainte « une seule des trois cibles »), migration `preventive/0002_routes` ; `work/models/execution.py` (`WorkOrderTask.asset`), migration work ; `preventive/services/routes.py` (`save_route(route, *, stops, actor=None)`), `services/plans.py` (cible route), `services/generation.py` (tâches par arrêt, kit × arrêts) ; `preventive/api.py` (`InspectionRouteViewSet` `/inspection-routes/`, stops imbriqués ; `PMPlanSerializer.route`) ; `core/system_roles.py` (`PM_MODELS` + `inspectionroute`) ; `work/api` (tâche : `asset`, `asset_code`) ; tests `test_routes.py`.

- [ ] Tests : route enregistrée avec arrêts ordonnés ; machine d'un autre site refusée ; plan sur route sans arrêt refusé ; OT généré : cible = zone, une tâche par arrêt × tâche de gamme avec `asset`, kit × nombre d'arrêts ; API CRUD (technicien en lecture seule).
- [ ] Échouer, implémenter, passer.

### Task 3: Plans préventifs des modèles de machine

**Files:** Modify `preventive/models.py` (+ `TemplatePmPlan`), migration `0003` ; `assets/services/templates.py` (`register_version_extension`, appelé à la fin de `new_version`) ; `preventive/services/templates.py` (`add_template_plan`, `update_template_plan`, `delete_template_plan`, `copy_template_plans(source, target, user)`, `instantiate_plans(template, machine, created)`) ; `preventive/apps.py` (enregistrement des deux extensions) ; `preventive/api.py` (`TemplatePmPlanViewSet`, route `machine-templates/{template_pk}/pm-plans`, droits du modèle) ; tests `test_templates.py`.

- [ ] Tests : ajout en brouillon, refus sur un modèle publié ; nouvelle version → plans copiés ; création d'une machine depuis le modèle → un plan par ligne, première échéance un intervalle plus tard, déclencheur compteur sur le compteur d'heures, ligne compteur ignorée sans compteur ; API liste et création.
- [ ] Échouer, implémenter, passer.

### Task 4: Écrans

**Files:** `features/preventive/{api.ts, ForecastPage.tsx, PlanScheduleDialog.tsx, RoutesPage.tsx, PmPlansPage.tsx}`, `features/machine-templates/TemplatePmPlansTab.tsx` + onglet dans `TemplatePage.tsx`, `router.tsx`, `Sidebar.tsx` (Prévisionnel, Routes), locales, fixtures (droits `inspectionroute`, `templatepmplan` côté modèle), tests `forecast.test.tsx`, `routes.test.tsx`, `template-pm-plans.test.tsx`.

- [ ] Tests : tableau 12 colonnes avec états et taux affiché, bascule calendrier ; échéancier d'un plan (5 dates, historique) ; création d'une route avec deux arrêts ; onglet « Préventif » d'un modèle en brouillon (ajout) et lecture seule publié.
- [ ] Échouer, implémenter, passer ; lint, typecheck, format, build.

### Task 5: Jeu, documentation, vérifications

**Files:** `preventive/seed_history.py` (`seed_preventive_history(org)` : 3 routes et leurs plans hebdomadaires, plans sur 2 modèles, 18 mois d'OT préventifs jusqu'à environ 300 OT au total), enregistré après `seed_preventive` ; `test_seed_history.py` ; docs E52, § 5.4, 02, 03, 04, README, CLAUDE.md, graphe ; vérifications complètes ; essai de bout en bout ; registre.

- [ ] Test du jeu (idempotent, ≥ 200 OT préventifs historiques, taux de réalisation entre 80 et 95 %, aucun e-mail), échouer, implémenter, passer.
- [ ] pytest complet, ruff, makemigrations --check, schéma, frontend complet, seed ×2, redémarrage, e2e.
