# Bloc 6.4 « Planning en 3 onglets » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (exécution native). Étapes en cases à cocher.

**Goal:** une page Planning plus belle et plus lisible, en trois onglets (Gantt · Charge et capacité · Backlog), avec la barre de filtres du plan 6.3 appliquée aux trois. Le Gantt se lit par équipes ou par personnes, et hachure la semaine d'échéance pendant qu'on glisse un préventif. Le deuxième onglet donne des chiffres clés, des phrases de synthèse et des courbes qui disent où ça coince.

**Architecture:**
- Serveur : `planning.events` et `planning.backlog` sont enrichis des champs nécessaires au filtre et aux synthèses.
- Interface : le filtre est évalué dans le navigateur par `features/filters/evaluate` avec le catalogue `features/planning/fields.ts`.
- Les synthèses sont des fonctions pures dans `features/planning/synthesis.ts`.
- La page se découpe en `PlanningPage` (barre, onglets, état partagé), `GanttTab` (calendrier actuel, volet du backlog, niveau de détail), `LoadTab` et `BacklogTab`.

**Tech Stack:** Django 5/DRF ; React/TS, FullCalendar 6.1.22, Recharts, TanStack Query, Vitest + MSW.

**Spec:** `docs/superpowers/specs/2026-11-18-bloc6-2-planning-filtres-design.md` (§ D).

## Global Constraints

- Seuils (utilisateur) : ≤ 60 % vert, ≤ 75 % orange, > 75 % rouge ; capacité nulle avec charge : rouge ; ni l'un ni l'autre : gris. On réutilise `loadLevel` et `LEVEL_COLORS` de `gantt.ts`.
- Droits et périmètre inchangés. Les déplacements passent par `useAssign` (fiche de confirmation du plan 6.2).
- Les vues enregistrées utilisent la ressource `planning`. Le filtre est inscrit dans `?f=`.
- Interface en français avec i18n FR/EN, thème clair et sombre (classes Tailwind avec les tokens existants) ; aucun commit Git ; vitest avec `--maxWorkers=2`.

## Review Focus

1. Une période sans aucune donnée (site sans personne ni OT) affiche des chiffres clés à 0, des synthèses « rien à signaler », et des graphiques vides propres.
2. Un filtre qui ne garde aucune personne affiche « Aucune personne ne correspond au filtre » dans le Gantt et dans les tableaux, et le backlog reste filtré seulement par les règles d'OT.
3. Le mode « grisés » garde les OT hors filtre visibles mais atténués (opacité 0,35) et non déplaçables. Le mode « masqués » les retire.
4. Changer de période (semaine suivante) garde le filtre, l'onglet et le niveau de détail.
5. Un préventif sans `pm_due_date` (OT ordinaire) ne produit ni hachure ni ⚠.

---

### Task 1: API — champs de filtre et de synthèse

**Files:**
- Modify: `backend/apps/work/services/planning.py` (`_event`, `backlog`, `events`), `backend/apps/work/api/planning.py` (sérialiseurs), schéma, types, et les fixtures MSW de `frontend/src/features/planning/planning.test.tsx`.
- Test: `backend/apps/work/tests/test_planning.py` (ajouts).

**Interfaces:**
- Produces :
  - Chaque affectation (`assignments[]`, `to_reassign[]`) et chaque ligne de backlog gagne :
    - `wo_category: str` (`wo_type.system_category`) et `wo_type_label` ;
    - `team: UUID|null` et `team_name: str` (équipe de l'OT) ;
    - `pm_due_date: date|null`, `due_week_start: date|null` et `due_week_end: date|null` ;
    - `out_of_week: bool`, qui ne concerne que les affectations planifiées, et vaut `false` dans le backlog ;
    - `overdue: bool` (`due_date < maintenant` et OT ouvert) ;
    - `asset_code: str`, `asset_criticality: str` et `asset_class: UUID|null` ;
    - `location_ids: [UUID]` : la chaîne des emplacements de la cible, de la racine à la feuille. Pour une machine, c'est la chaîne de son emplacement ; pour une cible emplacement, sa propre chaîne.
  - `resources[]` gagne `trades: [{id, code}]` et `primary_trade: UUID|null`.
  - `events` gagne `locations: [{id, name}]` (emplacements cités) et `asset_classes: [{id, name}]`.
  - Une fonction commune `_wo_fields(order, zone) -> dict` dans `planning.py`, utilisée par `_event` et `backlog`, et `due_week(pm_due_date) -> (lundi, dimanche)`, partagée avec `move_checks` (6.2).
- [ ] **Step 1 : tests.**
  - `test_events_carry_filter_fields` : un préventif `pm_due_date=24/11` placé le 03/12 donne `out_of_week is True`, `due_week_start == 23/11`, `due_week_end == 29/11` et une chaîne `location_ids` non vide. `resources[0]["trades"]` contient MEC.
  - `test_backlog_carries_filter_fields` : `wo_category` et `pm_due_date`.
- [ ] **Step 2 :** lancer pytest sur `test_planning.py`. Résultat attendu : ÉCHEC.
- [ ] **Step 3 :** écrire le code. Ajouter les `select_related` et `prefetch_related` (`work_order__wo_type`, `work_order__asset__location`, `work_order__team`) pour éviter les requêtes N+1. La chaîne des emplacements vient de leur `path` : les ids sont résolus en une seule requête pour tous les chemins.
- [ ] **Step 4 :** relancer pytest sur `apps/work/tests/test_planning*.py`, puis `spectacular`, `api:types` et `tsc`. Résultat attendu : tout passe.

### Task 2: Catalogue de filtre et synthèses (fonctions pures)

**Files:**
- Create: `frontend/src/features/planning/fields.ts`, `frontend/src/features/planning/synthesis.ts`
- Test: `frontend/src/features/planning/fields.test.ts`, `frontend/src/features/planning/synthesis.test.ts`

**Interfaces:**
- Consumes : `evaluate`, `hasFieldOf` et `FieldDef` de `features/filters` ; `PlanningEvents` et `BacklogRow` de `./api` ; `loadLevel` de `./gantt`.
- Produces :
  - `PLANNING_FIELDS: FieldDef[]` (avec ses libellés i18n), dont les clés sont :
    - OT : `wo_category`, `wo_type`, `priority`, `base_state`, `due_date`, `pm_due_date`, `out_of_week`, `overdue`, `asset`, `asset_criticality`, `location`, `trade`, `wo_team` ;
    - Personne : `team`, `person`, `person_trade`, `shift`, `on_call`, `absent` ;
    - Charge : `peak_load_pct`, `free_hours`, `overloaded`.
  - `OT_KEYS` et `PERSON_KEYS` (Set).
  - `planningSource(data: PlanningEvents | undefined, backlog: BacklogRow[], teams): FieldSource` : options tirées des données, sans appel serveur.
  - `applyPlanningFilter(tree, data, backlog, today) -> {people: Set<string>, assignments: Set<string>, backlog: Set<string>}` : identifiants qui correspondent. Les règles sont celles de la conception D : une personne doit satisfaire les règles de personne et, si l'arbre a des règles d'OT, avoir au moins un OT correspondant dans la période ; le backlog est évalué avec la personne neutre.
  - `personStats(data) -> Map<employeeId, {peakPct: number, freeHours: number, overloaded: boolean, shifts: Set<string>, onCall: boolean, absent: boolean}>`.
  - `fieldCounts(field, data, backlog) -> Map<string, number>` : nombre d'OT par valeur, pour les pastilles.
  - `PRESETS(meTeams: string[], period: {from, to}) -> {id, label, tree}[]` : Mon équipe, Préventifs de la période, Hors semaine d'échéance, Surchargés, Urgences P1, Personnes libres (`peak_load_pct lte 60`).
  - `synthesis(data, load: LoadCapacity | undefined, backlog, people: Set<string>) -> {kpis: {loadPct, load, capacity, tightestTrade: {code, name, pct} | null, freestDay: {day, freeHours} | null, backlogHours, overloadedPeople, outOfWeek}, byDay: {day, load, capacity, over}[], byTrade: {trade, code, name, load, capacity, pct}[], byTeam: {team, name, days: {day, load, capacity}[]}[], alerts: {level: "red" | "orange" | "info", text: string, team?: string, day?: string}[]}` :
    - la charge par métier et par jour = heures des affectations par `trade_code` ;
    - la capacité par métier = capacité des personnes dont c'est le `primary_trade` ;
    - les phrases (i18n) :
      - « {jour} : {équipe} à {pct} % ({métier} : {charge} h demandées / {capacité} h disponibles) » pour chaque couple équipe et jour au-delà de 75 % (rouge) ;
      - « {jour} : {free} h libres, le jour le plus libre » ;
      - « {backlog} h à planifier, {free} h libres sur la période : tout peut être placé » ou « … : il manque {gap} h ».
- [ ] **Step 1 : tests.**
  - `applyPlanningFilter` :
    - le type préventif ne garde que les personnes ayant un préventif dans la période ;
    - l'équipe A ne garde que les personnes de l'équipe A, sans réduire le backlog d'un OT de l'équipe B (règle de personne neutre pour le backlog) ;
    - `wo_team` réduit le backlog ;
    - un arbre vide garde tout ;
    - `peak_load_pct lte 60` garde les personnes libres.
  - `synthesis` :
    - une personne à 7,5 h / 8 h donne une alerte rouge (94 %) ;
    - le backlog de 63 h face à 118 h libres donne la phrase « tout peut être placé » ;
    - sans données : kpis à 0 et `alerts` réduites à « rien à signaler ».
  - `PRESETS` : 6 entrées, et « Hors semaine » vaut `out_of_week is_true`.
- [ ] **Step 2 :** lancer vitest sur ces fichiers. Résultat attendu : ÉCHEC.
- [ ] **Step 3 :** écrire le code.
- [ ] **Step 4 :** relancer vitest sur ces fichiers. Résultat attendu : tout passe.

### Task 3: Page en 3 onglets, barre de filtres, onglet Backlog

**Files:**
- Modify: `frontend/src/features/planning/PlanningPage.tsx` (en-tête, `FilterBar`, `Tabs`, état partagé : arbre via `useUrlFilter`, mode masqué ou grisé, période, onglet mémorisé dans `?tab=`).
- Create: `frontend/src/features/planning/BacklogTab.tsx` (tableau pleine largeur, filtré, avec « Proposer des intervenants » et « À réaffecter »).
- Modify: `frontend/src/features/planning/BacklogPanel.tsx` (devient le volet du Gantt et accepte une liste déjà filtrée), i18n.
- Test: `frontend/src/features/planning/planning.test.tsx` (mise à jour), `frontend/src/features/planning/planning-tabs.test.tsx`.

**Interfaces:**
- Consumes : `FilterBar` (6.3) avec `source = planningSource(...)`, `presets = PRESETS(...)`, `quickFields = ["team", "person", "trade", "shift", "location", "wo_category", "priority", "base_state"]`, `counts = fieldCounts`, `resource = "planning"` et `count` = « {n} personnes · {m} OT » ; `applyPlanningFilter`.
- Produces : `GanttTab` et `LoadTab` reçoivent `{data, backlog, match: ReturnType<typeof applyPlanningFilter>, mode: "hide" | "dim", onRange, assign, ...}`.
- [ ] **Step 1 : tests.**
  - Les trois onglets s'affichent, avec « Backlog (n) ».
  - Cliquer « Backlog » affiche le tableau.
  - Le filtre rapide « Urgences P1 » réduit le tableau du backlog à l'OT P1 et met à jour le compteur.
  - Le filtre est gardé en changeant d'onglet.
  - `?tab=load` ouvre l'onglet « Charge et capacité ».
  - Les tests existants de `planning.test.tsx` restent verts, après adaptation de la navigation vers l'onglet Gantt.
- [ ] **Step 2 :** lancer vitest. Résultat attendu : ÉCHEC.
- [ ] **Step 3 :** écrire le code. En-tête compact : titre et sous-titre du site, puis la `FilterBar`, puis les onglets.
- [ ] **Step 4 :** relancer vitest sur `src/features/planning`. Résultat attendu : tout passe.

### Task 4: Onglet Gantt

**Files:**
- Create: `frontend/src/features/planning/GanttTab.tsx`
- Modify: `frontend/src/features/planning/PlanningCalendar.tsx`, en lui retirant les boutons « Tout replier / Tout déplier » et le stockage local :
  - prop `detail: "teams" | "people"` (mode Équipes : ressources d'équipe repliées, sauf celles dépliées à la main, gardées dans l'état de la page ; mode Personnes : tout déplié) ;
  - prop `match` et `mode` (masqué : événements et ressources retirés ; grisé : `classNames: ["opacity-35"]`, `editable: false`) ;
  - `eventDragStart` / `eventDragStop` → `dragging: {due_week_start, due_week_end} | null`, qui ajoute un événement de fond hachuré (`display: "background"`, `classNames: ["planning-due-week"]`) sur toutes les ressources ;
  - le même état est alimenté depuis le volet du backlog (`onDragStart` de la carte : mousedown sur une carte de préventif) ;
  - les événements `out_of_week` portent `⚠ ` dans le titre et `classNames: ["planning-out-of-week"]` (contour rouge).
- Modify : `frontend/src/index.css` (ou la feuille du planning, existante, à vérifier) : `.planning-due-week` (hachures `repeating-linear-gradient` aux tokens primaires) et `.planning-out-of-week`.
- Test: `frontend/src/features/planning/planning-gantt.test.tsx`

**Interfaces:**
- Consumes : `match`, `mode`, `useAssign` (fiche 6.2).
- [ ] **Step 1 : tests** (jsdom ne rend pas les barres FullCalendar : tester les fonctions qui construisent `events` et `resources`, à extraire dans `gantt.ts` en `buildCalendar(data, {person, match, mode, detail, expanded, dragging, viewType, t, number}) -> {events, resources, hours}`).
  - En mode masqué, un OT hors filtre est absent.
  - En mode grisé, il est présent, avec `editable: false` et la classe `opacity-35`.
  - `dragging` ajoute un fond `planning-due-week` du 23/11 au 30/11.
  - Un OT `out_of_week` a un titre qui commence par « ⚠ ».
  - Le mode Équipes donne des ressources d'équipe avec `expanded` faux, sauf l'équipe dépliée.
  - L'écran : le sélecteur « Détail : Équipes | Personnes » existe, et les boutons « Tout replier » ont disparu.
- [ ] **Step 2 :** lancer vitest. Résultat attendu : ÉCHEC.
- [ ] **Step 3 :** écrire le code. Avec FullCalendar, le dépliage par ressource passe par `resourceGroupLaneContent` / `resourcesInitiallyExpanded` et la recréation (`key`) quand le mode change. En mode Équipes, un clic sur la ligne d'équipe (`resourceLabelDidMount` / `resourceLabelContent` avec bouton) bascule `expanded` dans l'état de la page puis recrée le calendrier en gardant la vue et la date (mécanisme `position` existant). Le volet du backlog se replie (bouton « « » / « » »), sur une largeur de 16 rem.
- [ ] **Step 4 :** relancer vitest sur `src/features/planning`. Résultat attendu : tout passe.

### Task 5: Onglet « Charge et capacité »

**Files:**
- Create: `frontend/src/features/planning/LoadTab.tsx` (chiffres clés, alertes, courbe par jour, barres par métier, synthèse par équipe cliquable, charge par personne regroupée par équipe et repliable, tendance sur 4 semaines par métier en petits graphiques).
- Modify: `frontend/src/features/planning/PersonLoadTable.tsx` (regroupement par équipe repliable, personnes filtrées par `match.people`) et `LoadCapacity.tsx` (devient « Tendance sur 4 semaines » en petits graphiques par métier, avec une `ComposedChart` charge et capacité).
- Test: `frontend/src/features/planning/planning-load.test.tsx`

**Interfaces:**
- Consumes : `synthesis` (tâche 2). Le clic sur une case de la synthèse par équipe appelle `onFocus({team, day})`, qui fait passer la page sur l'onglet Gantt avec une règle `team in [id]` ajoutée à l'arbre et la date du calendrier sur ce jour (prop `initialDate` de `GanttTab`).
- [ ] **Step 1 : tests.**
  - Les chiffres clés affichent « 78 % », « 63 h » et « 3 » (fixtures).
  - L'alerte rouge « Méca A à 94 % » est visible.
  - La phrase du backlog est visible.
  - Le tableau « Synthèse par équipe » a une case « 94 % » de classe rouge.
  - Cliquer cette case bascule sur l'onglet Gantt, et l'étiquette « Équipe : Méca A » apparaît dans la barre.
  - La charge par personne est regroupée par équipe, et un clic sur l'équipe la replie.
  - Une période vide affiche « Rien à signaler ».
- [ ] **Step 2 :** lancer vitest. Résultat attendu : ÉCHEC.
- [ ] **Step 3 :** écrire le code avec Recharts : `ComposedChart` qui contient `Area` (charge), `Line` (capacité, en pointillés) et `Bar` (dépassement, rouge) ; `BarChart` horizontal pour les métiers, avec des `Cell` colorées par seuil. Mise en page en cartes (`rounded-lg border bg-card p-4`) sur une grille de deux colonnes à partir de `lg`.
- [ ] **Step 4 :** relancer vitest sur `src/features/planning`, puis eslint, tsc et prettier. Résultat attendu : tout passe.

### Task 6: Livraison du bloc et vérifications

**Files:** `README.md` (Planning, filtres, déplacements, gamme), `docs/conception/00-synthese.md` (E63), `CLAUDE.md` (état des plans 6.2 à 6.4), registre `.superpowers/sdd/2026-11-18-bloc6-4-planning-onglets/progress.md`.

- [ ] **Step 1 :** E63 dans la synthèse ; mettre à jour le README.
- [ ] **Step 2 :** vérifications complètes :
  - backend : ruff (check et format), `makemigrations --check`, `spectacular`, pytest complet ;
  - frontend : vitest complet, eslint, tsc, prettier ;
  - `seed_demo` deux fois, avec des sorties identiques ;
  - essai de bout en bout sur la base de développement : `GET /planning/events/` contient les nouveaux champs ; `POST` hors semaine renvoie 409 ; `GET /work-orders/?where=…` filtre ; `GET /filters/work_orders/suggest/?q=…` répond.
- [ ] **Step 3 :** relecture globale (sans sous-agent) d'après les Review Focus des plans 6.2, 6.3 et 6.4 ; écarts mineurs consignés dans les registres.
