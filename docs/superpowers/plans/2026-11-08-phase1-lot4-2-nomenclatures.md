# Phase 1 — Lot 4.2 : Nomenclatures et règle 12 — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Ce plan suit le lot 4.1 « Catalogue d'articles » (`2026-11-08-phase1-lot4-1-catalogue.md`), dont il consomme `Item`, `ItemReference`, `normalize`, `ItemPicker` et le jeu de 150 articles.

**Goal:** Relier les pièces aux machines : nomenclature de chaque machine, sous-ensemble ou composant (quantité installée, repère), pièce de remplacement d'un composant, « Où utilisé » depuis un article, import de la liste de pièces du constructeur depuis Excel (avec création des articles inconnus), nomenclature des modèles de machine copiée à la création, et la règle 12 : réformer une machine marque « à revoir » les pièces qu'elle était seule à utiliser.

**Architecture:** `BomLine` et `TemplateBomLine` vivent dans `assets` (02-modele § 6), qui importe `inventory` (sens unique, 01-architecture § 2.3). « Où utilisé » est donc servi par `assets` sous l'adresse `/items/{id}/where-used/`. La règle 12 s'exécute dans la transaction de la réforme (`assets.services.status.change_status`) et appelle `inventory.services.items.flag_for_review`.

**Tech Stack:** existant ; aucune nouvelle dépendance.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 10.2, § 4 (modèles), règle 12, données de démonstration ; conception : [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 6.1, 6.2, 12 et tableau des règles ; [03-api](../../conception/03-api.md) § 7, 8 et 15 ; [01-architecture](../../conception/01-architecture.md) § 3.1 ; [04-ecrans](../../conception/04-ecrans.md) § 3.9.

## Global Constraints

- SPEC 10.2 : « Correspondance entre pièces et machines/composants, avec la quantité installée sur chaque machine. » ; « Depuis une machine : sa liste de pièces de rechange, avec le stock disponible de chacune. » (stock : phase 2A) ; « Depuis une pièce : toutes les machines qui l'utilisent. » ; « Import de la liste de pièces du constructeur depuis Excel. »
- SPEC règle 12 : « La réforme d'une machine marque comme « à revoir » les pièces utilisées uniquement par cette machine. »
- SPEC § 4 : un modèle regroupe « l'arborescence des sous-ensembles et composants, la nomenclature de pièces, […] ».
- SPEC, imports : « Import et export Excel/CSV : machines, composants, articles, nomenclatures, […] ».
- Matrice, ligne « Machines, composants, modèles, nomenclatures » : Admin, Resp. maint., Méthodes : Tout ; Chef d'équipe, Technicien : L ; Magasinier, Acheteur, Direction : L ; RH : – ; Demandeur : L (sélection). Lire une nomenclature exige aussi la lecture du catalogue (`inventory.view_item`) : le demandeur ne la voit pas.
- Quantités en `Decimal(12,3)`, strictement positives.

## Review Focus

- **Réforme d'une machine dont une pièce sert aussi ailleurs** : la pièce n'est pas marquée ; une pièce utilisée seulement par la machine et ses composants l'est ; une pièce encore pièce de remplacement d'un composant actif ne l'est pas → tests tâche 2.
- **Article utilisé** : le supprimer est refusé avec le nombre de machines ; une ligne sur une machine réformée compte encore (l'historique reste lisible) → test tâche 1.
- **Liste du constructeur mal formée** : colonnes dans un autre ordre ou nommées « Qté », « Pos. », quantité « 2,5 » ou vide, ligne vide, référence trouvée sur deux articles → aperçu lisible, rien d'écrit avant la validation → tests tâche 3.
- **Double import de la même liste** : les lignes existantes sont mises à jour (même article, même repère), pas dupliquées → test tâche 3.
- **Droits par site** : un responsable limité au site SFX ne modifie pas la nomenclature d'une machine de SOU (403) et ne voit dans « Où utilisé » que les machines de ses sites → tests tâche 1.

## Hors périmètre de ce lot

- Stock disponible de chaque pièce dans la nomenclature, réservations, sorties : phase 2A (colonne « Stock » marquée « phase 2A »).
- Montage et démontage d'un composant (`MountingHistory`), unités sérialisées : phase 2A.

## Écarts à la conception (consignés à la tâche 10, écart E29)

1. La nomenclature se modifie nœud par nœud (`/assets/{id}/bom/`) ; la liste des pièces d'une machine regroupe celles de tout son arbre et les pièces de remplacement de ses composants (`/assets/{id}/spare-parts/`).
2. Règle 12 appliquée au nœud réformé et à son arbre (une machine ou un composant réformé seul) ; « utilisée ailleurs » = une ligne de nomenclature ou une pièce de remplacement sur un nœud non réformé et non supprimé. La nomenclature d'un modèle ne compte pas (un modèle n'est pas une machine en service).
3. La nomenclature d'une machine réformée est figée (lecture seule).
4. Import du constructeur en deux temps : `preview` (fichier → correspondances), puis `confirm` (lignes résolues en JSON : article existant ou article à créer) ; l'article créé reçoit la référence du constructeur de la machine.

## Structure des fichiers

```text
backend/apps/assets/
├── models/bom.py                    # BomLine, BomSource, TemplateBomLine
├── services/bom.py                  # lignes, pièces d'une machine, où utilisé, règle 12, modèles
├── services/bom_import.py           # liste du constructeur : lecture, correspondances, validation
├── api/bom.py                       # /assets/{id}/bom/, spare-parts, import, where-used
├── importers/bom.py                 # ressource « bom » de /imports/
└── tests/test_{bom,bom_api,rule12,bom_import,bom_importer,template_bom}.py
backend/apps/inventory/services/items.py   # flag_for_review, mark_reviewed, register_usage_check
frontend/src/features/
├── assets/SparePartsTab.tsx · BomImportDialog.tsx
├── items/WhereUsedTab.tsx · ReviewBanner.tsx
└── machine-templates/TemplateBomTab.tsx
```

---

### Task 1: Nomenclature et pièce de remplacement (modèle, services, API)

**Files:**
- Create: `backend/apps/assets/models/bom.py`, `backend/apps/assets/services/bom.py`, `backend/apps/assets/api/bom.py`, `backend/apps/assets/migrations/0007_bom.py`, `backend/apps/assets/tests/{test_bom,test_bom_api}.py`
- Modify: `backend/apps/assets/models/assets.py` (`spare_item`), `backend/apps/assets/services/assets.py`, `backend/apps/assets/api/assets.py` (sérialiseur), `backend/apps/assets/apps.py` (audit, contrôle d'usage), `backend/apps/inventory/services/items.py` (`register_usage_check`), `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: `inventory.Item` (lot 4.1, tâche 2) ; `delete_item` (lot 4.1).
- Produces:
  - `BomSource(TextChoices)` : `MANUAL` « Saisie », `IMPORT` « Import », `TEMPLATE` « Modèle ».
  - `BomLine(BaseModel)` : `asset` (FK `Asset`, CASCADE, `related_name="bom_lines"`), `item` (FK `inventory.Item`, PROTECT, `related_name="bom_lines"`), `installed_quantity` (`Decimal(12,3)`), `position_ref` (`CharField(30)`, blanc permis), `source` (défaut `MANUAL`), `notes`. Unicité `(asset, item, position_ref)`. `default_permissions = ("add", "change", "delete")`. Audit.
  - `Asset.spare_item` (FK `inventory.Item`, PROTECT, nullable, `related_name="spare_for"`) : composants seulement (`spare_item` « La pièce de remplacement concerne un composant. ») ; article de l'organisation ; ajouté aux champs modifiables et au sérialiseur (`spare_item`, `spare_item_code`, `spare_item_name`).
  - `services.bom` : `add_line(asset, *, item, installed_quantity, position_ref="", source="MANUAL", notes="", user=None) -> BomLine` ; `update_line(line, *, user=None, **changes)` ; `delete_line(line, *, user=None)`. Règles : quantité > 0 (`installed_quantity` « La quantité installée doit être positive. ») ; article de l'organisation du site ; même article et même repère déjà présents (`item` « Cet article figure déjà à ce repère. ») ; nœud réformé → `BusinessRuleError` « La nomenclature d'une machine réformée ne change plus. » (`code="decommissioned"`).
  - `services.bom.spare_parts(asset) -> list[dict]` : lignes du nœud et de ses descendants, puis pièces de remplacement des composants de l'arbre ; chaque ligne `{kind: "BOM"|"SPARE", id (ligne ou null), asset, asset_code, asset_name, item, item_code, item_name, criticality, stock_unit_code, installed_quantity (1 pour SPARE), position_ref, source}`, triées par code du nœud puis code de l'article.
  - `services.bom.where_used(item, *, sites) -> list[dict]` : lignes et pièces de remplacement de l'article sur les nœuds non supprimés des `sites` donnés ; `{kind, asset, asset_code, asset_name, node_type, status, site_code, machine, machine_code, installed_quantity, position_ref}`.
  - `services.bom.item_usage(item) -> str | None` enregistré par `inventory.services.items.register_usage_check` : « Utilisé sur %(count)s machine(s) ou composant(s). » (lignes et pièces de remplacement, nœuds réformés compris) ; `delete_item` refuse (`BusinessRuleError`, `code="in_use"`).
  - API : `/assets/{asset_pk}/bom/` (liste sans pagination, création, modification, suppression ; lecture : `assets.view_asset` sur le site **et** `inventory.view_item` ; écriture : `assets.<action>_bomline` sur le site) ; `BomLineSerializer = {id, item, item_code, item_name, stock_unit_code, criticality, installed_quantity, position_ref, source, notes}` ; `GET /assets/{id}/spare-parts/` → `SparePartSerializer[]` ; `GET /assets/{id}/spare-parts/export/?file_format=` (Nœud, Désignation du nœud, Nature de la ligne, Article, Désignation, Quantité, Unité, Repère, Criticité ; `apps.core.services.exports.render`) ; `GET /items/{item_pk}/where-used/` (`inventory.view_item`, sites où l'utilisateur a `assets.view_asset`), déclaré dans `config/api_v1.py` **avant** le routeur des articles.
  - `system_roles` : `ASSET_ALL` + `assets.add_bomline`, `assets.change_bomline`, `assets.delete_bomline`.

- [ ] **Step 1: Écrire les tests** — `test_bom.py` : ajout d'une ligne (2 roulements au repère « A-12 ») ; quantité 0 refusée ; même article au même repère refusé, permis à un autre repère ; ligne sur un nœud réformé refusée ; `spare_parts` d'une machine regroupe ses lignes, celles d'un moteur de son arbre et la pièce de remplacement du moteur ; `where_used` limité aux sites donnés ; `spare_item` sur une machine refusé ; supprimer un article utilisé (même seulement sur une machine réformée) refusé avec le nombre. `test_bom_api.py` : un responsable « tous sites » ajoute une ligne (201) ; un responsable limité à SFX reçoit 403 sur une machine de SOU ; un technicien lit, n'ajoute pas (403) ; un demandeur reçoit 403 en lecture (pas de catalogue) ; `where-used` d'un utilisateur limité à SFX ne montre pas les machines de SOU ; export de `spare-parts` (en-têtes).

- [ ] **Step 2: Lancer les tests et les voir échouer** — `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/assets/tests/test_bom.py apps/assets/tests/test_bom_api.py -q` → `ImportError` sur `BomLine`.

- [ ] **Step 3: Écrire modèle, migration, services, vues ; contrôle d'usage ; rôles ; schéma.**

- [ ] **Step 4: Lancer les tests** — `pytest -q`, `ruff`, `makemigrations --check`, `spectacular --fail-on-warn` : tout vert.

---

### Task 2: Règle 12 et articles à revoir

**Files:**
- Create: `backend/apps/assets/tests/test_rule12.py`
- Modify: `backend/apps/assets/services/status.py`, `backend/apps/assets/services/bom.py`, `backend/apps/inventory/services/items.py`, `backend/apps/inventory/api/items.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `inventory.services.items.flag_for_review(items, *, reason: str, user=None) -> int` : `review_status = TO_REVIEW`, `review_reason = reason`, audité ; renvoie le nombre d'articles marqués.
  - `inventory.services.items.mark_reviewed(item, *, note: str = "", user=None) -> Item` : `review_status = OK`, `review_reason = ""` ; la note va dans le journal d'audit ; article déjà à jour → `BusinessRuleError` « Cet article est déjà à jour. » (`code="not_to_review"`).
  - `assets.services.bom.flag_orphan_items(node, *, user=None) -> int` : articles des lignes et des pièces de remplacement de `node` et de son arbre qui ne servent plus sur aucun nœud non réformé et non supprimé ; motif « %(code)s réformé le %(date)s : seul équipement à utiliser cet article. » (date `JJ/MM/AAAA`, fuseau de l'organisation).
  - `change_status` : après la réforme en cascade, appelle `flag_orphan_items(current, user=user)` dans la même transaction.
  - API : `GET /items/to-review/` (liste paginée, mêmes filtres et sérialiseur que `/items/`, `review_status=TO_REVIEW` imposé) ; `POST /items/{id}/mark-reviewed/` `{note}` (`inventory.change_item` sur tous les sites) → `ItemSerializer`.

- [ ] **Step 1: Écrire les tests** — `test_rule12.py` : une machine dont le moteur porte 2 roulements X (seulement là) et 1 graisse Y (aussi sur une autre machine) : réforme → X `TO_REVIEW` avec le motif contenant le code de la machine, Y reste `OK` ; un article Z pièce de remplacement d'un composant d'une autre machine active n'est pas marqué ; un composant réformé seul marque ses propres articles orphelins ; une réforme refusée (motif vide) ne marque rien ; `mark_reviewed` remet `OK` et efface le motif ; `/items/to-review/` ne liste que les articles marqués ; un technicien reçoit 403 sur `mark-reviewed`.
- [ ] **Step 2: Les voir échouer. Step 3: Écrire. Step 4: Suite complète et contrôles.**

---

### Task 3: Import de la liste du constructeur

**Files:**
- Create: `backend/apps/assets/services/bom_import.py`, `backend/apps/assets/tests/test_bom_import.py`, `docs/exemples/liste-constructeur.xlsx` (6 lignes pour PR-400, dont une référence inconnue : fichier du contrôle manuel, produit par la même fonction que le test)
- Modify: `backend/apps/assets/api/bom.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: `apps.core.services.imports.read_rows(content, original_name) -> (headers, rows)`, `normalise(text)`, `UnreadableFileError` (lot 2.2) ; `inventory.references.normalize` ; `inventory.services.items.create_item` ; `inventory.services.references` (ajout d'une référence).
- Produces:
  - En-têtes reconnus (après `normalise`) : repère ← « repère », « pos », « position », « item » ; référence ← « référence », « ref », « réf. », « part number », « code » ; désignation ← « désignation », « description », « libellé » ; quantité ← « quantité », « qté », « qty », « nombre ». Référence et quantité obligatoires (`file` « Colonnes introuvables : %(columns)s. ») ; 500 lignes au plus (`file` « Le fichier dépasse 500 lignes. ») ; lignes entièrement vides ignorées.
  - `bom_import.preview(asset, upload) -> dict` : `{rows: [{row, position_ref, reference, designation, quantity, status: "MATCHED"|"AMBIGUOUS"|"UNKNOWN"|"ERROR", item: {id, code, name}|null, candidates: [{id, code, name}], matched_by: "CODE"|"REFERENCE"|null, in_bom: bool, errors: [str]}], summary: {matched, ambiguous, unknown, errors}}`. Correspondance : code d'article exact, sinon une référence normalisée égale (tout type) ; plusieurs articles → `AMBIGUOUS` ; quantité « 2,5 » acceptée, vide ou ≤ 0 → `ERROR` « Quantité invalide. ». Rien n'est écrit.
  - `bom_import.confirm(asset, rows, *, user) -> dict` : `rows = [{position_ref, reference, quantity, item: uuid} | {position_ref, reference, quantity, create: {category, stock_unit, name}}]` ; transaction unique, tout ou rien ; erreurs sous `rows.<index>.<champ>` ; un article créé (et un article trouvé par une autre référence) reçoit la référence `MACHINE_BUILDER` de la ligne, tiers = constructeur de la machine racine, si elle manque ; ligne existante (même article, même repère) → quantité mise à jour, sinon ligne `source = IMPORT`. Renvoie `{created_items, added_lines, updated_lines}`.
  - API : `POST /assets/{id}/bom/import/preview/` (multipart `file`) et `POST /assets/{id}/bom/import/confirm/` (JSON) ; droit `assets.add_bomline` sur le site ; une ligne `create` exige `inventory.add_item` sur tous les sites (403 sinon).

- [ ] **Step 1: Écrire les tests** — fichier Excel « Pos. ; Part number ; Description ; Qté » (colonnes dans le désordre) : une ligne trouvée par code, une par référence constructeur Schuler normalisée (« 0815 4471 »), une inconnue, une quantité « 2,5 », une quantité vide (`ERROR`), une ligne vide ignorée, une référence portée par deux articles (`AMBIGUOUS` avec 2 candidats) ; rien d'écrit après `preview` ; colonne quantité absente → erreur `file` ; `confirm` crée l'article inconnu (code attribué, référence constructeur avec le tiers Schuler) et 3 lignes `IMPORT` ; un second `confirm` identique met à jour les quantités sans doublon ; une ligne invalide annule tout (`rows.1.quantity`) ; un responsable sans `inventory.add_item` reçoit 403 sur une ligne `create`, réussit avec des articles existants.
- [ ] **Step 2–4.**

---

### Task 4: Import et export génériques des nomenclatures

**Files:**
- Create: `backend/apps/assets/importers/bom.py`, `backend/apps/assets/tests/test_bom_importer.py`
- Modify: `backend/apps/assets/apps.py`

**Interfaces:**
- Produces: `BomImporter` (ressource `bom`, « Nomenclatures », permission `assets.add_bomline`) ; colonnes `site`* « Site », `asset`* « Machine ou composant (code) », `item`* « Article (code) », `quantity`* « Quantité installée », `position_ref` « Repère », `notes` « Remarques ». Même article et même repère → quantité mise à jour. Erreurs rattachées à la colonne (`as_row_error`, aides partagées du lot 4.1).
- [ ] **Step 1: Tests** — deux lignes valides puis une mise à jour ; nœud inconnu → « Machine ou composant (code) » ; article inconnu → « Article (code) » ; quantité « 0 » → « Quantité installée » ; nœud réformé → erreur sur la ligne ; ressource proposée à un responsable « tous sites ».
- [ ] **Step 2–4.**

---

### Task 5: Nomenclature des modèles de machine

**Files:**
- Create: `backend/apps/assets/migrations/0008_template_bom.py`, `backend/apps/assets/tests/test_template_bom.py`
- Modify: `backend/apps/assets/models/bom.py` (`TemplateBomLine`), `backend/apps/assets/models/templates.py` (`TemplateNode.spare_item`), `backend/apps/assets/services/templates.py`, `backend/apps/assets/api/templates.py`, `backend/apps/assets/api/template_serializers.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `TemplateBomLine(BaseModel)` : `template` (FK, CASCADE, `related_name="bom_lines"`), `node` (FK `TemplateNode`, CASCADE, nullable : vide = niveau machine), `item` (FK, PROTECT), `installed_quantity`, `position_ref`. Unicité `(template, node, item, position_ref)` (`nulls_distinct=False`). `default_permissions = ()`.
  - `TemplateNode.spare_item` (FK `inventory.Item`, PROTECT, nullable ; composants seulement).
  - `services.templates` : `add_bom_line(template, *, item, installed_quantity, node=None, position_ref="", user=None)`, `update_bom_line`, `delete_bom_line` (brouillon seulement, comme les nœuds : `BusinessRuleError` `code="not_draft"`) ; `instantiate` copie les lignes sur la machine et ses nœuds (`source = TEMPLATE`) et les pièces de remplacement ; `new_version` copie lignes et pièces ; `save_as_template` reprend les lignes et pièces de l'arbre de la machine ; `bom.item_usage` compte aussi les modèles (« … ou %(templates)s modèle(s) »).
  - API : `/machine-templates/{template_pk}/bom/` (comme `/nodes/` : lecture `view_machinetemplate`, écriture `change_machinetemplate`) ; `TemplateBomLineSerializer = {id, node, node_suffix, item, item_code, item_name, installed_quantity, position_ref}` ; `spare_item` dans `TemplateNodeSerializer`.
- [ ] **Step 1: Tests** — ligne au niveau machine et ligne sur le nœud `-M1` ; ligne sur un modèle actif refusée ; `instantiate` → la machine porte la ligne machine, `RS-40-M1` la ligne du nœud et la pièce de remplacement, `source = TEMPLATE` ; `new_version` copie les lignes vers les nœuds copiés ; `save_as_template` reprend les lignes de `PR-400` et de ses composants ; supprimer un article utilisé seulement par un modèle est refusé.
- [ ] **Step 2–4.**

---

### Task 6: Frontend : pièces de rechange d'une machine

**Files:**
- Create: `frontend/src/features/assets/{bom-api.ts,SparePartsTab.tsx,BomLineDialog.tsx,spare-parts.test.tsx}`
- Modify: `frontend/src/features/assets/AssetPage.tsx` (onglet), `frontend/src/features/assets/AssetForm.tsx` et `ComponentFormDialog.tsx` (pièce de remplacement d'un composant, `ItemPicker`), locales, `test/server.ts`, `test/fixtures.ts`

**Interfaces:**
- Produces: onglet **Pièces de rechange** (visible avec `inventory.view_item`) sur machines, sous-ensembles et composants : tableau des pièces de l'arbre (Nœud, Article (lien), Désignation, Quantité + unité, Repère, Nature « Nomenclature » ou « Pièce de remplacement », Criticité, colonne « Stock : phase 2A ») ; filtre « Ce nœud seulement » ; « Ajouter une pièce » (`ItemPicker`, quantité, repère) sur le nœud courant, modification et suppression de ses lignes (`assets.change_bomline` sur le site) ; « Importer la liste du constructeur » (tâche 7) ; export. Nœud réformé : lecture seule avec la mention « Machine réformée ». Champ « Pièce de remplacement » du formulaire d'un composant.
- [ ] **Step 1: Tests** — l'onglet liste les lignes du nœud et de son arbre et la pièce de remplacement ; ajout (POST `item`, `installed_quantity`, `position_ref`) ; quantité 0 refusée côté client ; « Ce nœud seulement » filtre ; technicien : pas de bouton ; machine réformée : pas de bouton, mention affichée ; le formulaire d'un composant enregistre `spare_item`.
- [ ] **Step 2–4** — `npm run test`, `lint`, `typecheck`, `prettier --check`.

---

### Task 7: Frontend : import de la liste du constructeur

**Files:**
- Create: `frontend/src/features/assets/{BomImportDialog.tsx,bom-import.test.tsx}`
- Modify: `frontend/src/features/assets/SparePartsTab.tsx`, locales, `test/server.ts`

**Interfaces:**
- Produces: dialogue en trois temps : **fichier** (Excel ou CSV, modèle de colonnes affiché) → **aperçu** (une ligne par pièce : repère, référence, désignation, quantité, état « Trouvé » / « À choisir » / « Inconnu » / « Erreur » ; pour « À choisir » une liste des candidats ; pour « Inconnu » : « Choisir un article » (`ItemPicker`), « Créer l'article » (sous-famille, unité de sortie, désignation reprise de la liste ; seulement avec `inventory.add_item`) ou « Ignorer ») → **validation** (POST `confirm`, résumé « 2 articles créés, 5 lignes ajoutées, 1 mise à jour », rafraîchissement de l'onglet). Le bouton de validation reste inactif tant qu'une ligne « À choisir » ou « Inconnu » n'est pas résolue ou ignorée.
- [ ] **Step 1: Tests** — l'aperçu affiche les quatre états ; valider est bloqué tant qu'une ligne inconnue n'est pas résolue ; choisir « Créer l'article » envoie `create: {category, stock_unit, name}` ; « Ignorer » retire la ligne de l'envoi ; le résumé s'affiche ; sans `inventory.add_item`, « Créer l'article » n'est pas proposé.
- [ ] **Step 2–4.**

---

### Task 8: Frontend : « Où utilisé » et articles à revoir

**Files:**
- Create: `frontend/src/features/items/{WhereUsedTab.tsx,ReviewBanner.tsx,where-used.test.tsx}`
- Modify: `frontend/src/features/items/ItemPage.tsx` (onglet, bandeau), `frontend/src/features/items/ItemsPage.tsx` (raccourci « À revoir » avec le nombre), `frontend/src/features/assets/StatusDialog.tsx` (avertissement de la réforme), locales, `test/server.ts`

**Interfaces:**
- Produces: onglet **Où utilisé** de la fiche article : Site, Machine (lien), Nœud (lien), Nature, Quantité, Repère, Statut (badge, « Réformée » grisé) ; total des quantités installées sur les nœuds actifs. **Bandeau** « À revoir » avec le motif et « Marquer comme revu » (note facultative, `inventory.change_item`). Liste : raccourci « À revoir (n) » qui pose le filtre. Dialogue de réforme : « Les pièces utilisées uniquement par cette machine seront marquées « à revoir ». » ; après la réforme, les requêtes des articles sont invalidées.
- [ ] **Step 1: Tests** — l'onglet liste deux machines et le total ; le bandeau affiche le motif ; « Marquer comme revu » envoie la note et masque le bandeau ; un technicien voit le bandeau sans le bouton ; le dialogue de réforme affiche l'avertissement.
- [ ] **Step 2–4.**

---

### Task 9: Frontend : nomenclature des modèles

**Files:**
- Create: `frontend/src/features/machine-templates/{TemplateBomTab.tsx,template-bom.test.tsx}`
- Modify: `frontend/src/features/machine-templates/TemplatePage.tsx` (onglet), `frontend/src/features/machine-templates/TemplateNodeDialog.tsx` (pièce de remplacement), locales, `test/server.ts`

**Interfaces:**
- Produces: onglet **Nomenclature** d'un modèle : lignes groupées par nœud (« Machine » d'abord), ajout avec choix du nœud et `ItemPicker`, modification et suppression en brouillon seulement (actif ou obsolète : lecture seule, « Créer une nouvelle version pour modifier ») ; champ « Pièce de remplacement » du dialogue d'un nœud composant.
- [ ] **Step 1: Tests** — ajout d'une ligne au nœud `-M1` (POST `node`, `item`, `installed_quantity`) ; modèle actif en lecture seule ; la pièce de remplacement d'un nœud est enregistrée.
- [ ] **Step 2–4.**

---

### Task 10: Jeu de démonstration, documentation et vérification de bout en bout

**Files:**
- Create: `backend/apps/assets/tests/test_seed_bom.py`
- Modify: `backend/apps/assets/seed.py` (`seed_bom`, enregistré après `seed_templates`), `docs/conception/00-synthese.md` (E29), `02-modele-de-donnees.md` § 6, `03-api.md` § 7, 8 et 15, `README.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: les 150 articles du lot 4.1 (dont les trois articles propres à la presse PM-80).
- Produces: `seed_bom(org) -> str` (« <n> lignes de nomenclature sur <m> machines, <p> pièces de remplacement, <r> articles à revoir »), idempotent (un nœud ou un modèle qui a déjà des lignes est laissé tel quel) ; règles pinnées :
  - Pièces de remplacement des composants non réformés, par type : MOT → `ELE-MOT`, RED → `MEC-RED`, ROU → `MEC-ROU`, POM → `HYD-POM`, VER → `PNE-VER`, VAR → `ELN-VAR`, API → `ELN-API`.
  - Lignes par type de nœud : MOT : `MEC-ROU` ×2 ; RED : `MEC-JOI` ×2, `CSO-HUI` ×2,5 L ; POM : `HYD-FLT` ×1, `MEC-JOI` ×1, `HYD-FLE` ×2 ; VER : `MEC-JOI` ×1 ; TOR : `CSO-USU` ×4 ; ARM : `ELE-CON` ×3, `ELE-FUS` ×6, `ELN-CAP` ×2 ; GRH : `HYD-FLT` ×2, `HYD-FLE` ×4 ; GRM : `MEC-ACC` ×1, `MEC-COU` ×2 ; machine : `CSO-GRA` ×1, `PNE-DIS` ×2, `PNE-RAC` ×10 ; repères `<suffixe>-<n°>`. Dans chaque sous-famille, les articles sont pris à tour de rôle (n-ième usage → article n modulo le nombre), hors articles propres à PM-80 (même tour de rôle pour les pièces de remplacement) ; `OUT` n'entre dans aucune nomenclature. Enfin, chaque article (hors `OUT`) encore inutilisé est ajouté, ×1, au niveau d'une machine active (machines prises à tour de rôle par code) : les 150 articles « avec nomenclatures » de la SPEC, outillage excepté.
  - **Cas d'école** : `PR-400` (Schuler) porte au repère « A-12 » 4 roulements « 6205-2RS » (référence constructeur « 0815-4471 »).
  - **PM-80** (réformée au lot 3) : ses trois articles propres, écrits directement (`BomLine.objects.bulk_create`, nomenclature historique d'une machine déjà réformée), puis `flag_orphan_items` → 3 articles « à revoir ».
  - Modèles : mêmes règles par type de nœud ; les modèles déjà actifs reçoivent leurs lignes et pièces par écriture directe (le service n'édite que les brouillons ; le jeu complète des modèles existants).
- [ ] **Step 1: Test** — après `seed_core`, `seed_locations`, `seed_items`, `seed_assets`, `seed_templates`, `seed_bom` deux fois : même nombre de lignes ; au moins 40 machines avec des lignes ; tous les articles hors outillage utilisés (ligne ou pièce de remplacement) ; la ligne « A-12 » de PR-400 ; 3 articles `TO_REVIEW` dont le motif cite PM-80 ; `ROB-KR210` v2 a des lignes ; aucune ligne `OUT`.
- [ ] **Step 2–4** ; `seed_demo` sur la pile (deux fois).
- [ ] **Step 5:** consigner E29 (les 4 points de la section « Écarts ») et mettre la conception à jour.
- [ ] **Step 6:** vérification complète (backend : `pytest`, `ruff`, `makemigrations --check`, `spectacular --fail-on-warn` ; frontend : `test`, `lint`, `typecheck`, `prettier --check`, `build`).
- [ ] **Step 7:** pile : `docker compose up -d --build`, `migrate`, `seed_demo` ; script par le proxy Vite : pièces de PR-400 (dont A-12), « où utilisé » du roulement 6205-2RS, ajout puis suppression d'une ligne, aperçu et validation d'une liste constructeur de 3 lignes (dont une inconnue créée), réforme d'une machine d'essai créée depuis `CNV-RLX` → articles marqués, `mark-reviewed`, import `bom` de 2 lignes dont une fausse ; objets d'essai supprimés ensuite.

## Contrôles manuels (navigateur, `admin@demo.gmao` / `Demo-2026!`)

1. Machine PR-400 › Pièces de rechange : la ligne A-12 (roulement Schuler), les pièces des moteurs, les pièces de remplacement.
2. Fiche du roulement 6205-2RS › Où utilisé : les machines qui l'utilisent, avec leurs quantités.
3. Pièces › « À revoir » : les trois articles de PM-80, avec le motif ; en marquer un comme revu.
4. Importer une liste constructeur sur une machine (fichier fourni dans `docs/exemples/liste-constructeur.xlsx`, créé à la tâche 3) : résoudre la ligne inconnue, valider.
5. Modèle `CNV-RLX` › Nouvelle version › Nomenclature : ajouter une pièce, activer, créer une machine : la pièce est sur la machine.
