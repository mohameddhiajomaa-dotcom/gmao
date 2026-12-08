# Bloc 6.3 « Moteur de filtres et filtre personnalisé » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (exécution native). Étapes en cases à cocher.

**Goal:** sur les listes OT, DI (tri), machines, articles et personnel, chacun construit le filtre dont il a besoin : champ, condition et valeur, combinés par ET / OU et regroupés. Le filtre s'enregistre, s'épingle dans « Mes filtres », se partage et peut servir par défaut. S'y ajoutent une recherche intelligente et des pastilles. Le même composant servira au Planning (plan 6.4).

**Architecture:**
- Serveur : un moteur déclaratif `apps/common/conditions.py` (champs typés par ressource, validation, construction d'un `Q`), un filtre DRF global actif sur les vues qui déclarent `condition_schema`, et trois points d'API (schéma, options, suggestions).
- Interface : un module `features/filters/`, avec le type `ConditionTree`, l'évaluateur client `evaluate`, ainsi que `ConditionBuilder`, `FilterBar` et `useUrlFilter`.

**Tech Stack:** Django 5/DRF, django-filter, pytest ; React/TS, TanStack Query, shadcn (Popover, Dialog), Vitest + MSW.

**Spec:** `docs/superpowers/specs/2026-11-18-bloc6-2-planning-filtres-design.md` (§ C, choix 5 à 8).

## Global Constraints

- Arbre : `{"op": "and"|"or", "rules": [...]}`. Une règle s'écrit `{"field", "operator", "value"}`. Profondeur ≤ 3, au plus 40 règles. Un `where` invalide renvoie **400** `{"where": ["…"]}`.
- Opérateurs par type :
  - `ref` et `choice` : `in`, `not_in`, `empty`, `not_empty` ;
  - `tree` : `in_tree`, `not_in_tree` ;
  - `text` : `contains`, `not_contains`, `eq`, `starts`, `empty`, `not_empty` ;
  - `number` : `eq`, `ne`, `lt`, `lte`, `gt`, `gte`, `between`, `empty`, `not_empty` ;
  - `date` et `datetime` : `on`, `before`, `after`, `between`, `past`, `next_days`, `last_days`, `empty`, `not_empty` ;
  - `bool` : `is_true`, `is_false`.
- Les dates relatives (`past`, `next_days`, `last_days`, `on`) se calculent au jour local de l'organisation (`Africa/Tunis` par défaut).
- Options et suggestions limitées à l'organisation de l'utilisateur (et au site s'il est donné), avec au plus 50 options et 8 suggestions.
- Les filtres existants des listes sont conservés et se combinent par ET.
- Paramètre d'adresse `f` (JSON encodé en base64url) ; vues enregistrées : `filters.where`.
- Interface en français avec i18n FR/EN ; aucun commit Git ; vitest avec `--maxWorkers=2`.

## Review Focus

1. Un `where` mal formé (JSON cassé, champ inconnu, opérateur interdit pour le type, valeur de mauvais type, UUID invalide) renvoie 400 avec un message, jamais 500.
2. Une règle sur une relation multiple (intervenant de l'OT, métier d'une personne) ne duplique pas les lignes ni ne fausse le `count` de la pagination (`distinct`).
3. Un `not_in` sur une clé étrangère nullable garde les lignes sans valeur. Par exemple, « équipe n'est pas Méca A » garde les OT sans équipe.
4. Un groupe OU vide, ou un arbre sans règle, ne filtre rien.
5. Une vue enregistrée qui cite une option supprimée (une équipe archivée) se rouvre sans erreur. L'étiquette affiche alors « (supprimé) ».

---

### Task 1: Moteur de conditions (serveur)

**Files:**
- Create: `backend/apps/common/conditions.py`
- Test: `backend/apps/common/tests/test_conditions.py`

**Interfaces:**
- Produces :
  - `@dataclass Field(key: str, label: str, group: str, type: str, lookup: str | None = None, q: Callable[[str, Any, Context], Q] | None = None, choices: list[tuple[str, str]] | None = None, options: Callable[[Context, str], QuerySet] | None = None, option_label: Callable[[Model], str] | None = None, tree_path: str | None = None, many: bool = False, suggest: bool = False)`.
  - `@dataclass Context(user, site_id: str | None, today: date)`.
  - `@dataclass Schema(resource: str, fields: list[Field])`, avec `.field(key) -> Field`.
  - `register(schema: Schema)` et `get_schema(resource) -> Schema` (lève `KeyError`).
  - `OPERATORS: dict[str, list[str]]`, conforme aux Global Constraints.
  - `parse_where(raw: str) -> dict` : JSON vers dict, et `ValidationError({"where": [...]})` en cas d'erreur.
  - `build_q(schema, tree, ctx) -> tuple[Q, bool]` : le booléen indique si une règle `many` est présente, donc s'il faut un `distinct`.
- Sémantique :
  - Pour une règle `ref` ou `choice`, `in` vaut `Q(**{f"{lookup}__in": values})`. `not_in` vaut `~Q(in)`, ce qui garde les nulls d'une FK (Review Focus 3, à vérifier par un test).
  - `empty` vaut `Q(lookup__isnull=True)`, ou `""` pour du texte.
  - Pour `tree`, `in_tree` avec une liste d'ids vaut un OU de `Q(**{f"{tree_path}__startswith": node.path})`, où `node` est cherché par `options(ctx, "")`. `tree_path` est par exemple `asset__path` ou `location__path`.
  - Pour `datetime`, `on` couvre le jour local. `past` vaut `< maintenant`. `next_days` N couvre de maintenant à maintenant + N jours, et `last_days` N de maintenant − N jours à maintenant.
  - `between` prend `[a, b]` et l'intervalle est inclusif.
  - Pour les nombres, la valeur est convertie en `Decimal`. Les booléens n'ont pas de valeur.
  - Un groupe vide vaut `Q()`.

- [ ] **Step 1 : tests**, avec un schéma de test sur le modèle `WorkOrder` (fixtures de `apps/work/tests/conftest.py` : importer ou recréer `make_wo`, `team`, `machine`).
  - `test_in_and_not_in_keeps_nulls` : trois OT, l'un dans l'équipe A, un autre dans B, le dernier sans équipe. `not_in [A]` donne 2.
  - `test_or_group` : priorité `in [1]` OU équipe `in [B]`.
  - `test_nested_depth_limit` : une profondeur de 4 donne une `ValidationError`.
  - `test_rule_limit` : 41 règles donnent une erreur.
  - `test_unknown_field_and_operator` : chacun donne une erreur.
  - `test_bad_uuid` : erreur.
  - `test_tree_in_machine_includes_components` : une règle sur la machine inclut les OT de son composant.
  - `test_datetime_next_days_and_past`.
  - `test_number_between`.
  - `test_empty_tree_is_noop`.
  - `test_parse_where_bad_json`.
- [ ] **Step 2 :** lancer `pytest apps/common/tests/test_conditions.py`. Résultat attendu : ÉCHEC (import).
- [ ] **Step 3 :** écrire `conditions.py`. La validation lève `django.core.exceptions.ValidationError({"where": [msg]})`, et les messages sont en français avec gettext.
- [ ] **Step 4 :** relancer le fichier. Résultat attendu : tout passe.

### Task 2: Schémas des cinq listes, filtre DRF, API schéma / options / suggestions, vues épinglées

**Files:**
- Create : `backend/apps/common/api/conditions.py` (`ConditionFilterBackend`, `FilterSchemaView`, `FilterOptionsView`, `FilterSuggestView`). Les schémas vont dans chaque app :
  - `backend/apps/work/conditions.py` : `work_orders`, `work_requests` ;
  - `backend/apps/assets/conditions.py` : `assets` ;
  - `backend/apps/inventory/conditions.py` : `items` ;
  - `backend/apps/people/conditions.py` : `employees`.
  Chaque schéma s'enregistre dans le `ready()` de son app.
- Modify :
  - `config/settings/base.py` : ajouter `"apps.common.api.conditions.ConditionFilterBackend"` aux `DEFAULT_FILTER_BACKENDS`, en premier ;
  - `config/api_v1.py` : routes `filters/<str:resource>/schema/`, `filters/<str:resource>/options/<str:field>/`, `filters/<str:resource>/suggest/` ;
  - attribut `condition_schema = "<resource>"` sur `WorkOrderViewSet`, `WorkRequestViewSet`, `AssetViewSet`, `ItemViewSet` et `EmployeeViewSet` ;
  - `apps/core/models/saved_views.py` : `is_pinned = BooleanField(default=False)`, ressources `("work_requests", "Demandes d'intervention")` et `("planning", "Planning")`, migration `core` ;
  - `apps/core/api/saved_views.py` : `is_pinned` dans les champs.
- Test: `backend/apps/common/tests/test_conditions_api.py`

**Interfaces:**
- Produces :
  - `GET /api/v1/filters/{resource}/schema/` renvoie `{resource, fields: [{key, label, group, type, operators: [str], choices: [{value, label}] | null, has_options: bool}]}`, avec 404 pour une ressource inconnue. Le droit est le même que la lecture de la liste (`work.view_workorder`, `work.view_workrequest`, `assets.view_asset`, `inventory.view_item`, `people.view_employee`), sinon 403.
  - `GET …/options/{field}/?search=&site=&ids=` renvoie `[{id, label}]` (50 au plus, triés). `ids=a,b` résout des libellés connus, pour réafficher une vue enregistrée.
  - `GET …/suggest/?q=&site=` renvoie `[{field, field_label, value, label}]` (8 au plus). La requête passe sur les champs `suggest=True` ; une saisie de moins de 2 caractères donne `[]`.
  - Le paramètre `where` est accepté et documenté (`OpenApiParameter("where", str)`) sur les cinq listes et leur export.
  - `SavedView.is_pinned`.
- Champs (vérifier chaque `lookup` sur les modèles avant de l'écrire) :
  - `work_orders`, groupe **OT** :
    - type (`wo_type`, ref) ;
    - catégorie de type (`wo_type__system_category`, choice : PREVENTIVE, CORRECTIVE, IMPROVEMENT, d'après les catégories existantes) ;
    - statut (`status`, ref) ;
    - état système (`base_state`, choice `BaseState`) ;
    - priorité (choice 1 à 5) ;
    - équipe (ref) ;
    - responsable (`lead_employee`, ref) ;
    - intervenant (`assignments__employee`, ref, many) ;
    - métier prévu (`assignments__trade`, ref, many) ;
    - plan préventif (`pm_plan`, ref) ;
    - échéance (`due_date`, datetime) ;
    - échéance préventive (`pm_due_date`, date) ;
    - début prévu (`planned_start`, datetime) ;
    - créé le (`created_at`, datetime) ;
    - heures estimées (number) ;
    - arrêt de production (bool) ;
    - en retard (bool, `q` : `due_date < maintenant` et `base_state` dans `OPEN_STATES`).

    Groupe **Machine** :
    - machine (tree, `asset__path`, suggest) ;
    - emplacement (tree, `location__path` OU `asset__location__path`, suggest) ;
    - criticité (`asset__criticality`, choice d'après les choix du modèle) ;
    - classe (`asset__asset_class`, ref) ;
    - centre de coût (`cost_center`, ref).

    Les champs code et titre en texte sont marqués suggest.
  - `work_requests` : statut, urgence, source (choices du modèle), machine (tree), emplacement (tree), symptôme (ref), arrêt de production, demandée le (datetime), demandeur (`requested_by`, ref vers l'utilisateur, libellé = nom complet).
  - `assets` : nature (`node_type`), classe, emplacement (tree `location__path`), criticité, statut, fabricant (`manufacturer`, ref), année (number), mise en service (date), fin de garantie (date), centre de coût.
  - `items` : catégorie (ref), criticité, stratégique, consommable, réparable (bool), politique de stock, politique d'approvisionnement, suivi (choices), coût de référence (number), statut de revue (choice).
  - `employees` : équipe (ref, suggest), métier (`trades__trade`, ref, many), fonction (`job_title`), service (`department`), catégorie, statut, type de contrat (choices), date d'embauche (date).

- [ ] **Step 1 : tests.**
  - `test_schema_lists_fields_and_operators` : `work_orders` contient `team` avec les opérateurs `in`, `not_in`, `empty` et `not_empty`.
  - `test_schema_requires_list_permission` : un demandeur obtient 403 sur `employees`.
  - `test_list_where_filters_and_counts_distinct` : OT avec deux intervenants et `where` sur l'intervenant donne `count == 1`.
  - `test_list_bad_where_is_400`.
  - `test_export_follows_where`.
  - `test_options_scoped_to_organisation` : l'équipe d'une autre organisation est absente.
  - `test_options_ids_resolve_labels`.
  - `test_suggest_machine_by_code` : `q="P3"` renvoie la machine.
  - `test_suggest_short_query_empty`.
  - `test_saved_view_pinned_roundtrip`.
  - `test_planning_resource_accepted`.
- [ ] **Step 2 :** lancer les tests. Résultat attendu : ÉCHEC.
- [ ] **Step 3 :** écrire le backend. `ConditionFilterBackend.filter_queryset(request, queryset, view)` : si la vue n'a pas `condition_schema` ou si `where` est absent, il renvoie le queryset tel quel. Sinon, il appelle `build_q` et ajoute un `distinct()` si besoin. Une `DjangoValidationError` devient une `rest_framework.exceptions.ValidationError`. `get_schema_operation_parameters` documente `where`. `Context.today` est le jour local de l'organisation (`timezone.localdate`, fuseau de l'organisation).
- [ ] **Step 4 :** relancer pytest sur ce fichier, puis `apps/work apps/assets apps/inventory apps/people apps/core`, la migration, `spectacular` et `npm run api:types`. Résultat attendu : tout passe.

### Task 3: Composants d'interface : arbre, évaluateur, constructeur, barre de filtres

**Files:**
- Create dans `frontend/src/features/filters/` :
  - `types.ts` ;
  - `evaluate.ts` (et `evaluate.test.ts`) ;
  - `api.ts` (`useFilterSchema`, `useFilterOptions`, `useFilterSuggest`) ;
  - `url.ts` (`encodeTree`, `decodeTree`, `useUrlFilter`) ;
  - `ConditionBuilder.tsx` ;
  - `FieldChip.tsx` (pastille et petite fenêtre) ;
  - `SmartSearch.tsx` ;
  - `FilterBar.tsx` ;
  - `filters.test.tsx`.
- Modify : `frontend/src/features/saved-views/api.ts` (`is_pinned`, ressources `work_requests` et `planning`), i18n (`filters.*`).

**Interfaces:**
- Produces :
  - `type Rule = {field: string; operator: string; value?: unknown}` ; `type Group = {op: "and" | "or"; rules: (Rule | Group)[]}` ; `type ConditionTree = Group` ; `EMPTY_TREE: Group = {op: "and", rules: []}`.
  - `type FieldDef = {key; label; group; type: "ref" | "choice" | "tree" | "text" | "number" | "date" | "datetime" | "bool"; operators: string[]; choices?: {value: string; label: string}[]; hasOptions?: boolean}`.
  - `type FieldSource = {fields: FieldDef[]; loadOptions: (field: string, search: string) => Promise<{id: string; label: string}[]>; resolveLabels?: (field: string, ids: string[]) => Promise<{id: string; label: string}[]>; suggest?: (q: string) => Promise<{field: string; field_label: string; value: string; label: string}[]>}`. Les listes en construisent un à partir de l'API, et le Planning à partir de ses données.
  - `evaluate(tree, read: (field: string) => unknown | undefined, today: Date): boolean | null` : `undefined` signifie que le champ ne s'applique pas à cette entité, ce qui rend la règle neutre (`null`). Un ET ignore les `null`, un OU aussi, et un groupe entièrement `null` vaut `null`. Les sémantiques suivent les opérateurs serveur. Pour `tree`, la valeur lue est la liste des ids de la chaîne d'ancêtres.
  - `hasFieldOf(tree, keys: Set<string>): boolean`.
  - `useUrlFilter(): [ConditionTree, (tree) => void]` : lit et écrit `?f=` avec `window.history.replaceState`.
  - `<FilterBar source resource presets? quickFields? tree onChange count? counts? hidden?: {mode: "hide" | "dim", onMode}>` :
    - `presets: {id; label; tree: ConditionTree}[]` ;
    - `quickFields: string[]` (pastilles) ;
    - `counts?: (field) => Map<string, number>` (nombre par option, fourni par le Planning) ;
    - `resource: SavedViewResource` (vues : « ★ Mes filtres » = épinglées, menu « ★ Vues »).
  - `<ConditionBuilder source tree onApply preview?: (tree) => Promise<number> | number>`.
- [ ] **Step 1 : tests.**
  - `evaluate.test.ts` : `in` et `not_in` (avec null) ; ET et OU ; neutre `undefined` ; groupe neutre ; `between` ; `next_days` ; `tree`.
  - `filters.test.tsx` (MSW sur `/filters/work_orders/...`) :
    - le constructeur ajoute « Équipe est dans Mécanique » puis un groupe OU « Priorité est dans P1 » / « En retard est oui » ; « Enregistrer et appliquer » renvoie l'arbre attendu (`toEqual`) ;
    - la condition proposée change avec le type ;
    - l'aperçu affiche « 9 résultats » ;
    - la recherche intelligente sur « p3 » propose la machine P3, et la choisir ajoute la règle `asset in_tree [id]`, affichée en étiquette ;
    - la pastille « Équipe » permet de cocher, puis Confirmer, et ajoute la règle ;
    - « Tout effacer » vide l'arbre ;
    - enregistrer une vue épinglée envoie un POST `saved-views` avec `is_pinned: true` et `filters.where` ; la vue apparaît dans « Mes filtres » ;
    - `?f=` relu au montage.
- [ ] **Step 2 :** lancer vitest sur ces fichiers. Résultat attendu : ÉCHEC.
- [ ] **Step 3 :** écrire les composants d'après la maquette `planning-filters-v2.html` :
  - lignes « Où / ET / OU » (le premier opérateur logique du groupe se choisit sur la 2e ligne et vaut pour tout le groupe) ;
  - liste des champs groupée, avec recherche ;
  - éditeur de valeur selon le type : multi-choix avec recherche (options), texte, nombre, deux nombres, date, deux dates, N jours ;
  - « + condition », « + groupe (OU) », 🗑 ;
  - champs « Nom » et cases « épingler dans Mes filtres », « partager avec mon site », « par défaut à l'ouverture » ;
  - boutons « Effacer », « Enregistrer et appliquer », et « Appliquer sans enregistrer » quand le nom est vide.

  Le résumé des règles actives se fait en étiquettes (« Équipe : Mécanique ✕ », et « Filtre personnalisé (4 conditions) ✕ » pour un groupe).
- [ ] **Step 4 :** relancer vitest sur `src/features/filters`, puis eslint, tsc et prettier. Résultat attendu : tout passe.

### Task 4: Brancher les cinq listes

**Files:**
- Modify :
  - `frontend/src/features/work-orders/WorkOrdersPage.tsx` et `api.ts` (`where` dans `WorkOrderListParams` / `listQuery`, export compris) ;
  - `frontend/src/features/work-requests/TriagePage.tsx` / `TriagePanel.tsx` et son api ;
  - `frontend/src/features/assets/AssetsPage.tsx` et son api ;
  - `frontend/src/features/items/ItemsPage.tsx` et son api ;
  - `frontend/src/features/employees/EmployeesPage.tsx` et son api ;
  - `frontend/src/features/filters/server-source.ts` (`useServerSource(resource, site)` → `FieldSource`).
- Test: `frontend/src/features/filters/lists.test.tsx`

**Interfaces:**
- Consumes : `FilterBar`, `useUrlFilter` et l'API de la tâche 2.
- Produces : chaque liste envoie `where=JSON.stringify(tree)` quand l'arbre a des règles. L'aperçu du constructeur appelle la liste avec `page_size=1` (ou `page=1`) et lit `count`. Les vues enregistrées gardent leurs filtres actuels et y ajoutent `where`. `SavedViewMenu` reste en place pour les listes qui l'ont, et la `FilterBar` y ajoute « Mes filtres ». Pour la DI, la `FilterBar` utilise la ressource `work_requests`.
- [ ] **Step 1 : tests.**
  - Liste des OT : une règle construite (équipe) se retrouve dans la requête `GET /work-orders/?…&where=…` (MSW capture le paramètre) ; un filtre existant (statut) reste combiné ; l'export porte `where`.
  - Même vérification minimale (le paramètre `where` est envoyé) pour la DI, les machines, les articles et le personnel.
- [ ] **Step 2 :** lancer les tests. Résultat attendu : ÉCHEC.
- [ ] **Step 3 :** brancher les listes. La `FilterBar` se place au-dessus des filtres existants, avec des `quickFields` par liste :
  - OT : équipe, type, priorité, machine ;
  - DI : statut, urgence, machine ;
  - machines : classe, emplacement, criticité ;
  - articles : catégorie, criticité ;
  - personnel : équipe, métier.

  Le compteur affiché est le `count` de la liste.
- [ ] **Step 4 :** vitest sur `src/features` (fichiers des cinq listes et `filters`), puis eslint et tsc. Les tests existants des listes doivent passer, en ajustant seulement les fixtures MSW pour `/filters/...` si besoin. Résultat attendu : tout passe.

### Task 5: Documentation

**Files:** `README.md` (section filtres), `docs/conception/00-synthese.md` (E62), `CLAUDE.md`, registre `.superpowers/sdd/2026-11-18-bloc6-3-filtres/progress.md`.

- [ ] **Step 1 :** E62 : moteur, opérateurs, listes couvertes, accueil hors champ (choix 5), `is_pinned`.
- [ ] **Step 2 :** lancer ruff (check et format), `makemigrations --check` et `spectacular`. Résultat attendu : propre.
