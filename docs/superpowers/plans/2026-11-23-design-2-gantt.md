# Refonte 2 « Gantt du Planning » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Gantt lisible : affectations en cartes à liseré de priorité, jauges de charge par équipe et par jour, fonds discrets, week-ends et jour courant marqués, légende, barre d'outils au thème, backlog compact.

**Architecture:** le modèle (`features/planning/calendar-model.ts`) calcule l'apparence (fonctions pures testées) et la passe dans `extendedProps` ; deux composants de contenu (`GanttContent.tsx` : `AssignmentCard`, `TeamLoadGauge`) sont rendus par `eventContent` de FullCalendar ; le reste est du CSS sous `.planning-calendar` (`index.css`) et une légende dans `GanttTab.tsx`.

**Tech Stack:** FullCalendar 6.1.22 (resource-timeline), React, Tailwind, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-23-refonte-design-design.md` (choix 12 à 16).

## Global Constraints

- Couleurs des priorités (04 § 2.5) : P1 `#dc2626`, P2 `#ea580c`, P3 `#d97706`, P4 `#2563eb`, P5 `#6b7280`.
- Seuils de charge (bloc 6) : ≤ 60 % vert, ≤ 75 % orange, au-delà rouge — `loadLevel` existant (`gantt.ts`), inchangé.
- Glisser-déposer, redimensionnement, réception depuis le backlog, clic vers l'OT : inchangés.
- Pas de nouvelle dépendance ; libellés FR/EN.
- Registre : `.superpowers/sdd/2026-11-23-design-2-gantt/progress.md`.

## Review Focus

1. Une affectation « à réaffecter » ou « forcée » doit rester reconnaissable (bordure tiretée orange, point violet) malgré le passage à un liseré de priorité.
2. Une équipe sans capacité un jour (week-end) mais avec de la charge : jauge pleine rouge, pas de division par zéro.
3. Grisé (mode « grisés ») : les cartes hors filtre restent atténuées.
4. Une carte très courte (30 min en vue semaine) : le code de l'OT reste lisible (titre tronqué).
5. Vue mois et vue semaine (hors timeline) : les cartes s'affichent sans la jauge d'équipe (pas de ressource).

---

### Task 1: Apparence calculée par le modèle

**Files:**
- Modify: `frontend/src/features/planning/calendar-model.ts`, `frontend/src/features/planning/gantt.ts` (ajouter `PRIORITY_COLORS`, `teamLoad`)
- Test: `frontend/src/features/planning/planning-gantt.test.ts` (attentes de couleur mises à jour), `frontend/src/features/planning/gantt.test.ts`

**Interfaces:**
- Produces (dans `gantt.ts`) :
  ```ts
  export const PRIORITY_COLORS: Record<1 | 2 | 3 | 4 | 5, string>;
  export type AssignmentLook = { stripe: string; reassign: boolean; overridden: boolean };
  export function assignmentLook(event: { priority: number; to_reassign: boolean; check_result: string | null }): AssignmentLook;
  export type TeamLoad = { load: number; capacity: number; percent: number; ratio: number; level: LoadLevel };
  export function teamLoad(load: number, capacity: number): TeamLoad; // ratio borné à [0, 1] ; capacity 0 et load > 0 → ratio 1, percent null-safe (Infinity évité : percent = 100)
  ```
  Événements d'affectation : `backgroundColor` et `borderColor` `"transparent"`, `textColor` hérité, `extendedProps` + `{ look: AssignmentLook, code, title, machineCode: event.machine?.code ?? null, outOfWeek }` ; événements « team-load » : couleur transparente, `extendedProps: { kind: "team-load", load: TeamLoad, label }`.

- [ ] **Step 1: Tests rouges** : `gantt.test.ts` › `priority stripes follow the colour code` (P1…P5 → les cinq couleurs ; priorité hors bornes → P5) ; `› reassign and overridden flags` ; `› team load ratio and level` (`teamLoad(12, 48)` → `percent 25`, `level "low"` ; `teamLoad(40, 48)` → `level "high"` ; `teamLoad(6, 0)` → `ratio 1`, `level "high"` ; `teamLoad(0, 0)` → `ratio 0`, `level "none"`). `planning-gantt.test.ts` : l'événement d'affectation P1 porte `extendedProps.look.stripe === "#dc2626"` et `backgroundColor === "transparent"` ; l'événement de charge porte `extendedProps.load.percent`.
- [ ] **Step 2: Lancer** `docker compose run --rm frontend npx vitest run src/features/planning/gantt.test.ts src/features/planning/planning-gantt.test.ts` → FAIL.
- [ ] **Step 3: Implémenter** dans `gantt.ts` et `buildCalendar`.
- [ ] **Step 4: Relancer** + `planning.test.tsx` → PASS.
- [ ] **Step 5: Registre.**

### Task 2: Rendu, fonds, légende, barre d'outils, backlog

**Files:**
- Create: `frontend/src/features/planning/GanttContent.tsx` (`AssignmentCard`, `TeamLoadGauge`, `PersonLabel`), test `frontend/src/features/planning/gantt-content.test.tsx`
- Modify: `PlanningCalendar.tsx` (`eventContent`, `resourceLabelContent` des personnes avec initiales, `slotLabelFormat` discret), `GanttTab.tsx` (`GanttLegend`), `BacklogPanel.tsx` (cartes compactes), `calendar-model.ts` (couleurs des fonds : poste `#ecfdf5`, absence `#e5e7eb` + classe `gantt-absence` hachurée, astreinte `#e0f2fe`, fermeture `#fef3c7`, surcharge `#fee2e2`), `index.css` (bloc `.planning-calendar` : variables `--fc-button-*` au thème, `.fc-day-sat`/`.fc-day-sun` ombrés, `.fc-day-today` surligné, hauteur des lignes de personnes, `.gantt-absence` hachures), locales (`planning.legend.*`).

**Interfaces:**
- Consumes: `AssignmentLook`, `TeamLoad` (Task 1).
- Produces:
  ```tsx
  AssignmentCard({ code, title, machineCode, look, outOfWeek }: …) // <div data-stripe={look.stripe} title="code · titre · machine">
  TeamLoadGauge({ load, label }: { load: TeamLoad; label: string }) // role="meter" aria-valuenow={percent} aria-valuemin 0 aria-valuemax 100 aria-label={label}
  PersonLabel({ name }: { name: string }) // initiales (2 lettres) + nom
  GanttLegend() // <ul aria-label="Légende du planning">
  ```

- [ ] **Step 1: Tests rouges** (`gantt-content.test.tsx`) :
  - `assignment card shows code, title and machine with its priority stripe` : `AssignmentCard` P2 → texte « OT-2026-00333 », « Fuite d'huile », « PR-250 » ; `data-stripe="#ea580c"` ; avec `reassign` → classe `border-dashed` ; avec `overridden` → élément `aria-label="Affectation forcée"`.
  - `team load gauge` : `TeamLoadGauge` (12 h / 48 h) → `role="meter"` de nom « 12 h / 48 h », `aria-valuenow="25"`, barre remplie à `width: 25%` de couleur verte (`data-level="low"`).
  - `person label initials` : « Karim Trabelsi » → « KT ».
  - `legend` : `GanttLegend` liste « P1 », « P2 », « P3 », « P4-P5 », « Poste », « Absence », « Astreinte », « Fermeture », « Surcharge », « Hors semaine d'échéance ».
- [ ] **Step 2: Lancer** → FAIL.
- [ ] **Step 3: Implémenter** les composants, le branchement `eventContent` (« team-load » → jauge ; « assignment » → carte ; sinon contenu par défaut), la légende sous la barre d'outils de l'onglet Gantt, les cartes du backlog (liseré de priorité, code, P, titre, machine, échéance ; « Candidats » en petit bouton), le CSS.
- [ ] **Step 4: Relancer** tout `src/features/planning` → PASS ; `tsc -b`, `eslint`, `prettier --check` ; **captures** de `/planning` (Gantt semaine, équipes repliées puis personnes) relues : cartes lisibles, jauges, week-end ombré, jour courant, légende.
- [ ] **Step 5: Registre** (+ captures).
