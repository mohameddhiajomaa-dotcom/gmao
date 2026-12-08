# Phase 2A — Lot 12.1 : Remplacement de composant (règle 5) — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit** (le dossier n'est pas un dépôt Git ; les étapes « Commit » des plans ne s'appliquent pas). Lot 12 en deux plans (choix du 2026-11-16) : 12.1 « Remplacement de composant », puis 12.2 « Widgets stock et achats, livraison 2A ». Composants **non sérialisés** seulement : numéros de série, unités montées et rotables en phase 3.

**Goal:** Depuis un OT en cours, remplacer un composant de la machine en une seule transaction (règle 5) : dépose de l'ancien avec son motif, pose du nouveau sorti du stock (imputé à l'OT et à la machine, règle 8), date de montage du composant mise à jour, historique des poses et déposes consultable sur l'OT et sur la fiche de la machine ou du composant.

**Architecture:** `MountingHistory` (app `assets`) : une ligne par période de montage d'un nœud composant, avec des clés « vers le haut » déclarées par chaîne vers `work` (exception assumée, conception 01 § 2.3). L'orchestration vit dans `work/services/components.py` (`replace_component`), qui appelle `work.services.resources.save_part` et `parts_stock.issue_part` (stock et coûts existants) puis écrit l'historique et le nœud. Tout est dans `transaction.atomic` : si la pièce n'est pas entièrement servie, rien n'est écrit.

**Tech Stack:** existant ; aucune dépendance nouvelle.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 3.2 (lien vers l'article qui remplace le composant), § 3.4 (remplacement via un OT : dépose avec motif, pose du nouveau sorti du stock, arborescence et stock dans une même transaction), règles 5, 7 et 8 ; conception : [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 3 (`MountingHistory`, notes « Composant suivi »), tableau des règles (règle 5 : `work.services.components.replace_component`) ; [03-api](../../conception/03-api.md) (`POST /work-orders/{id}/replace-component/`, `GET /assets/{id}/mounting-history/`) ; [00-synthese](../../conception/00-synthese.md) D16, phase 2A (« Remplacement de composant via OT (règle 5, composants non sérialisés) »).

## Global Constraints

- Règle 5 (SPEC) : « La pose ou la dépose d'un composant sérialisé met à jour l'arborescence, l'historique de montage et le stock dans une seule transaction. » Appliquée en 2A aux composants **non sérialisés** (00-synthese, phase 2A).
- SPEC 3.4 : « Remplacer un composant via un OT met à jour, dans une même transaction : la dépose de l'ancien composant (avec motif) ; la pose du nouveau, sorti du stock ; l'arborescence de la machine et le stock. »
- Règle 8 : « Toute pièce consommée sur un OT crée un mouvement de stock et décrémente le stock ; impute son coût au CUMP à l'OT et à la machine. » Règle 7 : aucune sortie sans OT ou centre de coût.
- Conception 02 : « Pour un composant non sérialisé, la pose remet à zéro `installed_on` […] et écrit une ligne de `MountingHistory` sans `serial_unit_id`. » Unicité partielle `(asset_id) WHERE removed_at IS NULL`.
- Motifs de dépose : liste paramétrable existante `removal_reason` (Usure, Casse, Remplacement préventif, Amélioration).
- Conventions des lots précédents : services seuls à écrire ; droits par site ; tests de règle nommés `test_rule_05_…` ; ruff + format ; `makemigrations --check` ; spectacular sans avertissement ; `npm run api:types` ; i18n FR/EN ; jeu idempotent sans e-mail ; `docker compose restart backend worker beat` ; ne jamais modifier le code ni ajouter de fichier de test pendant qu'une suite tourne.

## Décisions du plan (à valider)

1. **États de l'OT** : remplacement possible seulement sur un OT **En cours** (`IN_PROGRESS`), c'est-à-dire pendant l'intervention. Message sinon : « Démarrez l'OT pour remplacer un composant. »
2. **Composant remplaçable** : nœud `COMPONENT` non réformé, dans l'arbre de la machine (ou du composant) de l'OT. Un OT sans machine n'offre pas l'action.
3. **Nouvelle pièce** : par défaut la pièce de remplacement du composant (`spare_item`). Un autre article peut être choisi, par exemple un équivalent ; l'historique garde l'article réellement posé, et `spare_item` ne change pas. Quantité 1 par défaut.
4. **Article stocké** : la sortie passe par la pièce d'OT. On reprend la ligne de pièce existante du même article sur l'OT, sinon on en crée une. La sortie consomme la réservation et impute le coût au CUMP. **Si le stock ne sert pas toute la quantité, le remplacement est refusé et rien n'est écrit.** **Article non stocké** : la ligne de pièce d'OT est déclarée au coût de référence (comportement existant des pièces non stockées), sans mouvement.
5. **Ancienne pièce** : seulement déposée (motif et remarque). Composant non sérialisé : elle n'est suivie ni en stock ni en réparation (phase 3). Le statut du nœud ne change pas.
6. **Premier remplacement** d'un composant sans historique : la ligne de dépose est créée à ce moment-là. Pose = `installed_on` du nœud (inconnue s'il est vide), article = `spare_item`.
7. **Droits** : ceux de la sortie d'une pièce d'OT, c'est-à-dire `inventory.issue_stock` sur le site ou le droit d'exécuter l'OT. La lecture de l'historique suit la lecture de la machine.
8. **Pas d'en-tête `Idempotency-Key`** (prévu par 03-api, jamais livré) : le bouton se désactive pendant l'envoi, et le verrou sur le nœud empêche deux poses ouvertes.

## Review Focus

- **Stock insuffisant ou nul** : refus `400` avec la quantité disponible ; aucune ligne d'historique, aucune pièce d'OT créée, aucun mouvement, `installed_on` inchangé → test tâche 1 `test_rule_05_shortage_writes_nothing`.
- **Composant hors de l'OT** (autre machine, autre site, nœud réformé, sous-ensemble ou machine) → refus → tests tâche 1.
- **Deux remplacements simultanés du même composant** : le verrou sur le nœud et l'unicité partielle laissent une seule pose ouverte ; deux remplacements successifs donnent trois lignes chaînées → test tâche 1 `test_two_replacements_chain_the_history`.
- **OT pas en cours, clôturé ou annulé** → refus, rien d'écrit → test tâche 1.
- **Motif d'une autre liste ou d'une autre organisation, motif désactivé** → refus → test tâche 2 `test_reason_must_be_a_removal_reason_of_the_organisation`.

## Hors périmètre de ce lot

- **Phase 2B** : usage depuis les compteurs (`meter_at_mount`, `meter_at_removal`, `usage`), alerte de fin de vie à 90 % (règle 19).
- **Phase 3** : composants sérialisés et rotables (`SerialUnit`, état de l'unité déposée, réparations), MTBF par type de composant.

## Écarts à la conception (consignés à la tâche 4, écart E44)

1. `MountingHistory` sans `serial_unit`, compteurs ni usage (2B, 3) ; ajout de `quantity`, `removal_comment`, `work_order_part` et `replaces` (pose qui en remplace une autre). Le motif est porté par la ligne déposée, comme prévu.
2. La charge utile n'a pas `source: serial_unit` ni `removed_unit_destination` (phase 3) : `{component, removal_reason, removal_comment, item, warehouse, quantity}`.
3. Remplacement limité aux OT en cours ; pas d'`Idempotency-Key`.
4. Ajout de `GET /work-orders/{id}/replaceable-components/` (composants de l'arbre de l'OT avec leur pièce et son disponible) et de `GET /work-orders/{id}/replacements/`.

## Structure des fichiers

```text
backend/apps/assets/
├── models/mounting.py                       # MountingHistory
├── api/mounting.py                          # GET /assets/{id}/mounting-history/
└── tests/test_mounting_history_api.py
backend/apps/work/
├── services/components.py                   # replace_component (règle 5), replaceable_components
├── api/components.py                        # replace-component, replacements, replaceable-components
├── seed_components.py
└── tests/{test_rule_05_replacement,test_replacement_api,test_seed_components}.py
frontend/src/features/work-orders/{ReplacementsSection,ReplaceComponentDialog}.tsx · components-api.ts · replacement.test.tsx
frontend/src/features/assets/MountingHistoryTab.tsx · mounting-history.test.tsx
```

---

### Task 1: Historique de montage et service de remplacement (règle 5)

**Files:**
- Create: `backend/apps/assets/models/mounting.py`, migration `assets/00NN_mounting_history`, `backend/apps/work/services/components.py`, `backend/apps/work/tests/test_rule_05_replacement.py`
- Modify: `backend/apps/assets/models/__init__.py`, `backend/apps/assets/apps.py` (audit si le registre d'audit liste les modèles)

**Interfaces:**
- Consumes: `resources.save_part(part, *, user)` ; `parts_stock.issue_part(part, *, user, quantity, warehouse=None) -> stock.IssueResult` (`served`, `shortfall`) ; `parts_stock.is_stocked(part)` ; `warehouses.default_warehouse(site)` ; `assets.services.assets.root_machine(asset)` ; `orders.ensure_editable(wo)`.
- Produces:
  - `MountingHistory(BaseModel)` : `asset` (FK `Asset`, `related_name="mountings"`), `machine` (FK `Asset`, racine au moment de la pose, `related_name="+"`), `item` (FK `inventory.Item`, nullable), `quantity` (Decimal 12,3, défaut 1), `mounted_at` (datetime, nullable = inconnue), `removed_at` (nullable), `removal_reason` (FK `core.LookupValue`, nullable, `PROTECT`), `removal_comment` (texte), `mount_work_order` et `removal_work_order` (FK `"work.WorkOrder"` par chaîne, nullable, `PROTECT`), `work_order_part` (FK `"work.WorkOrderPart"`, nullable, `SET_NULL`), `replaces` (OneToOne vers soi, nullable, `related_name="replaced_by"`). Contrainte `assets_mounting_one_open` : unique `asset` quand `removed_at IS NULL`. Index `(machine, -mounted_at)`. `default_permissions = ()` (droits de la machine). Ordre `-mounted_at`.
  - `components.replaceable_components(work_order) -> list[Asset]` : nœuds `COMPONENT` non réformés et non supprimés de l'arbre de `work_order.asset` (le nœud lui-même s'il est un composant), triés par chemin ; vide sans machine.
  - `components.replace_component(work_order, *, user, component, removal_reason, item=None, warehouse=None, quantity=Decimal(1), removal_comment="") -> MountingHistory` (la nouvelle pose) : décisions 1 à 6. Ordre : verrou du nœud (`select_for_update`) → contrôles → pièce d'OT et sortie (refus `ValidationError({"quantity": …})` si `shortfall > 0`, avec le disponible dans le message) → fermeture de la pose ouverte ou création de la ligne de dépose → nouvelle pose → `component.installed_on = date locale du jour`.

- [ ] **Step 1: Écrire les tests** — `test_rule_05_replacement.py` (fixtures : machine avec un composant dont `spare_item` est un article stocké, 3 unités en stock au magasin principal du site ; OT en cours sur la machine) :
  - `test_rule_05_replacement_removes_mounts_and_issues_in_one_go` : après remplacement, une ligne déposée (`removed_at`, motif `CASSE`, `removal_work_order` = OT) et une ligne ouverte (`mount_work_order` = OT, `item` = pièce, `replaces` = ligne déposée, `machine` = machine) ; disponible 3 → 2 ; une pièce d'OT de cet article avec `quantity_used == 1` et un `cost` égal au CUMP ; `installed_on` = aujourd'hui.
  - `test_rule_05_shortage_writes_nothing` : stock 0 → `ValidationError` sur `quantity` ; `MountingHistory`, `WorkOrderPart`, `StockMovement` et `installed_on` inchangés.
  - `test_rule_05_reuses_the_planned_part_and_its_reservation` : OT approuvé avec 1 pièce prévue réservée, puis passé en cours → la même ligne de pièce sert, réservation consommée.
  - `test_first_replacement_records_the_original_mounting` : la ligne déposée a `mounted_at` = `installed_on` du nœud et `item` = `spare_item` ; sans `installed_on` → `mounted_at is None`.
  - `test_two_replacements_chain_the_history` : trois lignes, une seule ouverte, chaîne `replaces` respectée.
  - `test_equivalent_item_is_recorded_without_changing_the_spare_item`.
  - `test_non_stocked_item_is_declared_on_the_work_order` : pièce d'OT déclarée (quantité utilisée 1, coût de référence), aucun mouvement.
  - `test_only_in_progress_work_orders` (approuvé, terminé, clôturé → refus) ; `test_component_must_belong_to_the_work_order_machine` (autre machine, sous-ensemble, nœud réformé → refus) ; `test_replaceable_components_lists_the_tree` (composants triés, nœud seul si l'OT porte sur un composant, vide sans machine).
- [ ] **Step 2: Les voir échouer** — `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/work/tests/test_rule_05_replacement.py -q` → erreurs d'import (`MountingHistory`, `components`).
- [ ] **Step 3: Écrire le modèle, la migration (`makemigrations assets`), le service.**
- [ ] **Step 4: Les voir passer ; suite `apps/work apps/assets apps/inventory` ; ruff ; `makemigrations --check`.**

---

### Task 2: API du remplacement et de l'historique

**Files:**
- Create: `backend/apps/work/api/components.py`, `backend/apps/assets/api/mounting.py`, `backend/apps/work/tests/test_replacement_api.py`, `backend/apps/assets/tests/test_mounting_history_api.py`
- Modify: `backend/apps/work/api/orders.py` ou `nested.py` (actions sur le ViewSet des OT, comme les actions existantes), `backend/apps/assets/api/assets.py` (action `mounting-history`), `backend/schema.yml`

**Interfaces:**
- Consumes: tâche 1.
- Produces:
  - `MountingHistorySerializer` : `id`, `asset`, `asset_code`, `asset_name`, `machine_code`, `item`, `item_code`, `item_name`, `quantity`, `mounted_at`, `removed_at`, `removal_reason`, `removal_reason_label` (selon la langue), `removal_comment`, `mount_work_order`, `mount_work_order_code`, `removal_work_order`, `removal_work_order_code`, `part_cost` (coût de la pièce d'OT liée, ou null), `replaced` (pour une pose : `{removed_at, removal_reason_label, removal_comment, item_code}` de la ligne remplacée, ou null).
  - `POST /work-orders/{id}/replace-component/` : `{component, removal_reason, removal_comment?, item?, warehouse?, quantity?}` → `201` `MountingHistorySerializer` (la pose). Droits : décision 7 (même contrôle que `WorkOrderPartViewSet.can_write` pour `issue`), sinon `403`. Erreurs métier en `400`.
  - `GET /work-orders/{id}/replacements/` : les poses de l'OT (`mount_work_order` = OT), avec `replaced`.
  - `GET /work-orders/{id}/replaceable-components/` : `[{id, code, name, spare_item, spare_item_code, spare_item_name, stocked, available}]`, où `available` est le disponible au magasin principal du site (null si l'article n'est pas stocké).
  - `GET /assets/{id}/mounting-history/` : composant → ses lignes ; machine ou sous-ensemble → les lignes de tout son arbre (chemin) ; paginé ; droit `assets.view_asset` sur le site.

- [ ] **Step 1: Écrire les tests** — `test_replacement_api.py` : `test_technician_executing_replaces_a_component` (201, corps de la pose avec `replaced.removal_reason_label == "Casse"`) ; `test_storekeeper_may_replace_requester_may_not` (403) ; `test_shortage_returns_400_with_the_available_quantity` ; `test_reason_must_be_a_removal_reason_of_the_organisation` (motif `wo_type`, motif d'une autre organisation, motif désactivé → 400) ; `test_replacements_and_replaceable_components_of_a_work_order` (`available` = 3 avant, 2 après). `test_mounting_history_api.py` : `test_component_history` ; `test_machine_history_covers_its_tree` ; `test_other_site_is_hidden` (404).
- [ ] **Step 2: Les voir échouer** (404 sur les routes).
- [ ] **Step 3: Écrire sérialiseurs, actions, droits ; régénérer `schema.yml` (spectacular `--fail-on-warn`).**
- [ ] **Step 4: Les voir passer ; suite backend complète ; ruff ; schéma.**

---

### Task 3: Écrans

**Files:**
- Create: `frontend/src/features/work-orders/components-api.ts`, `ReplacementsSection.tsx`, `ReplaceComponentDialog.tsx`, `replacement.test.tsx` ; `frontend/src/features/assets/MountingHistoryTab.tsx`, `mounting-history.test.tsx`
- Modify: `frontend/src/features/work-orders/ResourcesTab.tsx` (section après « Pièces »), `frontend/src/features/assets/AssetPage.tsx` (onglet), `frontend/src/features/*/fixtures.ts`, locales FR/EN, `frontend/src/api/schema.d.ts` (`npm run api:types`)

**Interfaces:**
- Consumes: routes de la tâche 2.
- Produces:
  - Onglet « Ressources » de l'OT, section **« Composants remplacés »** : tableau Composant · Pièce déposée (motif, remarque) · Pièce posée (article, quantité, coût) · Le. Bouton **« Remplacer un composant »** visible sur un OT en cours si l'utilisateur peut sortir les pièces de l'OT (mêmes conditions que le bouton « Sortir » des pièces), et si `replaceable-components` n'est pas vide.
  - Fenêtre **« Remplacer un composant »** : Composant (liste `code — désignation`, avec la pièce de remplacement et « Disponible : N ») ; Motif de dépose (liste `removal_reason`, obligatoire) ; Remarque ; Pièce posée (préremplie avec la pièce de remplacement ; sélecteur d'articles existant) ; Magasin (préremplie avec le magasin principal) ; Quantité (1). Bouton « Remplacer », désactivé pendant l'envoi. L'erreur `400` s'affiche sous le champ concerné. En cas de succès : toast « Composant remplacé », puis rafraîchissement des pièces, des coûts et de la section.
  - Fiche machine ou composant : onglet **« Poses et déposes »** (après « Composants ») : frise par date, comme les historiques (retours du 2026-11-16). Chaque ligne indique la pose (article, OT, le), la dépose (motif, remarque, OT, le) et la durée de montage en jours. Les codes d'OT sont des liens. Message si vide : « Aucun remplacement enregistré. »

- [ ] **Step 1: Écrire les tests** (MSW) — `replacement.test.tsx` : le bouton n'apparaît que sur un OT en cours ; la fenêtre préremplit la pièce de remplacement et affiche « Disponible : 3 » ; « Remplacer » envoie `{component, removal_reason, item, warehouse, quantity: "1"}` ; une erreur `400` sur `quantity` s'affiche dans la fenêtre ; la section liste la pose avec le motif « Casse ». `mounting-history.test.tsx` : l'onglet montre la pose et la dépose avec leurs OT en liens ; message vide.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire les écrans, les traductions ; `npm run api:types`.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `format:check`, `build`.**

---

### Task 4: Jeu de démonstration, documentation et vérifications

**Files:**
- Create: `backend/apps/work/seed_components.py`, `backend/apps/work/tests/test_seed_components.py`
- Modify: `backend/apps/work/apps.py` ou le registre des seeders (après `seed_replenishment`), `docs/conception/00-synthese.md` (E44, ligne du lot 12), `02-modele-de-donnees.md` (§ 3 `MountingHistory` livré, tableau des règles), `03-api.md`, `04-ecrans.md`, `README.md`, `CLAUDE.md`

**Interfaces:**
- Produces: `seed_components(org) -> str`, idempotent (rien si une `MountingHistory` existe dans l'organisation) : deux remplacements faits par le service, sur des composants dont la pièce de remplacement est en stock sur le site. S'il n'y a pas d'OT en cours sur une telle machine, le jeu crée un OT correctif « Remplacement <composant> » par le service des OT et le passe en cours comme les autres jeux. Motifs Usure et Casse ; résumé « composants : N remplacements ».

- [ ] **Step 1: Écrire `test_seed_components.py`** : deux passages identiques ; 2 poses ouvertes liées à un OT ; chaque pose a sa sortie de stock imputée à l'OT ; aucun e-mail.
- [ ] **Step 2: Le voir échouer.**
- [ ] **Step 3: Écrire le jeu et la documentation** (E44 avec les décisions du plan, README : parcours technicien « Remplacer un composant », onglet « Poses et déposes » ; `CLAUDE.md` : lot 12.1 exécuté).
- [ ] **Step 4: Vérifications finales** : `pytest` complet ; ruff check et format ; `makemigrations --check` ; spectacular ; frontend `test`, `lint`, `typecheck`, `format:check`, `build` ; `migrate`, `seed_demo` deux fois ; `docker compose restart backend worker beat` ; essai de bout en bout par l'API et par Vite. Le technicien remplace un composant sur un OT en cours : disponible −1, coût sur l'OT, historique sur la machine. Une tentative avec un stock à zéro est refusée sans trace. Le demandeur reçoit `403`.
