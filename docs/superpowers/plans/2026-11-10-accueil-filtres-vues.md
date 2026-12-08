# Accueil : filtre de chaque indicateur et vues enregistrées — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Conception validée le 2026-11-10 (« valider ») : `docs/superpowers/specs/2026-11-10-accueil-filtres-vues-design.md`. Maquettes validées : bouton « ▼ Filtre » à côté de « Voir tout », petite fenêtre carrée (onglets par champ, cases à cocher avec recherche et « (Tout sélectionner) », résumé « Choisi : … », « Effacer » et « Confirmer »). Réponses : **plusieurs vues nommées** ; filtre sur **toutes les cartes partagées** (chiffres et listes). Évolution de l'accueil du lot 7.2 (E35), faite avant le lot 11.2 ; écart **E43**.

**Goal:** Sur l'accueil, chaque carte partagée se filtre comme une colonne Excel (site, famille de machines, machine, période selon la carte), son titre et le nom de ses valeurs suivent le filtre, et l'utilisateur enregistre la page entière dans des vues nommées entre lesquelles il bascule.

**Architecture:** Un module `apps/analytics/services/filters.py` lit et contrôle un filtre (`WidgetFilters`), le traduit en sites, clés de machines et bornes de période, et compose titre et libellés ; `Scope` accepte un ensemble de machines. Chaque widget reçoit `(user, filters)` et renvoie son `title` calculé. Les vues nommées sont un modèle `DashboardView` par utilisateur ; `DashboardLayout` garde la disposition de la « Vue par défaut » (lot 7.2, inchangée) et la dernière vue choisie. Côté React, l'état de travail (vue choisie, ordre, filtres) vit dans `HomePage` ; la fenêtre de filtre est un `Popover` Radix.

**Tech Stack:** existant (Django/DRF, React/TS, TanStack Query, `radix-ui` déjà installé) ; aucune dépendance nouvelle.

**Spec:** [docs/superpowers/specs/2026-11-10-accueil-filtres-vues-design.md](../specs/2026-11-10-accueil-filtres-vues-design.md) ; lot 7.2 (E35) ; conception [04-ecrans](../../conception/04-ecrans.md) (accueil).

## Global Constraints

- « Un bouton **« ▼ Filtre »** à côté de « Voir tout » sur chaque carte d'indicateur » ; « **rien n'est recalculé avant « Confirmer »** ; « Effacer » revient au périmètre par défaut de la carte ».
- « **Le titre suit le filtre** : « Indicateurs — Sfax · Presses · 3 derniers mois » ; **le nom de chaque valeur suit la période** : « MTBF (3 mois) » » ; titre et libellés **calculés par le serveur**.
- « Plus de deux valeurs cochées dans un champ : « 3 familles », « 5 machines ». Rien de choisi : le titre d'aujourd'hui. »
- Période, un seul choix : « mois en cours, mois précédent, 3 derniers mois, 12 derniers mois, année en cours, dates choisies (du … au …) » ; comparaison : « la période choisie et la période précédente de même durée ».
- Vues : « une liste « Vue : … » pour basculer, « Enregistrer la vue » (écrase la vue choisie), « Enregistrer sous… » (nouveau nom), renommer et supprimer » ; « Vue par défaut » toujours là ; dernière vue rouverte ; vues propres à chaque utilisateur.
- Anti-objectifs : jamais un site non lisible ; titre toujours conforme au calcul ; pas de recalcul à chaque case ; aucune disposition existante perdue.
- Conventions : services seuls à écrire ; i18n FR/EN ; ruff + format ; `makemigrations --check` ; spectacular sans avertissement ; `npm run api:types` ; `test`, `lint`, `typecheck`, `format:check`, `build` ; `docker compose restart backend worker beat` ; essai par Vite ; ne jamais modifier le code ni ajouter un test pendant qu'une suite tourne.

## Review Focus

- **Vue enregistrée devenue invalide** (machine supprimée, site retiré à l'utilisateur) : la vue s'ouvre, la valeur périmée est retirée sans erreur et la carte calcule sur le reste → tests tâches 2 et 3.
- **Adresse trafiquée** (`?site=` d'un site non lisible, `?period=` sur une carte sans période, `from` après `to`) : 400, aucune donnée → tests tâches 1 et 2.
- **Changer de vue avec des changements non enregistrés** : confirmation demandée, rien de perdu sans accord → test tâche 5.
- **Réordonner ou masquer dans une vue nommée** : ne touche pas la « Vue par défaut » et marque la vue « modifiée » ; dans la « Vue par défaut », l'enregistrement immédiat du lot 7.2 continue → tests tâches 3 et 5.
- **Famille et machine cochées ensemble** : la carte calcule sur les machines cochées qui sont dans les familles cochées ; la liste des machines ne propose que celles des sites et familles cochés → tests tâches 1 et 4.

## Décisions de ce plan (rulings à confirmer en relisant)

- **Champs par carte** (tableau de la conception) ; « Pièces à préparer » : site et machine. Cartes personnelles (`my_work_orders`, `my_time`, `team_work_orders`, `my_requests`) : aucun champ, pas de bouton.
- **Périodes** (codes) : `this_month`, `last_month`, `last_3_months` (du 1er du mois M-2 à maintenant, comme « 3 derniers mois » de la page Indicateurs), `last_12_months` (du 1er du mois M-11 à maintenant, comme aujourd'hui), `this_year`, `custom` (`from`, `to` inclus, jours du fuseau de l'organisation). Période précédente : `this_month` → mois précédent entier ; `last_month` → le mois d'avant ; `last_3_months` / `last_12_months` → les 3 / 12 mois civils qui précèdent le début ; `this_year` → du 1er janvier au même jour l'an dernier ; `custom` → autant de jours juste avant.
- **Libellés** : sans période choisie, ceux d'aujourd'hui ; avec une période, « {indicateur} ({période}) » et « {indicateur} (période précédente) ».
- **Titres courts** : `site_kpis` « Indicateurs », `month_costs` « Coûts » ; les autres gardent leur titre. Valeurs du titre : nom du site, nom de la famille, code de la machine, libellé de la période.
- **« Vue par défaut »** : modèle du rôle + disposition personnelle du lot 7.2 (ordre et masquage enregistrés aussitôt, comme aujourd'hui) ; on peut y filtrer, mais pour garder des filtres il faut « Enregistrer sous… » (« Enregistrer la vue » n'existe que pour une vue nommée). Au plus **20 vues** par utilisateur ; nom de 1 à 80 caractères, unique pour l'utilisateur (sans casse), différent de « Vue par défaut ».
- **Valeurs périmées** : retirées à la lecture d'une vue (`sanitize`) ; à l'écriture et dans `?site=…`, une valeur inconnue ou non lisible est refusée (400).
- **« Voir tout »** : vers `/indicators`, porte `site` (un seul site coché), `asset` (une seule machine cochée) et la période (`last3m`, `last12m`, `thisYear`, sinon `custom` avec `from` / `to`) ; les autres cartes gardent leur lien.

## Structure des fichiers

```text
backend/apps/analytics/
├── services/filters.py           # WidgetFilters, parse, sanitize, périodes, titres, options
├── services/scope.py             # + machine_keys
├── services/dashboard.py         # + vues nommées, vue active
├── widgets.py                    # widgets (user, filters), fields, short_title, title
├── models.py                     # + DashboardView, DashboardLayout.active_view
├── api/dashboard.py              # filtres en paramètres, filter-options, vues
├── seed.py                       # vues de démonstration
└── tests/{test_filters,test_widget_filters,test_views,test_seed_views}.py
frontend/src/components/ui/popover.tsx
frontend/src/features/home/
├── WidgetFilter.tsx              # bouton « ▼ Filtre » + petite fenêtre
├── ViewsBar.tsx                  # « Vue : … », enregistrer, enregistrer sous, renommer, supprimer
├── WidgetCard.tsx · HomePage.tsx · dashboard-api.ts
└── home-filters.test.tsx · home-views.test.tsx
```

---

### Task 1: Filtres d'une carte : lecture, droits, périmètre, périodes, titres

**Files:**
- Create: `backend/apps/analytics/services/filters.py`, `backend/apps/analytics/tests/test_filters.py`
- Modify: `backend/apps/analytics/services/scope.py`

**Interfaces:**
- Produces:
  - `FIELDS = ("site", "family", "machine", "period")` ; `PERIODS = ("this_month", "last_month", "last_3_months", "last_12_months", "this_year", "custom")`.
  - `@dataclass(frozen=True) WidgetFilters(sites: tuple[UUID, ...] = (), families: tuple[UUID, ...] = (), machines: tuple[UUID, ...] = (), period: str = "", start: date | None = None, end: date | None = None)` ; `is_empty -> bool` ; `count -> int` (champs filtrés) ; `as_dict() -> dict` (`{"sites": [...], "families": [...], "machines": [...], "period": "", "from": None, "to": None}`, UUID en texte, dates ISO).
  - `parse(data: Mapping, *, fields: tuple[str, ...], user) -> WidgetFilters` : accepte un dict (`sites`, `families`, `machines`, `period`, `from`, `to`) ou les paramètres d'URL (`site`, `family`, `machine` répétés) ; `ValidationError` (clés `site`, `family`, `machine`, `period`, `from`) pour : champ hors `fields`, site non lisible (`work.view_workorder` ou `assets.view_asset` sur ce site), famille hors organisation ou pas `MACHINE_FAMILY`, machine supprimée ou hors des sites lisibles, période inconnue, `custom` sans `from`/`to` ou `from > to`.
  - `sanitize(data: Mapping, *, fields, user) -> WidgetFilters` : même lecture, valeurs invalides retirées sans erreur.
  - `site_ids(user, perm: str, filters) -> list[UUID]` (sites où `perm`, réduits aux sites cochés) ; `machine_keys(filters) -> frozenset[str] | None` (clés de racine `path[:32]` des machines cochées, réduites aux familles cochées ; familles seules : leurs machines ; rien : `None`).
  - `bounds(filters, *, tz, now) -> tuple[datetime, datetime] | None` et `previous_bounds(filters, *, tz, now) -> tuple[datetime, datetime] | None` (selon les définitions du plan ; `None` sans période).
  - `period_label(filters) -> str` (« mois en cours », « mois précédent », « 3 derniers mois », « 12 derniers mois », « année en cours », « du 01/09/2026 au 30/09/2026 ») ; `title(base: str, short: str, filters, *, user) -> str` (« Indicateurs — Usine de Sfax · Presses · 3 derniers mois » ; plus de deux valeurs : « 3 sites », « 3 familles », « 5 machines » ; vide : `base`).
  - `options(fields, *, user) -> dict` : `{"sites": [{id, label}], "families": [{id, label}], "machines": [{id, label, site, family}], "periods": [{code, label}]}` (listes vides pour les champs absents ; machines non réformées des sites lisibles ; familles qui ont au moins une machine sur ces sites).
  - `Scope.machine_keys: frozenset[str] | None = None` appliqué dans `_target` (OT et DI dont la machine racine est dans l'ensemble) et `machines()`.

- [ ] **Step 1: Écrire `test_filters.py`** : `test_parse_reads_query_params_and_dicts` ; `test_unreadable_site_is_refused` (technicien de Sfax, site de Sousse → `ValidationError` clé `site`) ; `test_field_outside_the_card_is_refused` (`period` avec `fields=("site",)`) ; `test_custom_period_needs_ordered_dates` ; `test_sanitize_drops_stale_values` (machine supprimée, site retiré → retirés, le reste gardé) ; `test_machine_keys_intersect_families_and_machines` ; `test_bounds_and_previous_bounds` (aujourd'hui fixé au 2026-11-10, fuseau Africa/Tunis : `last_3_months` = 2026-09-01 → maintenant, précédente 2026-06-01 → 2026-09-01 ; `this_month` précédente = octobre entier ; `custom` 2026-09-01..2026-09-30 → précédente 2026-08-02..2026-09-01 ; `this_year` précédente 2025-01-01 → 2025-11-10) ; `test_title_follows_the_filter` (« Indicateurs — Usine de Sfax · Presses · 3 derniers mois » ; trois familles → « 3 familles » ; vide → titre de base) ; `test_options_are_limited_to_readable_sites` ; `test_scope_machine_keys_restrict_work_orders`.
- [ ] **Step 2: Les voir échouer** (`ModuleNotFoundError: apps.analytics.services.filters`).
- [ ] **Step 3: Écrire `filters.py` et `Scope.machine_keys`.**
- [ ] **Step 4: Les voir passer ; `pytest apps/analytics` ; ruff.**

---

### Task 2: Cartes filtrées, titres calculés, valeurs possibles

**Files:**
- Create: `backend/apps/analytics/tests/test_widget_filters.py`
- Modify: `backend/apps/analytics/widgets.py`, `backend/apps/analytics/api/dashboard.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: tâche 1.
- Produces:
  - `Widget(code, title, data, available=…, fields: tuple[str, ...] = (), short_title: str | None = None)` ; `Widget.render(user, filters: WidgetFilters) -> dict` ; chaque fonction de données prend `(user, filters)` ; `_result(...)` ajoute `"title"` (= `filters.title(...)`).
  - Champs : `site_kpis`, `month_costs` : les quatre ; `top_machines` : site, famille, période ; `wo_by_status`, `backlog`, `overdue_work_orders`, `unassigned_work_orders`, `pending_approvals`, `requests_to_triage`, `stopped_machines` : site, famille, machine ; `parts_to_prepare` : site, machine ; cartes personnelles : aucun.
  - `GET /dashboard/widgets/{code}/?site=&family=&machine=&period=&from=&to=` → `{code, title, total, items, values}` (400 si filtre refusé) ; `GET /dashboard/widgets/{code}/filter-options/` → `WidgetFilterOptions` (`fields`, `sites`, `families`, `machines`, `periods`).
- [ ] **Step 1: Écrire `test_widget_filters.py`** : `test_unfiltered_cards_are_unchanged` (mêmes valeurs et libellés qu'avant pour `site_kpis` et `month_costs`) ; `test_site_kpis_on_a_period_and_family` (titre « Indicateurs — Presses · 3 derniers mois », libellés « Disponibilité (3 derniers mois) », « Disponibilité (période précédente) », « MTBF (3 derniers mois) » ; valeurs égales à `reliability.metrics` du même `Scope`) ; `test_month_costs_previous_period` ; `test_lists_follow_site_and_machine` (`overdue_work_orders` sur une machine ; total et lignes réduits) ; `test_personal_card_refuses_filters` (`my_work_orders?site=…` → 400) ; `test_forged_site_is_refused` (400, aucune donnée) ; `test_filter_options_of_a_card` (`top_machines` : `machines == []`, périodes présentes ; technicien : seulement Sfax).
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Adapter les widgets et l'API ; schéma.**
- [ ] **Step 4: Les voir passer ; suite `apps/analytics` (les tests du lot 7.2 restent verts) ; suite complète ; ruff ; spectacular.**

---

### Task 3: Vues nommées et vue active

**Files:**
- Create: `backend/apps/analytics/tests/test_views.py`, migration
- Modify: `backend/apps/analytics/models.py`, `services/dashboard.py`, `api/dashboard.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: tâches 1 et 2.
- Produces:
  - `DashboardView(BaseModel)` : `user` (FK, `related_name="dashboard_views"`), `name` (80), `widgets` (JSON `[{code, visible, filters}]`) ; unicité `(user, Lower(name))`. `DashboardLayout.active_view` (FK `DashboardView`, null, `SET_NULL`).
  - `dashboard.layout_for(user)` : entrées `{code, title, visible, fields, filters}` de la vue active (filtres passés par `sanitize`, codes indisponibles retirés, nouveaux codes ajoutés masqués), sinon de la « Vue par défaut » (filtres vides) ; `dashboard.views_of(user) -> list[{id, name}]` (par nom) ; `create_view(user, name, widgets) -> DashboardView` (devient active) ; `update_view(view, *, name=None, widgets=None)` ; `delete_view(view)` ; `activate(user, view | None)` ; erreurs : nom vide, trop long, « Vue par défaut », déjà pris (`ValidationError` clé `name`), plus de 20 vues (`code="too_many_views"`), filtre refusé (clé `widgets`).
  - API : `GET /dashboard/` → `{widgets, views, active_view}` ; `POST /dashboard/views/` `{name, widgets}` → 201 `{id, name}` ; `PUT /dashboard/views/{id}/` `{name?, widgets?}` ; `DELETE /dashboard/views/{id}/` ; `PUT /dashboard/active-view/` `{view: uuid | null}` → `{widgets, views, active_view}`. Une vue d'un autre utilisateur → 404. `PUT /dashboard/layout/` inchangé (« Vue par défaut »).
- [ ] **Step 1: Écrire `test_views.py`** : `test_default_view_is_unchanged` (sans vue, `GET /dashboard/` = lot 7.2 + `fields`, `filters` vides, `views == []`, `active_view is None`) ; `test_save_as_creates_and_activates` ; `test_save_overwrites_the_view` ; `test_view_names_are_unique_per_user` (« presses sfax » refusé après « Presses Sfax » ; « Vue par défaut » refusé ; un autre utilisateur peut le reprendre) ; `test_twenty_views_at_most` ; `test_switching_back_to_default_keeps_its_layout` ; `test_stale_values_are_dropped_on_read` ; `test_another_users_view_is_not_found` ; `test_layout_put_does_not_touch_named_views`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire modèle, migration, services, vues ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `makemigrations --check` ; spectacular.**

---

### Task 4: Bouton « ▼ Filtre » et petite fenêtre

**Files:**
- Create: `frontend/src/components/ui/popover.tsx` (Radix `Popover` de `radix-ui`, style shadcn), `frontend/src/features/home/WidgetFilter.tsx`, `home-filters.test.tsx`
- Modify: `frontend/src/features/home/WidgetCard.tsx`, `dashboard-api.ts`, locales FR/EN, `schema.ts`

**Interfaces:**
- Consumes: API des tâches 2 et 3.
- Produces:
  - `type WidgetFilters = { sites: string[]; families: string[]; machines: string[]; period: string; from: string | null; to: string | null }` ; `EMPTY_FILTERS` ; `filterCount(filters) -> number` ; `useWidget(code, filters)` (clé de requête avec les filtres ; paramètres répétés `site`, `family`, `machine`) ; `useWidgetOptions(code, enabled)`.
  - `<WidgetFilter code fields filters onConfirm>` : bouton « ▼ Filtre » / « ▼ Filtre (n) » ; fenêtre : onglets « Site », « Famille », « Machine », « Période » (seulement ceux de la carte) ; liste à cocher avec « Rechercher » et « (Tout sélectionner) » ; machines limitées aux sites et familles cochés ; période en choix unique (boutons radio) avec « Du » et « Au » pour les dates choisies ; « Choisi : … » ; « Effacer » (filtres vides, confirmés aussitôt) et « Confirmer » (désactivé si dates incomplètes). Les cases cochées ne déclenchent aucune requête de données avant « Confirmer ».
  - `WidgetCard` : props `filters`, `onFilters` ; titre = `data.title ?? widget.title` ; bouton absent si `widget.fields` est vide ; « Voir tout » porte le filtre vers `/indicators` (décisions du plan).
- [ ] **Step 1: Écrire `home-filters.test.tsx`** (MSW) : « Filtre » ouvre la fenêtre avec les onglets de la carte ; cocher « Presses » n'envoie aucune requête de données ; « Confirmer » redemande la carte avec `family=<id>` et affiche le titre renvoyé « Indicateurs — Presses · 3 derniers mois » et « Filtre (2) » ; « Rechercher » réduit la liste ; « (Tout sélectionner) » coche tout ; la liste des machines suit le site coché ; « Effacer » revient au titre de base ; « Mes OT » n'a pas de bouton « Filtre » ; « Voir tout » d'« Indicateurs » filtré sur un site mène à `/indicators?site=…&period=last3m`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire le composant, la fenêtre, les traductions ; `npm run api:types`.**
- [ ] **Step 4: Les voir passer ; `npm run test` (les tests de l'accueil du lot 7.2 restent verts), `lint`, `typecheck`, `format:check`, `build`.**

---

### Task 5: Vues nommées dans l'accueil

**Files:**
- Create: `frontend/src/features/home/ViewsBar.tsx`, `home-views.test.tsx`
- Modify: `frontend/src/features/home/HomePage.tsx`, `dashboard-api.ts`, locales FR/EN

**Interfaces:**
- Consumes: tâches 3 et 4.
- Produces:
  - Hooks `useCreateView()`, `useUpdateView()`, `useDeleteView()`, `useActivateView()`.
  - `HomePage` : état de travail `{ viewId, widgets: {code, visible, fields, filters}[], dirty }` initialisé depuis `GET /dashboard/` ; une confirmation de filtre ou un réordonnancement dans une vue nommée met `dirty` ; dans la « Vue par défaut », réordonner et masquer s'enregistrent aussitôt (lot 7.2), un filtre met `dirty`.
  - `<ViewsBar>` : « Vue : » (liste : « Vue par défaut » puis les vues par nom) ; « Enregistrer la vue » (vue nommée seulement) ; « Enregistrer sous… » (dialogue : nom) ; menu « Renommer », « Supprimer » (confirmation) ; bandeau « Vue modifiée — non enregistrée » avec « Annuler les changements » ; changer de vue avec `dirty` demande « Abandonner les changements non enregistrés ? ».
- [ ] **Step 1: Écrire `home-views.test.tsx`** : la liste montre « Vue par défaut » et « Presses Sfax » ; choisir « Presses Sfax » envoie `PUT /dashboard/active-view/` et les cartes sont demandées avec les filtres de la vue ; confirmer un filtre affiche « Vue modifiée — non enregistrée » ; « Enregistrer la vue » envoie `PUT /dashboard/views/{id}/` avec les filtres ; « Annuler les changements » revient à la vue ; dans la « Vue par défaut », pas de « Enregistrer la vue » et « Enregistrer sous… » envoie `POST /dashboard/views/` `{name: "Sousse 12 mois", widgets: [...]}` ; changer de vue avec des changements demande confirmation (refus : on reste) ; « Supprimer » revient à la « Vue par défaut ».
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire la barre, l'état de travail, les traductions.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `format:check`, `build`.**

---

### Task 6: Vues de démonstration, documentation, vérifications finales

**Files:**
- Create: `backend/apps/analytics/seed.py`, `tests/test_seed_views.py`
- Modify: `backend/apps/analytics/apps.py` (seeder enregistré : `analytics` vient après `work` dans `INSTALLED_APPS`), `docs/conception/00-synthese.md` (E43), `04-ecrans.md` (accueil), `03-api.md` (accueil), `02-modele-de-donnees.md` (`DashboardView`), `README.md`, `CLAUDE.md`

**Interfaces:**
- Produces: `seed_dashboard_views(org) -> str`, idempotent (rien si l'utilisateur a déjà une vue) : pour `responsable@demo.gmao`, « Presses Sfax — 3 mois » (Indicateurs et Coûts : Sfax, famille des presses, 3 derniers mois ; OT en retard : Sfax) et « Sousse — 12 mois » ; pour `direction@demo.gmao`, « Direction — année en cours » ; aucune vue active (chacun arrive sur sa « Vue par défaut »).
- [ ] **Step 1: Écrire `test_seed_views.py`** : deux passages identiques ; les trois vues existent avec des filtres valides (`sanitize` ne retire rien) ; aucune vue active.
- [ ] **Step 2: Le voir échouer.**
- [ ] **Step 3: Écrire le jeu et la documentation** (E43 : filtre par carte, titres calculés par le serveur, vues nommées par utilisateur, « Vue par défaut » = lot 7.2 ; README : parcours du responsable).
- [ ] **Step 4: Vérifications finales** : `pytest` complet ; ruff check et format ; `makemigrations --check` ; spectacular ; frontend `test`, `lint`, `typecheck`, `format:check`, `build` ; `migrate`, `seed_demo` deux fois ; `docker compose restart backend worker beat` ; essai de bout en bout par Vite (filtre d'Indicateurs sur une famille et 3 mois, titre et libellés ; site forgé refusé ; enregistrer sous, basculer, enregistrer, supprimer ; « Vue par défaut » intacte).
