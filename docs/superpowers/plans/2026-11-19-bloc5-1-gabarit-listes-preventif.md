# Bloc 5.1 « Gabarit commun, listes et préventif » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Alléger les listes des OT, des articles, du stock et des plans préventifs avec un gabarit commun (en-tête, sous-navigation, tuiles, une seule barre de filtres, actions « ⋯ »).

**Architecture:** quatre composants partagés dans `frontend/src/components/page/` ; deux nouveaux schémas du moteur de filtres (`stock`, `pm_plans`) branchés sur les vues DRF existantes par `condition_schema` ; deux ressources de vues enregistrées ; la `FilterBar` (bloc 6.3) gagne une conversion des anciennes vues et un emplacement pour des bascules.

**Tech Stack:** Django 5 + DRF, React + TypeScript, shadcn (Radix), TanStack Query/Table, Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-11-19-bloc5-ecrans-encombres-design.md` (choix 1, 2, 3, 5).

## Global Constraints

- Interface en français avec i18n FR/EN (`frontend/src/locales/{fr,en}/common.json`).
- Aucun commit Git.
- Commandes backend : `docker compose run --rm -e RUN_MIGRATIONS=0 backend <commande>`.
- Seuils et couleurs d'état existants : rouge = en retard / sous sécurité, orange = bientôt / sous point de commande.

## Review Focus

1. Une vue enregistrée avant le bloc (critères `category`, `status`…, sans `where`) doit encore filtrer après le bloc.
2. Les liens « Voir tout » de l'accueil (`/work-orders?open=1&overdue=1`, `/stock?alert=…`) doivent toujours arriver filtrés.
3. Un utilisateur sans droit de mouvement ne voit ni « Sortie » ni « Autre mouvement ».
4. Un plan préventif sans échéance (pas de déclencheur temps, compteur jamais relevé) ne casse ni le tri ni les tuiles.
5. Un OT sans machine (sur emplacement) garde une cellule lisible dans la colonne « Machine ».

---

### Task 1: Composants de page partagés

**Files:**
- Create: `frontend/src/components/page/PageHeader.tsx`, `SectionNav.tsx`, `StatTiles.tsx`, `RowActions.tsx`
- Test: `frontend/src/components/page/page.test.tsx`

**Interfaces:**
- Produces:
  - `PageHeader({ title, description?, actions?: ReactNode, children? })`
  - `SectionNav({ label, items: { to: string; label: string; show?: boolean }[] })` — onglets-liens (`Link` TanStack), l'actif marqué `aria-current="page"`.
  - `StatTiles({ tiles: { id; label; value: ReactNode; hint?; tone?: "default"|"red"|"orange"|"green"; active?: boolean; onClick?: () => void }[] })` — boutons `aria-pressed` quand `onClick`.
  - `RowActions({ label, items: { label; onSelect; disabled?; destructive? }[] })` — menu « ⋯ » (DropdownMenu), bouton `aria-label={label}`.

- [ ] Test : SectionNav marque l'onglet courant ; StatTiles appelle `onClick` et expose `aria-pressed` ; RowActions ouvre le menu et appelle `onSelect`. Lancer, voir échouer, implémenter, voir passer.

### Task 2: Schémas `stock` et `pm_plans`, ressources de vues

**Files:**
- Create: `backend/apps/inventory/conditions_stock.py` (inscrit depuis `apps/inventory/conditions.py`), `backend/apps/preventive/conditions.py`
- Modify: `backend/apps/common/api/condition_filter.py` (inscription), `backend/apps/common/api/conditions.py` (`READ_PERMS`), `backend/apps/inventory/api/stock.py` (`condition_schema = "stock"`), `backend/apps/preventive/api.py` (`condition_schema = "pm_plans"`, tri `next_due_date`), `backend/apps/core/models/saved_views.py` (+ `stock`, `pm_plans`), migration `core/0027_bloc5_saved_view_resources.py`
- Test: `backend/apps/inventory/tests/test_stock_conditions.py`, `backend/apps/preventive/tests/test_pm_conditions.py`

Champs `stock` : `warehouse` (ref), `category` (ref, famille ou sous-famille), `criticality` (choice), `supply_policy` (choice, politique effective `EFFECTIVE_POLICY`), `alert` (choice : `safety`, `reorder` — q sur mesure avec `BELOW_SAFETY_STOCK` / `BELOW_REORDER_POINT`), `in_stock` (bool), `expiring` (bool : un lot qui périme sous 30 jours), `qty_available` (number).
Champs `pm_plans` : `asset` (tree, machine et composants, comme les OT), `job_plan` (ref), `status` (choice), `trigger_type` (choice TIME / METER, `triggers__trigger_type`, many), `next_due_date` (date), `due` (choice : `overdue`, `week`, `month` — q sur mesure relatif à `ctx.today`), `wo_type` (ref), `team` (ref).

- [ ] Tests : `where` `alert=safety` ne garde que les lignes sous sécurité ; `due=overdue` ne garde que les plans actifs échus ; schéma lisible avec `view_itemstock` / `view_pmplan` ; tri `ordering=next_due_date` met les plans sans échéance à la fin. Échec, implémentation, succès ; `makemigrations --check`, `spectacular --validate`, `npm run api:types`.

### Task 3: `FilterBar` : anciennes vues et bascules

**Files:**
- Modify: `frontend/src/features/filters/FilterBar.tsx`, `frontend/src/features/saved-views/api.ts` (ressources `stock`, `pm_plans`), `frontend/src/features/filters/server-source.ts` (ressources)
- Test: `frontend/src/features/filters/filters.test.tsx`

**Interfaces:**
- Produces: props `legacy?: (filters: Record<string, unknown>) => ConditionTree | null` (vue sans `where` → arbre) et `toggles?: ReactNode` (affiché dans la ligne de recherche, après les pastilles).

- [ ] Test : une vue `{ status: "s1" }` sans `where` appliquée via « Vues » appelle `onChange` avec la règle `status in [s1]` ; `toggles` rendu dans la barre. Échec, implémentation, succès.

### Task 4: Liste des OT

**Files:**
- Modify: `frontend/src/features/work-orders/WorkOrdersPage.tsx`
- Test: `frontend/src/features/work-orders/work-orders-list.test.tsx` (ou le fichier de liste existant)

Retirer la recherche, les 4 listes déroulantes et `SavedViewMenu` ; pastilles `status`, `team`, `wo_type`, `priority`, `asset` ; bascules « Ouverts », « Mes OT », « En retard » (`toggles`, état gardé, toujours lu depuis l'adresse) ; `applyDefault` vrai ; `legacy` convertit `status`, `woType`, `priority`, `team`. Colonne « Machine » : `machine.code` en gras, `machine.name` dessous ; si `asset_code` diffère de `machine.code`, « › composant » ; sinon emplacement en italique.

- [ ] Tests : la cellule montre code et nom de la machine racine et le composant ; un OT sur emplacement montre l'emplacement ; plus de liste déroulante « Statut » ; la bascule « En retard » envoie `overdue=true`. Échec, implémentation, succès.

### Task 5: Articles et stock

**Files:**
- Modify: `frontend/src/features/items/ItemsPage.tsx`, `frontend/src/features/stock/StockPage.tsx`, `frontend/src/features/stock/api.ts` (`where`), création `frontend/src/features/stock/StockNav.tsx`
- Test: `frontend/src/features/items/items-list.test.tsx`, `frontend/src/features/stock/stock.test.tsx`

Articles : retirer les 5 critères et `SavedViewMenu` ; pastilles `category`, `criticality`, `stock_policy`, `supply_policy` ; filtres rapides « À revoir » (`review_status in [TO_REVIEW]`), « Stratégiques », « Consommables » ; recherche par référence fabricant réduite à un lien « Recherche par référence » dans l'en-tête ; `legacy`.
Stock : `PageHeader` + `StockNav` (Stock · Mouvements · Propositions · Inventaires · Réceptions · Magasins, selon les droits) ; tuiles (valeur totale, sous sécurité, sous point de commande, lots qui périment) calculées par un nouvel endpoint `GET /stock/summary/?site=` (backend, même fichier `stock.py`, test dans `test_stock_conditions.py`) ; un clic applique la règle `alert` / `expiring` ; barre unique (`stock`) avec pastilles `warehouse`, `category`, `supply_policy` ; bascule « En stock seulement » ; `?alert=` de l'adresse devient la règle initiale ; boutons : « Sortie » + « Autre mouvement ▾ ».

- [ ] Tests : articles — « À revoir » envoie `where` avec `review_status` ; stock — tuile « Sous le stock de sécurité » envoie `where` `alert` ; « Autre mouvement » liste réception / transfert / ajustement / rebut ; sans droit, aucun bouton ; backend — `summary` renvoie `{ value, below_safety, below_reorder, expiring }`. Échec, implémentation, succès.

### Task 6: Plans préventifs

**Files:**
- Modify: `frontend/src/features/preventive/PmPlansPage.tsx`, `frontend/src/features/preventive/api.ts` (`where`, `ordering`, résumé), création `frontend/src/features/preventive/PreventiveNav.tsx` (Plans · Prévisionnel · Routes · Gammes) ajoutée aux 4 pages
- Backend : action `GET /pm-plans/summary/?site=` → `{ overdue, week, month, suspended }`
- Test: `frontend/src/features/preventive/preventive.test.tsx`, `backend/apps/preventive/tests/test_pm_conditions.py`

Tuiles cliquables (règles `due` / `status`) ; barre `pm_plans` (pastilles `asset`, `job_plan`, `trigger_type`, `status`) ; tableau : Plan (code + nom), Machine, Gamme, Déclencheur, Prochaine échéance (pastille « En retard de N j » rouge, « Dans N j » orange ≤ 7, date sinon ; « — » sans échéance), Dernière réalisation, puis « Générer » + « ⋯ » (Échéancier, Suspendre / Reprendre).

- [ ] Tests : pastille rouge pour un plan échu ; « ⋯ » › « Suspendre » appelle l'action ; tuile « En retard » envoie `where` `due` ; backend `summary` compte juste. Échec, implémentation, succès.

### Task 7: Vérification et écart

- [ ] `pytest apps/inventory apps/preventive apps/core apps/common apps/work -q` ; `npx vitest run` (complet) ; eslint, prettier, tsc ; écart **E64** dans `docs/conception/00-synthese.md`.
