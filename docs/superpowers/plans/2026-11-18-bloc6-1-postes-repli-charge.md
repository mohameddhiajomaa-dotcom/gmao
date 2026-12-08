# Bloc 6.1 « Postes, repli par équipe et charge par personne » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (exécution native, choix de l'utilisateur). Étapes en cases à cocher.

**Goal:** rendre le planning lisible poste par poste : postes de chaque site visibles dans l'organisation, postes de chaque personne en fond du Gantt (plage horaire et dépôt calés dessus), équipes repliables avec une ligne de synthèse, tableau de charge par personne avec filtre.

**Architecture:** `planning.events` renvoie en plus `shifts` (créneaux de `availability.shifts`, un seul calcul par personne, réutilisé pour la capacité) et `loads` (charge / capacité de chaque personne pour chaque jour). Le reste est de l'écran : fonctions pures dans `features/planning/gantt.ts` (niveau de charge, plage horaire, recalage, synthèse d'équipe), Gantt à ressources parentes (équipes), tableau `PersonLoadTable`, section `ShiftsSection` de la page Organisation (API `shift-types` et `work-calendars` existantes).

**Tech Stack:** Django 5/DRF, pytest ; React/TS, FullCalendar 6.1.22 (ressources, licence non commerciale E5), TanStack Query, Vitest + MSW.

**Spec:** `docs/superpowers/specs/2026-11-18-bloc6-planning-design.md` (validée le 2026-11-18).

## Global Constraints

- Interface en français avec i18n FR/EN ; code en anglais ; aucun commit Git.
- Commandes backend : `docker compose run --rm -e RUN_MIGRATIONS=0 backend <commande>` ; schéma `spectacular --file schema.yml --validate --fail-on-warn` ; `npm run api:types`.
- Seuils de couleur (utilisateur) : charge / capacité ≤ 60 % vert, ≤ 75 % orange, > 75 % rouge ; capacité nulle avec charge = rouge ; ni charge ni capacité = gris « — ».
- Droits et périmètre inchangés (chef d'équipe : son équipe ; planificateur et responsable : le site). Heures seulement, aucun coût.
- Ne jamais modifier le code pendant qu'une suite de tests tourne ; vitest avec `--maxWorkers=2`.

## Review Focus

1. Poste de nuit (22:00 → 06:00) : créneau à cheval sur deux jours → plage du Gantt sur 24 h, recalage au bon jour, couverture « 22:00 → 06:00 (+1 j) ».
2. Personne sans calendrier, ou jour de repos / férié / absence : pas de fond, capacité 0, charge éventuelle en rouge, pas de recalage.
3. Personne sans équipe : ligne parente « Sans équipe », synthèse comprise.
4. Filtre « Personne » vers une personne absente de la période ou d'une autre équipe → liste vide propre, pas d'erreur ; changer d'équipe remet le filtre à « Toutes ».
5. Utilisateur sans droit de lecture des postes sur la page Organisation → section masquée, le reste de la page inchangé.

---

### Task 1: API — postes et charge par jour dans `planning.events`

**Files:**
- Modify: `backend/apps/work/services/planning.py` (`events`), `backend/apps/work/api/planning.py` (`PlanningShiftSerializer`, `PlanningLoadSerializer`, champs `shifts`, `loads` de `PlanningEventsSerializer`)
- Modify: `backend/schema.yml`, `frontend/src/lib/api/schema.ts`, fixtures MSW de `frontend/src/features/planning/planning.test.tsx` (`shifts: []`, `loads: []`)
- Test: `backend/apps/work/tests/test_planning.py`

**Interfaces:**
- Produces: `events()["shifts"]` = liste de `{employee: UUID, start: datetime, end: datetime, code: str}` triée par début ; `events()["loads"]` = `{employee, day: date, load: Decimal, capacity: Decimal}` pour chaque personne et chaque jour de `start` à `end` ; `overloads` inchangé (= `loads` où `load > capacity`).

- [ ] Test (RED) `test_events_give_shifts_and_daily_loads` (fixture `day_shifts`, technicien de l'équipe, OT de 3 h le lundi à 8 h) : 5 créneaux `J` du lundi au vendredi pour le technicien, le premier de `at(MONDAY, 7)` à `at(MONDAY, 15)` ; `loads` du technicien = 7 jours, lundi `(3.00, 8.00)`, samedi `(0.00, 0.00)` ; `overloads == []`.
- [ ] Test (RED) `test_events_load_over_capacity_stays_an_overload` : 10 h le lundi → `loads` lundi `(10.00, 8.00)` et l'entrée dans `overloads`.
- [ ] Implémentation : `slots = availability.shifts(person, start, end)` puis `availability.capacity(person, start, end, slots=slots)` ; créneaux limités à la fenêtre `[window_start, window_end)`.
- [ ] Vert : `pytest apps/work/tests/test_planning.py` ; schéma validé ; `npm run api:types` ; tsc.

### Task 2: Fonctions du Gantt (pures)

**Files:**
- Create: `frontend/src/features/planning/gantt.ts`
- Test: `frontend/src/features/planning/gantt.test.ts`

**Interfaces:**
- Produces:
  - `type LoadLevel = "none" | "low" | "mid" | "high"` ; `loadLevel(load: number, capacity: number): LoadLevel` (seuils 0,60 / 0,75) ; `LEVEL_CLASSES: Record<LoadLevel, string>` (classes Tailwind clair / sombre).
  - `timeWindow(shifts: {start: string; end: string}[]): {slotMinTime: string; slotMaxTime: string}` : aucun → `05:00:00`–`23:00:00` ; un créneau qui finit un autre jour local que son début → `00:00:00`–`24:00:00` ; sinon heure pleine inférieure du plus tôt début, supérieure de la plus tardive fin.
  - `snapToShift(start: Date, end: Date, shifts: {start: string; end: string; code: string}[]): {start: Date; end: Date; code: string | null}` : `start` dans un créneau → inchangé, `code` null ; sinon premier créneau qui commence le même jour local → décalé au début du créneau (durée gardée), son code ; sinon inchangé.
  - `teamDays(resources: {id: string; team: string | null}[], loads: {employee: string; day: string; load: string; capacity: string}[]): Map<string, Map<string, {load: number; capacity: number}>>` (clé d'équipe `team ?? "none"`).
  - `coverage(shifts: {start_time: string; end_time: string}[]): {from: string; to: string; nextDay: boolean; hours: number} | null`.

- [ ] Tests (RED) : `loadLevel` (0/0 → none ; 4/8 → low ; 4,8/8 → low ; 5,5/8 → mid ; 6/8 → mid ; 6,5/8 → high ; 2/0 → high) ; `timeWindow` (vide ; 07–15 et 06–14 → `06:00:00`–`15:00:00` ; 14:30–22:15 → `14:00:00`–`23:00:00` ; nuit → 24 h) ; `snapToShift` (dans le poste ; avant le poste le même jour → début du poste, durée gardée, code `M` ; jour sans poste → inchangé ; poste de nuit commencé la veille couvrant 03:00 → inchangé) ; `teamDays` (deux personnes d'une équipe additionnées, une sans équipe sous `none`) ; `coverage` (J 07–15 → 07:00 → 15:00, 8 h ; M/AM/N → 06:00 → 06:00 +1 j, 24 h ; vide → null).
- [ ] Implémentation ; vert.

### Task 3: Gantt — postes en fond, plage horaire, recalage au dépôt

**Files:**
- Modify: `frontend/src/features/planning/PlanningCalendar.tsx`, locales (`planning.shift`, `planning.snapped`)
- Test: `frontend/src/features/planning/planning.test.tsx`

- [ ] Test (RED) « affiche les postes en fond » : fixture `shifts` pour Amine (07:00–15:00, `J`) → un élément de fond portant le titre « Poste J » est rendu (sélecteur `.fc-bg-event` ou titre), et la plage commence à 07:00 (en-tête d'heure « 07:00 » présent en vue Gantt jour) — si jsdom ne rend pas la grille horaire, le test porte sur les props calculées via `timeWindow` (Task 2) et la ruling est consignée.
- [ ] Implémentation : événements de fond `shift-<employee>-<start>` (teinte `#dcfce7`, titre « Poste {{code}} ») ; `slotMinTime` / `slotMaxTime` = `timeWindow(data.shifts)` ; dans `receive`, `snapToShift` avec les créneaux de la personne ; si recalé, `toast.info(t("planning.snapped", { code, from, to }))` (« Calé sur le poste {{code}} {{from}}–{{to}} »).
- [ ] Vert : `planning.test.tsx`, `gantt.test.ts`.

### Task 4: Gantt — équipes repliables et ligne de synthèse

**Files:**
- Modify: `frontend/src/features/planning/PlanningCalendar.tsx`, locales (`planning.collapseAll`, `planning.expandAll`, `planning.teamLoad`)
- Test: `frontend/src/features/planning/planning.test.tsx`

- [ ] Test (RED) : la ligne d'équipe « Mécanique » existe ; « Tout replier » masque « Hichem Jlassi », « Tout déplier » le réaffiche ; le choix est relu après un nouveau rendu (stockage du navigateur, lecture et écriture dans `try/catch`).
- [ ] Implémentation : ressources parentes `team:<id|none>` (titre = nom d'équipe ou « Sans équipe »), personnes avec `parentId` ; plus de `resourceGroupField` ; `resourcesInitiallyExpanded` piloté par l'état et `key` du calendrier pour l'appliquer ; événements de synthèse non modifiables sur la ligne d'équipe, un par jour de la période (`allDay`), titre « {{load}} h / {{capacity}} h », couleur selon `loadLevel` ; clé de stockage `gmao.planning.collapsed`.
- [ ] Vert.

### Task 5: Charge par personne et filtre « Personne »

**Files:**
- Create: `frontend/src/features/planning/PersonLoadTable.tsx`
- Modify: `frontend/src/features/planning/PlanningPage.tsx` (filtre « Personne », plage affichée transmise), `PlanningCalendar.tsx` (prop `person`), locales (`planning.person`, `planning.allPeople`, `planning.personLoad`, `planning.total`)
- Test: `frontend/src/features/planning/planning.test.tsx`

- [ ] Tests (RED) : tableau « Charge par personne » ; ligne « Amine Mansour » : lundi « 2 h / 8 h » (niveau `low`, attribut `data-level`), total de la période ; ligne d'en-tête d'équipe « Mécanique » ; case sans poste ni charge « — » ; choisir « Hichem Jlassi » dans « Personne » ne laisse que sa ligne ; un clic sur le nom « Amine Mansour » le sélectionne dans le filtre ; changer d'équipe remet « Toutes les personnes ».
- [ ] Implémentation : colonnes = jours de la plage affichée (`range` de la page), « Total » ; groupes par équipe ; filtre appliqué au Gantt (la personne et sa ligne d'équipe) et au tableau, pas au backlog.
- [ ] Vert.

### Task 6: Organisation — « Postes et horaires » ; docs et vérifications

**Files:**
- Create: `frontend/src/features/reference/organisation/ShiftsSection.tsx`
- Modify: `frontend/src/features/reference/organisation/OrganisationPage.tsx`, locales (`organisation.shifts.*`)
- Test: `frontend/src/features/reference/organisation/organisation-shifts.test.tsx`
- Modify: `README.md`, `docs/conception/00-synthese.md` (E60), `CLAUDE.md`

- [ ] Tests (RED) : bloc « Usine de Sfax » : « 3 postes », ligne « N · Nuit · 22:00 – 06:00 · 8 h » marquée « Nuit », « Plage couverte : 06:00 → 06:00 (+1 j), 24 h », régime « 3×8 · cycle de 21 jours » ; lien « Modifier dans Équipes et régimes » vers `/teams/schedules` ; sans `people.view_shifttype` → section absente.
- [ ] Implémentation : `useShiftTypes()` et `useWorkCalendars()` (tous sites), noms des sites depuis `me.sites`, `coverage` (Task 2) ; section visible si `hasPerm(me, "people.view_shifttype")` sur un site.
- [ ] Vérifications : ruff, format, `makemigrations --check`, schéma ; suite backend complète ; eslint, prettier, tsc, vitest complet ; `seed_demo` ×2 sur la base de développement ; essai de bout en bout `GET /planning/events/` (semaine courante, site de Sfax) : `shifts` et `loads` non vides, `overloads` ⊂ `loads`.
- [ ] Docs : README (parcours « Planning » bloc 6.1), E60 dans la synthèse, état dans CLAUDE.md ; registre (suites, relecture, mineurs).
