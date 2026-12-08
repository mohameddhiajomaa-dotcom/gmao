# Phase 2A — Lot 11.2 : Inventaires — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. S'exécute après le lot 11.1 (classification et fréquence de comptage par article). Choix du 2026-11-10 : **fréquence de comptage paramétrable par article** (sinon celle proposée par sa classe) ; possibilité de **lancer un inventaire à la demande** (articles choisis, famille, emplacements, classe ou segment) ; comptage **à l'aveugle** ; inventaire annuel **à chaud** (aucun blocage des mouvements : l'écart se calcule sur le stock au moment où la ligne est comptée).

**Goal:** Planifier les inventaires tournants d'après la fréquence de chaque article, lancer un inventaire annuel ou un inventaire à la demande sur la sélection de son choix, saisir les comptages à l'aveugle (aussi par scan, sur téléphone), et faire valider les écarts par le responsable, qui déclenche les ajustements au CUMP.

**Architecture:** Dans `inventory` : `StockCount` et `StockCountLine`, `services/counts.py` (création selon le mode, comptage, validation) ; la validation passe par `services/stock.py`, seul écrivain du stock. Les lignes dues se calculent avec `classification.effective_count_days(item)` (lot 11.1) et `ItemStock.last_counted_on`.

**Tech Stack:** existant.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 10.6 (inventaire tournant à une fréquence qui dépend de la classe, annuel, validation des écarts par le responsable, CUMP), § 10.3 (inventaires par scan) ; conception : [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 13 (`StockCount`, `StockCountLine`, `last_counted_on`) ; [04-ecrans](../../conception/04-ecrans.md) § 3.9 (« Inventaires ») ; [01-architecture](../../conception/01-architecture.md) § 3 (matrice : « Stock, mouvements, inventaires »).

## Global Constraints

- SPEC 10.6 : « Inventaire tournant, à une fréquence qui dépend de la classe ABC, et inventaire annuel. Validation des écarts par le responsable. Valorisation au CUMP. »
- Matrice : Stock, mouvements, inventaires — Administrateur Tout ; Resp. maint. « L + valider les écarts » ; Magasinier Tout sauf valider ; autres rôles L.
- Montants en TND à 3 décimales ; quantités à 3 décimales ; dates à l'heure du site.
- Conventions des lots précédents (services seuls à écrire, droits par site, ruff + format, `makemigrations --check`, spectacular sans avertissement, types, i18n FR/EN, jeu idempotent, `docker compose restart backend worker beat`, essai par une vraie page servie par Vite ; ne jamais modifier le code ni ajouter de fichier de test pendant qu'une suite tourne).

## Review Focus

- **Comptage aveugle trahi** : ni la liste, ni le détail, ni la réponse à une saisie ne donnent la quantité attendue, l'écart ou sa valeur à qui ne peut pas valider → tests tâche 2.
- **Écart faussé par un mouvement pendant le comptage** : une sortie d'OT entre la saisie et la validation ne change pas l'écart ; l'ajustement porte sur l'écart → tests tâche 2.
- **Écart négatif sur un stock réservé** : le physique peut descendre sous le réservé, jamais sous zéro → tests tâches 1 et 2.
- **Sélection à la demande vide ou trop large** : une sélection sans ligne est refusée ; une ligne déjà dans un inventaire ouvert n'est pas reprise → tests tâche 1.
- **Validation par la mauvaise personne ou deux fois** : le magasinier ne valide pas ; un inventaire validé ne change plus ; un inventaire incomplet ne se termine pas → tests tâche 2.

## Hors périmètre de ce lot

- **11.3** : politiques d'approvisionnement, seuils, DA automatiques, risques.
- **Lot 12** : widget « inventaires à faire ».
- **Phase 3** : comptage hors-ligne, emplacement par lot, ajout en cours d'inventaire d'un article absent de la liste.

## Écarts à la conception (consignés à la tâche 4, écart E41)

1. `StockCount` : modes `CYCLE` (tournant : lignes dues selon la fréquence de chaque article), `ANNUAL` (tout le magasin), `ON_DEMAND` (sélection) ; statuts `DRAFT` → `IN_PROGRESS` → `COUNTED` → `VALIDATED`, et `CANCELLED` ; code `INV-AAAA-NNNNN`.
2. Comptage à l'aveugle et à chaud : la quantité attendue est figée à la saisie de la ligne et visible seulement avec le droit de valider.
3. Validation : droit `inventory.validate_stockcount` (responsable maintenance, administrateur) ; « Recompter » remet une ligne à compter ; un manque peut faire descendre le physique sous le réservé.
4. Une ligne de stock n'est jamais dans deux inventaires ouverts à la fois ; un inventaire tournant prend au plus 50 lignes, les plus en retard d'abord.

## Structure des fichiers

```text
backend/apps/inventory/
├── models/counts.py                          # StockCount, StockCountLine
├── services/counts.py · services/stock.py (ajustement d'inventaire)
├── api/counts.py
├── seed_counts.py
└── tests/{test_counts,test_counts_api,test_seed_counts}.py
frontend/src/features/stock/
├── CountsPage.tsx · CountLaunchDialog.tsx · CountSheetPage.tsx
└── counts.test.tsx
```

---

### Task 1: Modèle, création des inventaires (tournant, annuel, à la demande)

**Files:**
- Create: `backend/apps/inventory/models/counts.py`, `services/counts.py`, `tests/test_counts.py`, migration
- Modify: `models/stock.py` (`ItemStock.last_counted_on`), `models/__init__.py`, `services/stock.py` (`adjust(..., allow_reserved=False)`), `backend/apps/core/models/numbering.py` (`ObjectType.COUNT` « Inventaire »), `backend/apps/core/services/reference_data.py` (`INV-{YYYY}-{SEQ:5}`, annuel ; migration `core`), `backend/apps/core/system_roles.py`, `apps.py` (audit)

**Interfaces:**
- Consumes: `classification.effective_count_days(item)`, `ItemClassification` (`importance`, `segment`) — lot 11.1.
- Produces:
  - `StockCount(BaseModel)` : `warehouse`, `code`, `mode` (`CYCLE`, `ANNUAL`, `ON_DEMAND`), `status`, `planned_on`, `selection` (JSON des critères d'un inventaire à la demande), `counted_at`, `validated_by`, `validated_at`, `comment` ; permission `validate_stockcount`.
  - `StockCountLine(BaseModel)` : `stock_count`, `item_stock`, `lot` (null), `expected_qty`, `counted_qty`, `variance`, `variance_value`, `counted_by`, `counted_at`, `adjustment` (FK mouvement, null) ; unique (inventaire, ligne de stock, lot).
  - `counts.due_lines(warehouse, *, today=None) -> list[ItemStock]` : articles stockés dont `last_counted_on` est vide ou plus vieux que `effective_count_days(item)`, les plus en retard d'abord ; hors lignes déjà dans un inventaire ouvert.
  - `counts.select_lines(warehouse, *, items=None, categories=None, bins=None, importance=None, segments=None, fsn=None) -> list[ItemStock]` (critères combinés en « et » ; une famille inclut ses sous-familles ; hors lignes déjà dans un inventaire ouvert).
  - `counts.create_count(warehouse, *, user, mode, planned_on=None, selection=None, limit=50) -> StockCount` : `CYCLE` = lignes dues (au plus `limit`) ; `ANNUAL` = toutes les lignes du magasin (refus `already_open` si un annuel est ouvert) ; `ON_DEMAND` = `select_lines(**selection)` ; article suivi par lot : une ligne par lot en stock ; refus `nothing_to_count` si aucune ligne.
  - `stock.adjust(..., allow_reserved=True)` contrôle une baisse sur le physique, pas sur le disponible.
  - Droits : `view_stockcount` avec la lecture du stock ; `add_stockcount`, `change_stockcount` au magasinier et à l'administrateur ; `validate_stockcount` au responsable maintenance et à l'administrateur.

- [ ] **Step 1: Écrire les tests** — `test_counts.py` : `test_cycle_count_uses_each_item_frequency` (article à 30 j compté il y a 40 j : dû ; article forcé à 90 j compté il y a 40 j : pas dû ; jamais compté : dû) ; `test_cycle_count_is_limited_and_most_overdue_first` ; `test_annual_count_takes_every_line` ; `test_on_demand_by_items` ; `test_on_demand_by_category_includes_subcategories` ; `test_on_demand_by_bins` ; `test_on_demand_by_class_and_segment` ; `test_a_line_already_in_an_open_count_is_skipped` ; `test_lot_tracked_item_gets_one_line_per_lot` ; `test_nothing_to_count_is_refused` ; `test_one_open_annual_count_per_warehouse` ; `test_code_is_numbered` ; `test_inventory_adjustment_may_go_below_reserved` ; `test_inventory_adjustment_never_below_zero`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire modèles, migrations, services, droits.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `makemigrations --check`.**

---

### Task 2: Comptage à l'aveugle, validation des écarts, API

**Files:**
- Create: `backend/apps/inventory/api/counts.py`, `tests/test_counts_api.py`
- Modify: `services/counts.py`, `tests/test_counts.py`, `backend/config/api_v1.py`, `backend/config/settings/base.py` (énumérations), `backend/schema.yml`

**Interfaces:**
- Produces:
  - `counts.record(line, *, counted_qty, user)` (premier comptage → `IN_PROGRESS` ; quantité ≥ 0 ; `expected_qty` figée **à cet instant** ; écart et valeur au CUMP ; une nouvelle saisie remplace la précédente) ; `counts.finish(count, *, user)` (toutes les lignes comptées, sinon refus `incomplete`) ; `counts.recount(line, *, user)` (droit de valider ; l'inventaire repasse `IN_PROGRESS`) ; `counts.validate(count, *, user, comment="")` (inventaire `COUNTED` ; ajustement de chaque écart non nul par `stock.adjust(..., lot=…, allow_reserved=True, comment="Inventaire INV-…")`, mouvement lié ; `last_counted_on` = date du comptage pour toutes les lignes comptées ; tout ou rien) ; `counts.cancel(count, *, user)`.
  - API `/stock-counts/` : liste (filtres `warehouse`, `status`, `mode` ; `lines_count`, `counted_lines` ; pour qui peut valider `variance_lines`, `variance_value`), détail avec `lines` (sans `expected_qty`, `variance`, `variance_value` pour qui ne peut pas valider), `POST` `{warehouse, mode, planned_on?, selection?}`, `POST /stock-counts/preview/` (même corps → nombre de lignes et 20 premières, sans créer), actions `lines/{line_id}/count/` `{counted_qty}`, `finish/`, `validate/` `{comment?}`, `cancel/`, `lines/{line_id}/recount/`, `history/` ; `GET /stock/count-due/?warehouse` (lignes dues par classe d'importance).

- [ ] **Step 1: Écrire les tests** — `test_counts.py` (suite) : `test_counting_freezes_the_expected_quantity` ; `test_a_movement_after_counting_does_not_change_the_variance` (8 comptés pour 10 attendus, sortie de 2, validation → physique 6) ; `test_validation_adjusts_variances_at_cump_and_dates_the_lines` ; `test_lot_variance_adjusts_the_right_lot` ; `test_finish_needs_every_line_counted` ; `test_a_validated_count_cannot_change` ; `test_validation_is_all_or_nothing`. `test_counts_api.py` : `test_storekeeper_counts_blind` ; `test_manager_sees_variances_and_validates` ; `test_storekeeper_cannot_validate` (403) ; `test_recount_resets_the_line` ; `test_preview_counts_lines_without_creating` ; `test_on_demand_count_through_the_api` ; `test_count_due_summary`.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire services et vues ; schéma.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; spectacular.**

---

### Task 3: Écrans des inventaires

**Files:**
- Create: `frontend/src/features/stock/CountsPage.tsx`, `CountLaunchDialog.tsx`, `CountSheetPage.tsx`, `counts.test.tsx`
- Modify: `frontend/src/features/stock/{api.ts,StockPage.tsx}`, `frontend/src/features/items/StockTab.tsx` (dernier comptage, prochain comptage), `frontend/src/router.tsx` (`/stock/counts`, `/stock/counts/$countId`), `frontend/src/components/layout/Sidebar.tsx` (« Inventaires »), `fixtures.ts`, locales FR/EN, `schema.ts`

**Interfaces:**
- Consumes: API des tâches 1 et 2 ; `ScanField` (lot 8).
- Produces:
  - Page `/stock/counts` « Inventaires » : à compter par classe et par magasin ; liste (code, magasin, mode, statut, prévu le, lignes comptées / total, écart en valeur pour qui peut valider) ; « Lancer un inventaire ».
  - Dialogue **« Lancer un inventaire »** : magasin, date prévue, mode — **tournant** (articles dus d'après leur fréquence), **annuel** (tout le magasin), **à la demande** : articles (recherche multiple), famille, emplacements, classe d'importance, segment, FSN ; aperçu du nombre de lignes avant de créer.
  - Page `/stock/counts/$countId` **« Feuille de comptage »**, utilisable sur téléphone : champ de scan (article ou emplacement → la ligne passe en tête et reçoit le focus), lignes (et lots) avec emplacement et champ « Compté » enregistré à la sortie du champ, « N / M comptées », « Terminer le comptage » ; pour qui peut valider : attendu, écart, valeur (TND), total, « Recompter », « Valider les écarts » (confirmation avec le total), « Annuler ».
  - Onglet Stock de l'article : dernier et prochain comptage (fréquence choisie ou proposée).
- [ ] **Step 1: Écrire les tests** — `counts.test.tsx` (MSW) : la page montre les lignes à compter par classe ; « Lancer un inventaire » à la demande sur une famille affiche l'aperçu (« 14 lignes ») puis envoie `{mode: "ON_DEMAND", selection: {categories: [...]}}` ; le magasinier ne voit ni « Attendu » ni « Écart » ; scanner un code met sa ligne en tête ; « 8 » à la sortie du champ envoie `{counted_qty: "8"}` ; le responsable voit l'écart en TND et « Valider les écarts » demande confirmation.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire écrans, routes, menu, traductions ; `npm run api:types`.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `format:check`, `build`.**

---

### Task 4: Jeu de démonstration, documentation et vérifications finales

**Files:**
- Create: `backend/apps/inventory/seed_counts.py`, `tests/test_seed_counts.py`
- Modify: `apps.py` (seeder après la classification), `docs/conception/00-synthese.md` (E41), `02-modele-de-donnees.md` § 13, `03-api.md`, `04-ecrans.md`, `README.md`, `CLAUDE.md`

**Interfaces:**
- Produces: `seed_counts(org) -> str`, idempotent (rien si un inventaire existe) : dates de dernier comptage réparties selon les fréquences (certaines lignes dues) ; un inventaire tournant validé il y a un mois sur Sfax (2 écarts ajustés, dont un manque) ; un inventaire tournant en cours sur Sfax (moitié des lignes comptées) ; un inventaire à la demande en brouillon sur une famille ; un annuel prévu sur Sousse. Documentation : E41 ; README : parcours magasinier (lancer, compter à l'aveugle, terminer) et responsable (valider) ; `CLAUDE.md` : lot 11.2 exécuté.
- [ ] **Step 1: Écrire `test_seed_counts.py`** : deux passages identiques ; au moins une ligne due ; un inventaire `VALIDATED` avec mouvements liés, un `IN_PROGRESS`, un `ON_DEMAND` et un `ANNUAL` en brouillon.
- [ ] **Step 2: Le voir échouer.**
- [ ] **Step 3: Écrire le jeu et la documentation.**
- [ ] **Step 4: Vérifications finales** : `pytest` complet ; ruff check et format ; `makemigrations --check` ; spectacular ; frontend `test`, `lint`, `typecheck`, `format:check`, `build` ; `migrate`, `seed_demo` deux fois ; `docker compose restart backend worker beat` ; essai de bout en bout par Vite (lancer un inventaire à la demande, compter à l'aveugle avec un scan, terminer ; le responsable voit les écarts, fait recompter, valide ; mouvements d'ajustement visibles).
