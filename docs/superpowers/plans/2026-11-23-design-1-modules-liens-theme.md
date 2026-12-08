# Refonte 1 « Modules, barre de module, liens et thème » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** menu en modules repliables, barre de module (fil d'Ariane + onglets des pages sœurs) au-dessus de chaque page, liens directs entre écrans liés, thème de couleurs commun.

**Architecture:** une configuration unique `components/layout/modules.ts` alimente la barre latérale (`Sidebar.tsx`, réécrite) et la barre de module (`ModuleNav.tsx`, posée par `AppShell`) ; les sous-menus dans les pages (`StockNav`, `PreventiveNav`, `PeopleTabs`) sont retirés ; `SectionNav` est réutilisé pour les onglets. Les liens entre modules sont des composants de page (bandeau de la fiche machine, pastille santé de l'OT, lien d'un emplacement vers son plan). Le thème passe par les jetons de `index.css`.

**Tech Stack:** React, TanStack Router, Tailwind 4 (jetons shadcn), lucide-react, Vitest + Testing Library.

**Spec:** `docs/superpowers/specs/2026-11-23-refonte-design-design.md` (choix 1 à 11, 23, 24).

## Global Constraints

- Adresses (routes) inchangées ; droits inchangés (chaque page garde `permission` / `anyPermission` de l'actuel `navItems`).
- Aucune nouvelle dépendance. Libellés nouveaux en FR et EN.
- Tests d'écran écrits et vus rouges avant le code. Commandes : `docker compose run --rm frontend npx vitest run <fichiers>` ; `npx tsc -b`, `npx eslint <dossiers>`, `npx prettier --check <dossiers>` dans le même conteneur.
- Pas de Git : chaque tâche se clôt par sa ligne dans le registre `.superpowers/sdd/2026-11-23-design-1-modules-liens-theme/progress.md`.

## Review Focus

1. Une page sans droit ne doit apparaître ni dans le menu ni dans la barre de module (ex. technicien : pas d'Administration, pas d'Achats).
2. Une fiche (`/assets/$id`, `/purchasing/orders/$id`, `/stock/counts/$id`) doit garder la barre de son module avec l'onglet de sa liste actif.
3. Le sous-chemin le plus long l'emporte (`/stock/movements` → Mouvements, pas Stock ; `/teams/schedules` → Plannings d'équipe, pas Équipes).
4. Un module fermé ne doit pas cacher la pastille « à trier » (elle passe sur l'en-tête du module).
5. Le bandeau de la fiche machine ne doit appeler aucune API que l'utilisateur n'a pas le droit de lire (tuile absente plutôt qu'erreur).

---

### Task 1: Configuration des modules

**Files:**
- Create: `frontend/src/components/layout/modules.ts`, `frontend/src/components/layout/modules.test.ts`
- Modify: `frontend/src/locales/{fr,en}/common.json` (`nav.modules.*`, `nav.adminGroups.*`, libellés de pages manquants : Mouvements, Analyses, Rotables, Magasins, Organigramme, Équipes, Plannings d'équipe, Astreintes, Compétences, Habilitations, Formations — reprendre les clés existantes `nav.orgChart`, `nav.teams`, `nav.teamSchedules`, `nav.onCall`, `nav.skills`, `nav.certifications`, `nav.trainings`, `stock.nav.*` quand elles existent)

**Interfaces:**
- Produces:
  ```ts
  export type ModulePage = {
    to: string; labelKey: string; icon: LucideIcon;
    permission?: string; anyPermission?: string[];
    also?: string[];          // préfixes rattachés (ex. "/purchasing/scoring")
    group?: AdminGroup;       // Administration seulement
    badge?: "triage";
  };
  export type AdminGroup = "access" | "reference" | "assets" | "work";
  export type AppModule = { id: ModuleId; labelKey: string; icon: LucideIcon; pages: ModulePage[] };
  export type ModuleId = "home" | "mySpace" | "interventions" | "preventive" | "machines" | "sites"
    | "reliability" | "stock" | "purchasing" | "people" | "steering" | "administration";
  export const MODULES: AppModule[];
  export function canSeePage(me: Me | undefined, page: ModulePage): boolean;
  export function visibleModules(me: Me | undefined): AppModule[]; // pages filtrées, modules vides retirés
  export function locate(pathname: string, modules: AppModule[]): { module: AppModule; page: ModulePage } | null;
  ```
  `locate` : préfixe le plus long parmi `to` et `also` de toutes les pages (`pathname === p || pathname.startsWith(p + "/")`) ; `"/"` seulement en égalité exacte.

- [ ] **Step 1: Tests rouges** (`modules.test.ts`) :
  - `each page belongs to exactly one module` : aucune adresse `to` en double dans `MODULES`.
  - `every app route is reached from a module` : pour chaque clé de `createRouter({ routeTree }).routesByPath` (comme `router.test.ts`), `locate(path)` n'est pas nul, sauf la liste `OUTSIDE = ["/login", "/password-reset", "/password-reset/confirm", "/account/notifications"]` ; les chemins à paramètre sont testés en remplaçant `$xxx` par `x`.
  - `longest prefix wins` : `locate("/stock/movements")?.page.to === "/stock/movements"`, `locate("/stock")?.page.to === "/stock"`, `locate("/teams/schedules")?.page.to === "/teams/schedules"`, `locate("/assets/abc")?.module.id === "machines"`, `locate("/health")?.module.id === "machines"`, `locate("/sites-map")?.module.id === "sites"`, `locate("/")?.module.id === "home"`, `locate("/purchasing/scoring")?.page.to === "/purchasing/supplier-ranking"`.
  - `visible modules follow permissions` : avec `technicianFixture`, pas de module `administration` ni `purchasing` ; avec `meFixture`, les 12 modules.
  - `module labels exist in fr and en` : chaque `labelKey` de module et de page, et `nav.adminGroups.{access,reference,assets,work}`, existe dans les deux langues.
- [ ] **Step 2: Lancer** `docker compose run --rm frontend npx vitest run src/components/layout/modules.test.ts` → FAIL (module absent).
- [ ] **Step 3: Écrire `modules.ts`** : modules et pages dans l'ordre de la conception (choix 2), droits copiés de l'actuel `navItems` de `Sidebar.tsx` ; pages nouvelles avec le droit **de leur garde de route** (`beforeLoad` de `router.tsx`, pas des anciens sous-menus) : `/stock/movements` et `/stock/analyses` (`inventory.view_stockmovement`), `/stock/rotables` (`inventory.view_serialunit`, `also: ["/stock/serial-units"]`), `/administration/warehouses` dans Stock (`inventory.view_warehouse`), `/org-chart` (`anyPermission` des trois lectures du personnel), `/teams` (`people.view_team`), `/teams/schedules` (`people.view_workcalendar`), `/on-call` (`people.view_oncallshift`), `/skills` (`people.view_employeeskill`), `/certifications` (`people.view_certification`), `/trainings` (`people.view_training`) ; `also` : `/purchasing/scoring` sur le classement, `/stock/replenishment/settings` sur les propositions. Le type des adresses (`to`, union de chemins aujourd'hui dans `Sidebar.tsx`) passe dans `modules.ts`, complété des pages nouvelles. `allPages(modules): ModulePage[]` exporté ; la palette Ctrl+K (`features/search/CommandPalette.tsx`, qui importe `navItems`) passe sur `allPages(visibleModules(me))`. Libellés FR/EN.
- [ ] **Step 4: Relancer** → PASS.
- [ ] **Step 5: Registre** : ligne `Task 1: complete (…)`.

### Task 2: Barre latérale en modules repliables

**Files:**
- Modify: `frontend/src/components/layout/Sidebar.tsx` (réécrite sur `visibleModules`, `locate`), `frontend/src/features/employees/org-chart.test.tsx` (attentes du menu)
- Test: `frontend/src/components/layout/sidebar.test.tsx`

**Interfaces:**
- Consumes: `MODULES`, `visibleModules`, `locate` (Task 1).
- Produces: `Sidebar` (même export) ; clé du navigateur `gmao.nav.open` (identifiants des modules ouverts, JSON).

- [ ] **Step 1: Tests rouges** (`sidebar.test.tsx`, `renderWithRouter`) :
  - `opens the module of the current page` : sur `/health`, le bouton « Machines » a `aria-expanded="true"` ; les liens « Machines » (`/assets`) et « Santé des machines » sont visibles ; le lien « Plan d'usine » n'est pas dans le document (module « Sites et emplacements » fermé).
  - `toggles a module` : clic sur « Sites et emplacements » → liens « Emplacements », « Plan d'usine », « Carte des sites » visibles ; second clic → masqués.
  - `single-page module is a direct link` : « Accueil » et « Mon espace » sont des liens.
  - `triage badge on a closed module` : sur `/assets`, avec 5 DI à trier, l'en-tête « Interventions » contient « 5 ».
  - `admin groups are titled` : sur `/administration/units`, le module Administration ouvert montre les titres « Organisation et accès », « Référentiels », « Machines et pièces », « Travaux et personnel ».
  - `technician sees no administration` (`technicianFixture`) : pas de bouton « Administration ».
  - `beforeEach` vide `localStorage` (`gmao.nav.open`) pour que l'ouverture d'un test ne déborde pas sur le suivant.
- [ ] **Step 2: Lancer** → FAIL.
- [ ] **Step 3: Réécrire `Sidebar`** : en-tête de module = `<button aria-expanded aria-controls>` (icône, libellé, chevron, pastille de tri si fermé et page `badge: "triage"` visible) ; ouverts = module courant ∪ état retenu (`gmao.nav.open`, lecture et écriture protégées par try/catch) ; module à une seule page visible → lien direct ; lien actif : `aria-current="page"` sur la page rendue par `locate`. Retirer `navItems`. Mettre à jour `org-chart.test.tsx` : le menu montre maintenant « Organigramme » dans le module Personnel ouvert (décision consignée).
- [ ] **Step 4: Relancer** sidebar + `AppShell.test.tsx` + `org-chart.test.tsx`, puis **la suite Vitest complète** (le module ouvert ajoute des liens au menu : un test qui cherche un lien par son nom sans le circonscrire peut en trouver deux) → PASS, tests ajustés en circonscrivant leur recherche (décision consignée).
- [ ] **Step 5: Registre.**

### Task 3: Barre de module et retrait des sous-menus des pages

**Files:**
- Create: `frontend/src/components/layout/ModuleNav.tsx`, test `frontend/src/components/layout/module-nav.test.tsx`
- Modify: `frontend/src/components/layout/AppShell.tsx` (`<ModuleNav />` au-dessus de `<Outlet />`) ; retirer `<StockNav />`, `<PreventiveNav />`, `<PeopleTabs />` des ~20 écrans qui les posent (liste : `grep -rln "<StockNav\|<PreventiveNav\|<PeopleTabs" src/features`) puis supprimer ces trois fichiers ; adapter les tests qui les visaient (`page.test.tsx` garde le test de `SectionNav`, `org-chart.test.tsx`, tests du stock et du préventif qui cherchent la navigation par son nom).

**Interfaces:**
- Consumes: `visibleModules`, `locate` (Task 1) ; `SectionNav` (`components/page/SectionNav.tsx`, inchangé).
- Produces: `ModuleNav()` : `<nav aria-label={moduleLabel}>` contenant le fil d'Ariane (`<ol aria-label="Fil d'Ariane">` : module › page) et `SectionNav` des pages visibles (Administration : celles du groupe courant).

- [ ] **Step 1: Tests rouges** (`module-nav.test.tsx`) :
  - `machines and health are sister tabs` : sur `/health`, la navigation « Machines » contient les liens « Machines » (`/assets`), « Santé des machines » (`aria-current="page"`), « Surveillance », « Modèles de machine », « Paramètres à approuver » ; fil d'Ariane « Machines › Santé des machines ».
  - `locations, floor plans and sites map together` : sur `/sites-map`, la navigation « Sites et emplacements » a « Emplacements », « Plan d'usine », « Carte des sites » (actif).
  - `a record keeps its list tab` : sur `/assets/<MACHINE_ID>`, l'onglet « Machines » est actif.
  - `no module bar on home` : sur `/`, aucune navigation de module.
  - `stock pages share one bar` : sur `/stock/movements`, un seul ensemble d'onglets (« Mouvements » actif) — l'ancien `StockNav` n'est plus rendu (`queryAllByRole("navigation", { name: "Stock" })` a une longueur de 1).
  - `administration shows the current group` : sur `/administration/units`, onglets du groupe Référentiels (« Unités » actif, « Listes de valeurs » présent, « Utilisateurs » absent).
- [ ] **Step 2: Lancer** → FAIL.
- [ ] **Step 3: Écrire `ModuleNav`**, l'insérer dans `AppShell`, retirer les trois sous-menus et leurs fichiers.
- [ ] **Step 4: Relancer la suite Vitest complète** (doublons de noms de liens entre menu et barre de module) → PASS ; `tsc -b` propre. L'application terrain (`/terrain`, sous la racine, hors `AppShell`) n'a pas de barre de module.
- [ ] **Step 5: Registre.**

### Task 4: Liens entre modules

**Files:**
- Create: `frontend/src/features/assets/AssetGlance.tsx`, test `frontend/src/features/assets/asset-glance.test.tsx`
- Modify: `frontend/src/features/assets/AssetPage.tsx` (onglets contrôlés : `useState(initialTab ?? "general")` resynchronisé quand `initialTab` change ; `<AssetGlance asset onTab={setTab} />` sous l'en-tête), `frontend/src/features/work-orders/WorkOrderHeader.tsx` (pastille santé), `frontend/src/features/locations/LocationPanel.tsx` (lien vers le plan), tests `work-order-sheet.test.tsx`, `locations.test.tsx`, locales.

**Interfaces:**
- Consumes: `useAssetHealth` (`features/health/api.ts`), `HealthBadge` ; `usePlanSummary` (`features/floor-plans/api.ts`) ; alertes ouvertes : `GET /api/v1/measurement-alerts/?asset=&open=true&page_size=1` (nouveau hook `useOpenAlertCount(assetId, enabled)` dans `features/monitoring/api.ts`, renvoie `count`) ; `useFloorPlans(site)` pour l'emplacement.
- Produces: `AssetGlance({ asset, onTab }: { asset: Asset; onTab: (tab: string) => void })` — région « En un coup d'œil ».

- [ ] **Step 1: Tests rouges** :
  - `asset-glance.test.tsx` › `tiles lead to the right tab or module` : machine avec santé 39 « À traiter », 2 OT ouverts, 1 alerte, prochaine PM le 02/12, placée sur un plan : la région « En un coup d'œil » montre les boutons « Santé 39 », « OT ouverts 2 », « Alertes de mesure 1 », « Prochain préventif 02/12 » ; clic sur « Santé » → l'onglet « Santé » est sélectionné ; le lien « Sur le plan » mène à `/floor-plans?plan=<PLAN>&asset=<ID>`.
  - `› tiles follow rights` : avec `technicianFixture` sans droit de surveillance sur le site, ni tuile Santé ni tuile Alertes, et aucune requête vers `/health/` ni `/measurement-alerts/` (compteur MSW à 0).
  - `work-order-sheet.test.tsx` › `shows the machine health next to the machine` : pastille « 39 » (`data-band="CRITICAL"`) menant à `/assets/<MACHINE>?tab=health`.
  - `locations.test.tsx` › `a building with a plan links to it` : « Voir sur le plan d'usine » mène à `/floor-plans?site=<SITE>&plan=<PLAN>`.
- [ ] **Step 2: Lancer** → FAIL.
- [ ] **Step 3: Implémenter** les trois liens et le hook ; tuiles en cartes cliquables (`StatTiles` si son rendu convient, sinon boutons dans une grille de cartes) ; bandeau seulement sur une **machine** (`plan-summary` répond 404 pour un composant).
- [ ] **Step 4: Relancer** health, assets, work-orders, locations, floor-plans → PASS.
- [ ] **Step 5: Registre.**

### Task 5: Thème et coquille

**Files:**
- Modify: `frontend/src/index.css` (jetons `:root` : `--primary`, `--ring`, `--background`, `--sidebar*`, `--chart-1..5` ; style de base des tableaux limité à `thead th` et `tbody tr` des tableaux du contenu **hors FullCalendar** — `:where(main table:not(.fc table)) thead th` — et sans toucher aux `th scope="row"`), `frontend/src/components/layout/Topbar.tsx` (marque : carré bleu + icône `Wrench` + « GMAO Project », lien vers l'accueil), `Sidebar.tsx` (classes `bg-sidebar text-sidebar-foreground`, actif `bg-sidebar-primary`), `AppShell.tsx` (fond `bg-background`, contenu sur `bg-muted/30`… selon les jetons), `components/ui/table.tsx`.
- Test: `frontend/src/components/layout/AppShell.test.tsx`

- [ ] **Step 1: Test rouge** : `the brand links home` : le lien de nom « GMAO Project » a `href="/"`.
- [ ] **Step 2: Lancer** → FAIL.
- [ ] **Step 3: Appliquer** les jetons (valeurs de la conception, choix 6 et 7), la marque, les classes de la barre latérale sombre, le style des tableaux.
- [ ] **Step 4: Relancer** la suite Vitest complète, `tsc -b`, `eslint`, `prettier --check` → verts (hors échecs connus Node 24) ; **captures** de l'application lancée (accueil, liste des OT, fiche machine, stock, administration, `/planning` en Gantt semaine et en mois, `/health`) relues : contraste du texte de la barre latérale, onglets lisibles, pas de texte blanc sur blanc.
- [ ] **Step 5: Registre** (+ captures citées).
