# Refonte 3 « Feuilles de temps » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** semaine lisible d'un coup d'œil : en-tête en carte avec navigation de semaine, quatre tuiles, barres par jour face au poste, détail par jour plus aéré ; liste « À valider » en cartes.

**Architecture:** `WeekSheet.tsx` garde la logique (actions, formulaire hors OT) et compose deux nouveaux composants purs de `features/timesheets/WeekVisuals.tsx` (`WeekTiles`, `WeekBars`) ; `TimesheetsPage.tsx` : en-tête de semaine (`MyWeek`) et `ToValidate` en cartes. Pas de changement d'API.

**Tech Stack:** React, Tailwind, `StatTiles` (`components/page/StatTiles.tsx`), Vitest.

**Spec:** `docs/superpowers/specs/2026-11-23-refonte-design-design.md` (choix 17 à 22).

## Global Constraints

- Couleurs : OT bleu (`bg-blue-500`), hors OT violet (`bg-violet-500`), au-delà du poste orange (`text-orange-700`), jour sans poste grisé.
- Heures affichées « 9 h », « 1,5 h » (format existant `hours()` de `WeekSheet.tsx`), « 0 h » discret au lieu de « — ».
- Remplissage inchangé (ajouter une ligne hors OT, retirer, soumettre, valider, refuser, rouvrir).
- Registre : `.superpowers/sdd/2026-11-23-design-3-feuilles-de-temps/progress.md`.

## Review Focus

1. Un jour à 12 h pour un poste de 8 h : la barre déborde visiblement du trait du poste (hauteur bornée, pas de débordement hors de la carte).
2. Semaine sans calendrier (`has_calendar: false`, poste 0) : barres à l'échelle des heures pointées, tuile « Poste » à « 0 h », pas de division par zéro.
3. Semaine vide : tuiles à « 0 h », barres vides, aucun « NaN ».
4. Fenêtre de validation (même `WeekSheet` dans une boîte de dialogue) : l'affichage tient dans 4xl.
5. Feuille refusée : le motif reste affiché au-dessus des tuiles.

---

### Task 1: Ma semaine (en-tête, tuiles, barres, détail)

**Files:**
- Create: `frontend/src/features/timesheets/WeekVisuals.tsx`, test `frontend/src/features/timesheets/week-visuals.test.tsx`
- Modify: `WeekSheet.tsx` (tuiles et barres au-dessus du tableau ; résumé textuel remplacé par les tuiles, la ligne des heures supplémentaires « non couvertes » gardée ; « 0 h » discret), `TimesheetsPage.tsx` (`MyWeek` : carte d'en-tête « ‹ 23 – 29 nov. 2026 › » avec boutons « Semaine précédente » / « Semaine suivante » gardés comme noms accessibles), locales.

**Interfaces:**
- Produces:
  ```tsx
  WeekTiles({ week }: { week: WeekView["week"] }) // StatTiles : « Sur OT », « Hors OT », « Poste », « Au-delà du poste » (tone "orange" si excess > 0)
  WeekBars({ days }: { days: WeekView["week"]["days"] }) // <ul aria-label="Heures par jour"> ; un <li aria-label="lun. 23/11 : 9 h pointées, poste 8 h"> par jour ; barres OT et hors OT empilées ; trait du poste ; échelle = max(10 h, max(total, poste) de la semaine)
  ```

- [ ] **Step 1: Tests rouges** (`week-visuals.test.tsx`) :
  - `tiles sum the week` : `WeekTiles` avec `wo_hours 9`, `other_hours 1.5`, `capacity 40`, `excess 1` → tuiles « Sur OT 9 h », « Hors OT 1,5 h », « Poste 40 h », « Au-delà du poste 1 h » (cette dernière en orange).
  - `bars per day against the shift` : `WeekBars` → 7 éléments de liste ; lundi `aria-label` « lun. 23/11 : 9 h pointées, poste 8 h » ; samedi (poste 0) porte `data-off="true"`.
  - `empty week shows zeros` : semaine vide → « 0 h » partout, aucun « NaN ».
  - `timesheets.test.tsx` (existant) reste vert : tableau « Semaine », lien de l'OT, « non couvertes : 1 h », ajout et soumission.
- [ ] **Step 2: Lancer** `docker compose run --rm frontend npx vitest run src/features/timesheets` → FAIL.
- [ ] **Step 3: Implémenter.**
- [ ] **Step 4: Relancer** → PASS.
- [ ] **Step 5: Registre.**

### Task 2: « À valider » en cartes

**Files:**
- Modify: `TimesheetsPage.tsx` (`ToValidate`), `timesheets.test.tsx` (le valideur trouve la liste par son nom)

**Interfaces:**
- Produces: `<ul aria-label="À valider">` ; une carte par feuille : nom (bouton qui ouvre la fenêtre de décision, comme aujourd'hui), équipe, « semaine du … », statut, total « 47 h » et, s'il y en a, « 7 h au-delà du poste » en orange (la liste ne connaît pas le poste : pas de barre face au poste).

- [ ] **Step 1: Test rouge** : dans « le valideur refuse une feuille avec un motif », `findByRole("list", { name: "À valider" })` au lieu du tableau ; nouvelle assertion : la carte d'Amine Mansour contient « Mécanique », « 47 h » et « 7 h au-delà du poste ».
- [ ] **Step 2: Lancer** → FAIL.
- [ ] **Step 3: Implémenter** à partir de `total_hours` et `overtime_hours`.
- [ ] **Step 4: Relancer** timesheets + suite complète Vitest, `tsc -b`, `eslint`, `prettier --check` ; **captures** de `/timesheets` (Ma semaine, À valider) relues.
- [ ] **Step 5: Documentation de la refonte** : `00-synthese` (ligne E84), `04-ecrans` § 2.1 (coquille livrée : modules, barre de module) et § 2.5 si des couleurs changent, README (section « Refonte du design » avec le parcours et les captures avant/après), CLAUDE.md (« État d'avancement » : refonte lancée et exécutée, conception et plans).
- [ ] **Step 6: Registre** (+ captures).
