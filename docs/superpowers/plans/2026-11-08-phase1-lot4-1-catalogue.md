# Phase 1 — Lot 4.1 : Catalogue d'articles — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit** (l'utilisateur commite lui-même). Lot 3 validé le 2026-11-08 (« etape suivante »). Le lot 4 est découpé en deux plans : ce plan (4.1), puis le lot 4.2 « Nomenclatures et règle 12 » (`2026-11-08-phase1-lot4-2-nomenclatures.md`).

**Goal:** Le catalogue des pièces de rechange : familles et sous-familles d'articles avec leurs caractéristiques, articles codifiés automatiquement (famille-sous-famille-n°) avec une désignation normalisée construite depuis un gabarit, unités d'achat et de sortie, classification, traçabilité ; références multiples (interne, OEM, constructeur de la machine, fournisseur) et équivalences ; une recherche par n'importe quelle référence qui montre l'article et ses équivalents.

**Architecture:** Nouvelle app `inventory` (au-dessus de `locations`, sous `assets` : 01-architecture § 2.3), référentiel commun à l'organisation (`OrganisationScopedViewSet`, E2). La validation des attributs dynamiques, aujourd'hui dans `assets`, passe dans `common` pour servir aux familles de machines et aux familles d'articles. Le code d'un article vient de la numérotation du lot 2.1 (`next_code(..., object_type="ITEM", scope_key=<famille-sous-famille>, tokens={FAM, SFAM})`).

**Tech Stack:** existant ; aucune nouvelle dépendance.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 10.1 et règle 18 ; conception : [00-synthese](../../conception/00-synthese.md) D20, D21, E2, E18 ; [01-architecture](../../conception/01-architecture.md) § 2.3 et 3.1 ; [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 12 ; [03-api](../../conception/03-api.md) § 15 ; [04-ecrans](../../conception/04-ecrans.md) § 3.9.

## Global Constraints

- SPEC 10.1 : « Codification structurée (famille-sous-famille-n°). » ; « Désignation normalisée : nom + caractéristiques clés (ex. « Roulement à billes 6205-2RS 25x52x15 »). » ; « Familles : mécanique, électrique, électronique, pneumatique, hydraulique, consommable, outillage. »
- SPEC 10.1 : « Unités : unité d'achat et unité de sortie, avec conversion (ex. achat par boîte de 10, sortie à l'unité). » (D21 : le stock est tenu en unité de sortie.)
- SPEC 10.1, références : « référence interne ; référence du fabricant d'origine (OEM) ; référence du constructeur de la machine ; références équivalentes ou de substitution (interchangeabilité totale ou partielle, dans un sens ou dans les deux). Objectif : identifier qu'une pièce vendue cher par le constructeur est une pièce standard disponible moins chère ailleurs. »
- SPEC 10.1 : « Caractéristiques techniques par famille, photo, plan, fiche technique. » ; classification « criticité : vitale / importante / standard ; type : stratégique […], consommable ou réparable ; mode de gestion : stockée ou non stockée » (E18 : trois indicateurs non exclusifs) ; « Traçabilité : par lot ou par n° de série, date de péremption […], conditions de stockage. »
- Matrice des rôles, ligne « Catalogue de pièces » : Admin, Resp. maint., Méthodes, Magasinier : Tout ; Chef d'équipe, Technicien, Direction : L ; Acheteur : L, M (références fournisseurs) ; RH, Demandeur : – . Écrire dans un référentiel de l'organisation exige un rôle valable sur tous les sites (E24).
- Montants en `Decimal(14,3)`, quantités en `Decimal(12,3)`.
- Conventions des lots précédents (erreurs de champ des services en `ValidationError`, clés `attributes.<code>`, audit, suppression logique, i18n FR/EN, commandes Docker, régénération du schéma et des types).

## Review Focus

- **Codes d'articles** : deux créations simultanées dans une sous-famille n'obtiennent jamais le même code ; un code saisi à la main n'entre pas en collision avec la numérotation (le numéro suivant le saute) → tests tâche 2.
- **Référence saisie de mille façons** : « 6205-2RS », « 6205 2RS », « 62052rs » retrouvent le même article ; une équivalence à sens unique n'apparaît que dans son sens → tests tâche 3.
- **Équivalence absurde** : un article équivalent à lui-même, ou deux fois au même article → refusé → test tâche 3.
- **Acheteur** : il modifie les références d'un article mais pas l'article lui-même ; un technicien ne modifie rien → tests tâches 2 et 3.
- **Changement de sous-famille** : le code de l'article ne change pas ; les attributs suivent la nouvelle famille → test tâche 2.

## Hors périmètre de ce lot

- **Lot 4.2** : nomenclatures (machine/composant ↔ article), pièce de remplacement d'un composant, « où utilisé », import de la liste du constructeur, nomenclature des modèles de machine, règle 12.
- **Phase 2A** : stock, magasins, lots et numéros de série (`Lot`, `SerialUnit`), conditions d'achat et prix (le « meilleur prix connu » de la recherche par référence), étiquettes d'articles, `/scan/` (scanner et étiquettes arrivent avec le stock).
- Coût moyen pondéré (CUMP) : 2A ; à ce lot, un **coût de référence** saisi (Q4).

## Écarts à la conception (consignés à la tâche 10, écart E28)

1. Le code d'une sous-famille est court (`ROU`), unique dans sa famille ; la portée de numérotation est `FAMILLE-SOUS-FAMILLE` (`MEC-ROU`), le code d'article `MEC-ROU-00042`.
2. Un code d'article peut être saisi (import d'un catalogue existant) ; vide, il est attribué par la numérotation, qui saute les codes déjà pris.
3. La validation des attributs dynamiques passe dans `common` (partagée par les familles de machines et d'articles).
4. Une équivalence partielle exige ses conditions (limites de l'interchangeabilité).
5. L'acheteur reçoit les droits sur toutes les références d'un article (pas seulement les références fournisseurs) : une permission par type serait disproportionnée.
6. `/scan/` reporté à la phase 2A (étiquettes et scan arrivent avec le stock) ; la photo d'un article est un document de type « Photo » (pas de champ `photo_document_id`).

## Structure des fichiers

```text
backend/
├── apps/common/attributes.py           # AttributeDataType, convert_value, clean_values (partagés)
├── apps/assets/services/attributes.py  # s'appuie sur common.attributes (comportement inchangé)
├── apps/inventory/
│   ├── apps.py · seed.py · references.py (normalisation)
│   ├── models/{__init__,categories,items,references}.py
│   ├── services/{categories,items,references,designation}.py
│   ├── api/{categories,items,references}.py
│   ├── importers/items.py
│   └── tests/test_{categories,items,items_api,references,importer,seed}.py
frontend/src/features/
├── item-categories/                    # Administration › Familles d'articles
└── items/                              # catalogue, création, fiche, recherche par référence, ItemPicker
```

---

### Task 1: Attributs partagés et familles d'articles (API)

**Files:**
- Create: `backend/apps/common/attributes.py`, `backend/apps/inventory/{__init__,apps}.py`, `backend/apps/inventory/models/{__init__,categories}.py`, `backend/apps/inventory/services/{__init__,categories,designation}.py`, `backend/apps/inventory/api/{__init__,categories}.py`, `backend/apps/inventory/migrations/0001_initial.py`, `backend/apps/inventory/tests/{__init__,test_categories}.py`
- Modify: `backend/apps/assets/services/attributes.py`, `backend/apps/assets/models/classes.py` (`AttributeDataType` réexporté depuis `common`), `backend/config/settings/base.py` (`INSTALLED_APPS` : `apps.inventory` avant `apps.assets`), `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `apps.common.attributes` : `AttributeDataType` (déplacé tel quel) ; `convert_value(data_type, choices, value)` (conversions et messages des attributs du lot 3.1) ; `clean_values(definitions, values, *, partial=False, prefix="attributes") -> dict` (définitions : objets avec `code`, `data_type`, `choices`, `required` ; erreurs sous `<prefix>.<code>`). `apps.assets.services.attributes.clean_attributes` délègue à `clean_values` : tous les tests d'`assets` restent verts sans modification.
  - `TechnicalFamily(TextChoices)` : `MECHANICAL` « Mécanique », `ELECTRICAL` « Électrique », `ELECTRONIC` « Électronique », `PNEUMATIC` « Pneumatique », `HYDRAULIC` « Hydraulique », `CONSUMABLE` « Consommable », `TOOLING` « Outillage ».
  - `ItemCategory(BaseModel, SoftDeleteModel)` : `organisation`, `parent` (FK `self`, PROTECT, nullable ; une famille n'a pas de parent, une sous-famille a une famille pour parent : deux niveaux exactement), `code` (`CharField(10)`, majuscules, `^[A-Z0-9]{2,10}$`), `name`, `technical_family` (obligatoire pour une famille, hérité par la sous-famille), `designation_template` (`CharField(200)`, vide permis). Unicité `(organisation, parent, code)` vivante (`nulls_distinct=False`). Propriété `full_code` (`MEC` ou `MEC-ROU`).
  - `ItemCategoryAttribute(BaseModel)` : comme `AssetClassAttribute` (`code`, `label`, `data_type`, `unit`, `choices`, `required`, `rank`) + `in_designation` (bool). `default_permissions = ()`. Un code est unique dans la famille et ses sous-familles.
  - `services.categories` : `create_category(*, organisation, code, name, parent=None, user=None, **fields)`, `update_category(category, **changes)` (le code et le parent ne changent plus après création), `delete_category(category)` (refus `has_children` « Supprimez d'abord les sous-familles. », `in_use` « %(count)s article(s) l'utilisent. »), `effective_attributes(category) -> list` (famille puis sous-famille, par rang), `save_attribute(attribute)`.
  - Règles : sous-famille sous une famille seulement (`parent` « Une sous-famille se range sous une famille. ») ; famille sans famille technique (`technical_family` « Choisissez la famille technique. ») ; gabarit : chaque `{jeton}` est un code d'attribut de la famille ou de la sous-famille, ou `{name}` (`designation_template` « Élément inconnu dans le gabarit : {%(token)s}. »).
  - `services.designation.build(category, attributes: dict) -> str` : gabarit de la sous-famille (sinon celui de la famille) dont les `{code}` prennent les valeurs (nombres sans « .0 » inutile) ; sans gabarit : nom de la sous-famille suivi des valeurs des attributs `in_designation` dans l'ordre des rangs ; jeton sans valeur retiré, espaces multiples réduits.
  - API (`OrganisationScopedViewSet`, `inventory.<action>_itemcategory`) : `/item-categories/?parent=&technical_family=&search=` ; `ItemCategorySerializer = {id, parent, code, full_code, name, technical_family, designation_template, attributes, inherited_attributes}` ; `/item-categories/{id}/attributes/` (comme les attributs des familles de machines, droits de la famille) ; `POST /item-categories/{id}/designation-preview/` `{attributes}` → `{designation}` (lecture) ; `/history/`.
  - `system_roles` : `MANAGED_APPS` + `inventory` ; `CATALOG_READ = ("inventory.view_item", "inventory.view_itemcategory")` ; `CATALOG_ALL = CATALOG_READ + add/change/delete_item + add/change/delete_itemcategory + add/change/delete_itemreference` ; Resp. maint., Méthodes, Magasinier : `CATALOG_ALL` ; Chef d'équipe, Technicien : `CATALOG_READ` ; Acheteur : `CATALOG_READ + add/change/delete_itemreference` ; Direction : `VIEW_ALL` (le catalogue en fait partie dès qu'`inventory` est dans `MANAGED_APPS`) ; RH, Demandeur : rien.

- [ ] **Step 1: Écrire les tests** — `test_categories.py` : une sous-famille hérite des attributs de sa famille ; `build` avec le gabarit « Roulement à billes {ref} {d}x{D}x{B} » et `{ref: "6205-2RS", d: 25, D: 52, B: 15}` → « Roulement à billes 6205-2RS 25x52x15 » ; un jeton absent est retiré (« Roulement à billes 25x52x15 » sans `ref`) ; sans gabarit : « Courroie trapézoïdale SPA 1250 » à partir des attributs `in_designation` ; jeton inconnu refusé ; une sous-famille sous une sous-famille refusée ; code en double dans la même famille refusé, permis dans une autre famille ; famille avec sous-familles non supprimable ; un magasinier limité à un site lit mais ne crée pas (403) ; un technicien lit ; un demandeur reçoit 403 ; `designation-preview` renvoie la désignation. Et `pytest apps/assets` reste vert après le déplacement des attributs.

- [ ] **Step 2: Lancer les tests et les voir échouer** — `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/inventory -q` → erreur de collecte (`apps.inventory` absente).

- [ ] **Step 3: Écrire `common/attributes.py`, faire déléguer `assets`, créer l'app `inventory` (familles, attributs, désignation, API) ; migration ; schéma.**

- [ ] **Step 4: Lancer les tests** — `pytest -q`, `ruff`, `makemigrations --check`, `spectacular --fail-on-warn` : tout vert.

---

### Task 2: Articles (modèle, services, API)

**Files:**
- Create: `backend/apps/inventory/models/items.py`, `backend/apps/inventory/services/items.py`, `backend/apps/inventory/api/items.py`, `backend/apps/inventory/migrations/0002_item.py`, `backend/apps/inventory/tests/{test_items,test_items_api}.py`
- Modify: `backend/apps/inventory/apps.py` (audit, recherche, cible de documents), `backend/apps/core/models/saved_views.py` (+ `("items", _("Articles"))`, migration `core`), `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `ItemCriticality` : `VITAL` « Vitale », `IMPORTANT` « Importante », `STANDARD` « Standard » ; `StockPolicy` : `STOCKED` « Stockée », `NON_STOCKED` « Non stockée » ; `Tracking` : `NONE` « Aucune », `LOT` « Par lot », `SERIAL` « Par n° de série » ; `ReviewStatus` : `OK` « À jour », `TO_REVIEW` « À revoir ».
  - `Item(BaseModel, SoftDeleteModel)` : `organisation`, `code` (`CharField(40)`), `name` (`CharField(250)`, désignation normalisée), `category` (FK sous-famille, PROTECT), `stock_unit` (FK `core.UnitOfMeasure`, PROTECT, obligatoire), `purchase_unit` (FK, nullable), `purchase_factor` (`Decimal(12,3)`, défaut 1, > 0), `attributes` (`JSONField`), `criticality` (défaut `STANDARD`), `is_strategic`, `is_consumable`, `is_repairable` (bools), `stock_policy` (défaut `STOCKED`), `tracking` (défaut `NONE`), `has_expiry`, `shelf_life_days` (`PositiveIntegerField`, nullable ; seulement si `has_expiry`), `storage_conditions` (`TextField`), `reference_cost` (`Decimal(14,3)`, nullable), `review_status` (défaut `OK`), `review_reason` (`TextField`). Unicité `(organisation, Upper(code))` vivante.
  - `services.items` : `create_item(*, organisation, category, stock_unit, name="", code="", user=None, **fields) -> Item` : code vide → `next_code(organisation.id, "ITEM", scope_key=category.full_code, tokens={"FAM": famille.code, "SFAM": sous-famille.code})`, en sautant un code déjà pris ; désignation vide → `designation.build(category, attributes)` ; attributs nettoyés par `clean_values` (attributs de la famille et de la sous-famille) ; `update_item(item, *, user=None, **changes)` (le code ne change pas ; changer de sous-famille revalide les attributs) ; `delete_item(item, *, user=None)` (suppression logique ; le refus « utilisé dans une nomenclature » arrive au lot 4.2 par un contrôle enregistré, comme les emplacements).
  - Règles : la catégorie est une sous-famille de l'organisation (`category` « Choisissez une sous-famille. ») ; unités de l'organisation ; `purchase_factor` > 0 (« Le facteur de conversion doit être positif. ») ; `purchase_unit` vide ⇒ facteur 1 ; `shelf_life_days` sans péremption refusé (« La durée de conservation suppose une date de péremption. ») ; code en double (« Ce code existe déjà. »).
  - API (`OrganisationScopedViewSet`, `inventory.<action>_item`) : `/items/` ; filtres `category` (la famille inclut ses sous-familles), `technical_family`, `criticality`, `is_strategic`, `is_consumable`, `is_repairable`, `stock_policy`, `tracking`, `review_status`, `code` (exact), `search` (code, désignation) ; tri par code ; `ItemSerializer = {id, code, name, category, category_full_code, category_name, family_name, technical_family, stock_unit, stock_unit_code, purchase_unit, purchase_unit_code, purchase_factor, attributes, criticality, is_strategic, is_consumable, is_repairable, stock_policy, tracking, has_expiry, shelf_life_days, storage_conditions, reference_cost, review_status, review_reason, created_at, updated_at}` (`code` saisissable à la création seulement ; `review_*` en lecture seule) ; `/history/` ; `/export/` (Code, Désignation, Famille, Sous-famille, Unité de sortie, Unité d'achat, Facteur, Criticité, Stratégique, Consommable, Réparable, Gestion, Traçabilité, Coût de référence, Références).
  - Recherche Ctrl+K : fournisseur `items` (« Articles », `inventory.view_item`, champs `code`, `name`, lien `/items/<id>`, sous-libellé « <sous-famille> · <criticité> »). Cible de documents et commentaires : `inventory.item` (`site=None`).

- [ ] **Step 1: Écrire les tests** — `test_items.py` : un article sans code reçoit `MEC-ROU-00001` puis `MEC-ROU-00002` ; un code saisi `MEC-ROU-00003` est sauté par la numérotation ; la désignation vide est construite depuis le gabarit, une désignation saisie est gardée ; facteur ≤ 0 refusé ; durée de conservation sans péremption refusée ; un attribut numérique invalide → `attributes.d` ; changer de sous-famille garde le code et revalide les attributs ; une famille n'est pas acceptée comme catégorie. `test_items_api.py` : un magasinier « tous sites » crée un article (201, code attribué) ; un technicien lit, ne crée pas (403) ; un acheteur ne modifie pas l'article (403) ; filtre par famille incluant ses sous-familles ; filtre `is_strategic` ; export CSV (en-têtes) ; recherche Ctrl+K « roulement » sans accents ; un document se rattache à un article ; historique.

- [ ] **Step 2: Lancer les tests et les voir échouer** (`ImportError` sur `Item`).

- [ ] **Step 3: Écrire le modèle, les services, la vue ; migrations ; recherche, cible, vue enregistrée ; schéma.**

- [ ] **Step 4: Lancer les tests** — suite complète, `ruff`, `makemigrations --check`, `spectacular --fail-on-warn`.

---

### Task 3: Références, équivalences et recherche par référence

**Files:**
- Create: `backend/apps/inventory/references.py`, `backend/apps/inventory/models/references.py`, `backend/apps/inventory/services/references.py`, `backend/apps/inventory/api/references.py`, `backend/apps/inventory/migrations/0003_references.py`, `backend/apps/inventory/tests/test_references.py`
- Modify: `backend/apps/inventory/api/items.py` (actions), `backend/apps/inventory/apps.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `references.normalize(text) -> str` : majuscules, sans espaces, tirets, points, barres obliques ni underscores (`"6205-2RS"`, `"6205 2rs"`, `"62052RS"` → `"62052RS"`).
  - `ReferenceType` : `OEM` « Fabricant d'origine (OEM) », `MACHINE_BUILDER` « Constructeur de la machine », `SUPPLIER` « Fournisseur », `OTHER` « Autre ».
  - `ItemReference(BaseModel)` : `item` (FK, CASCADE, `related_name="references"`), `reference_type`, `company` (FK `core.Company`, nullable), `reference` (`CharField(100)`), `normalized` (calculé à l'enregistrement, indexé). Unicité `(item, reference_type, company, normalized)` (`nulls_distinct=False` ; `reference` « Cette référence existe déjà sur l'article. »). Audit.
  - `Interchangeability` : `TOTAL` « Totale », `PARTIAL` « Partielle ».
  - `ItemEquivalence(BaseModel)` : `item` (FK, `related_name="equivalences"`), `equivalent_item` (FK, `related_name="+"` : « peut remplacer `item` »), `interchangeability`, `two_way` (bool), `conditions` (`TextField`), `validated_by` (FK utilisateur, nullable). Unicité `(item, equivalent_item)`. Règles : pas d'équivalence à soi-même (`equivalent_item` « Un article ne peut pas être son propre équivalent. ») ; même organisation ; partielle ⇒ conditions (`conditions` « Précisez les limites de l'équivalence partielle. ») ; doublon, y compris l'équivalence inverse déjà déclarée à double sens (`equivalent_item` « Cette équivalence existe déjà. »). Audit.
  - `services.references` : `add_reference(item, *, reference_type, reference, company=None, user=None) -> ItemReference`, `update_reference(ref, *, user=None, **changes)`, `delete_reference(ref, *, user=None)` ; `add_equivalence(item, *, equivalent_item, interchangeability, two_way=False, conditions="", user=None) -> ItemEquivalence` (`validated_by = user`), `update_equivalence`, `delete_equivalence`. Le lot 4.2 appelle `add_reference` à l'import de la liste du constructeur.
  - `services.references.equivalents_of(item) -> list[tuple[Item, ItemEquivalence]]` : articles qui peuvent remplacer `item` (lignes `item=item`, et lignes `equivalent_item=item` à double sens).
  - `services.references.search(organisation, raw) -> list[dict]` : articles dont le code normalisé ou une référence normalisée est **égal** à `normalize(raw)` ; s'il n'y en a pas, ceux qui le **contiennent** (20 au plus) ; chaque résultat : `{item, matched: {reference_type, company_name, reference} | null (code interne), references, equivalents: [{item, interchangeability, two_way, conditions}]}`.
  - API : `/items/{item_pk}/references/` et `/items/{item_pk}/equivalences/` (liste sans pagination, création, modification, suppression ; références : `inventory.view_item` en lecture, `inventory.change_itemreference` en écriture sur tous les sites ; équivalences : `inventory.change_item`) ; `ItemReferenceSerializer = {id, reference_type, company, company_name, reference, normalized}` ; `ItemEquivalenceSerializer = {id, equivalent_item, equivalent_code, equivalent_name, interchangeability, two_way, conditions, validated_by_name}` ; `GET /items/by-reference/?ref=` (`inventory.view_item`) → `ReferenceSearchResultSerializer[]` ; l'`ItemSerializer` gagne `references` (lecture).
  - Recherche Ctrl+K : fournisseur `item_references` (« Références d'articles », `inventory.view_item`, champs `reference`, `normalized`, résultat = l'article : code, désignation, sous-libellé « <type> <référence> »).

- [ ] **Step 1: Écrire les tests** — normalisation ; « 6205 2rs » retrouve l'article qui porte la référence OEM « 6205-2RS » ; une référence constructeur « 0815-4471 » (Schuler) retrouve l'article et liste son équivalent total à double sens ; une équivalence à sens unique (B remplace A) : B figure parmi les équivalents de A, pas l'inverse ; partielle sans conditions refusée ; équivalent à soi-même refusé ; doublon (et inverse à double sens) refusé ; recherche partielle (« 6205 ») quand aucune référence n'est exacte ; un acheteur ajoute une référence fournisseur (201) mais ne crée pas d'équivalence (403) ; un technicien ne fait ni l'un ni l'autre ; Ctrl+K « 0815-4471 » renvoie l'article.

- [ ] **Step 2: Lancer les tests et les voir échouer.**
- [ ] **Step 3: Écrire normalisation, modèles, services, vues imbriquées et `by-reference` ; migration ; schéma.**
- [ ] **Step 4: Lancer les tests** — suite complète, contrôles.

---

### Task 4: Import des articles

**Files:**
- Create: `backend/apps/inventory/importers/{__init__,items}.py`, `backend/apps/inventory/tests/test_importer.py`
- Modify: `backend/apps/inventory/apps.py`

**Interfaces:**
- Produces: `ItemsImporter` (ressource `items`, « Articles », permission `inventory.add_item`) ; colonnes `family`* « Famille (code) », `subfamily`* « Sous-famille (code) », `code` « Code » (vide : numérotation), `name` « Désignation » (vide : gabarit), `stock_unit`* « Unité de sortie », `purchase_unit` « Unité d'achat », `purchase_factor` « Facteur », `criticality` « Criticité », `flags` « Type » (« stratégique, consommable, réparable », libellés séparés par des virgules), `stock_policy` « Gestion », `tracking` « Traçabilité », `reference_cost` « Coût de référence », `oem_reference` « Réf. OEM », `oem_maker` « Fabricant OEM », `builder_reference` « Réf. constructeur », `builder` « Constructeur », `attributes` « Attributs » (`code=valeur; …`). Un code existant met à jour l'article (cellule vide = valeur gardée) ; les références sont ajoutées si absentes. Aides de `apps.assets.importers.common` déplacées dans `apps.core.importers.helpers` (partagées), réimportées par `assets`.

- [ ] **Step 1: Écrire les tests** — deux lignes valides (codes attribués, désignation construite, références OEM et constructeur créées) ; sous-famille inconnue → erreur colonne « Sous-famille (code) » ; unité inconnue → « Unité de sortie » ; une ligne de mise à jour garde les valeurs des cellules vides ; l'import est proposé à un magasinier « tous sites », pas à un technicien.
- [ ] **Step 2: Les voir échouer. Step 3: Écrire l'importeur (et déplacer les aides). Step 4: Suite complète** (`pytest apps/assets/tests/test_importers.py` reste vert).

---

### Task 5: Frontend : familles d'articles

**Files:**
- Create: `frontend/src/features/item-categories/{api.ts,ItemCategoriesPage.tsx,ItemCategoryFormDialog.tsx,item-categories.test.tsx}`
- Modify: `frontend/src/features/asset-classes/AttributesEditor.tsx` (rendu générique : il reçoit les fonctions d'enregistrement et de suppression, et la colonne « Dans la désignation » en option), router, Sidebar (Administration « Familles d'articles », `inventory.change_itemcategory`), locales, `test/fixtures.ts` (permissions du catalogue), `features/audit/api.ts`

**Interfaces:**
- Produces: page `/administration/item-categories` : familles et sous-familles en arbre (famille › sous-familles, avec leur code complet) ; fiche : code complet, nom, famille technique, gabarit de désignation avec **aperçu** (saisie de valeurs d'exemple → `designation-preview`), attributs hérités (lecture) et propres (éditeur partagé avec les familles de machines, case « Dans la désignation »). `AttributesEditor` devient indépendant de l'API des machines (props `onSave`, `onDelete`, `withDesignation`) ; la page des familles de machines garde son rendu et ses tests.

- [ ] **Step 1: Tests** — créer une famille « MEC · Mécanique » (famille technique Mécanique) puis une sous-famille « ROU » sous elle (POST avec `parent`) ; ajouter un attribut « Diamètre intérieur (mm) » coché « Dans la désignation » (`in_designation: true`) ; l'aperçu du gabarit affiche la désignation renvoyée par l'API ; un technicien n'a pas l'entrée de menu. Les tests des familles de machines restent verts.
- [ ] **Step 2: Les voir échouer. Step 3: Écrire. Step 4: `npm run test`, `lint`, `typecheck`, `prettier --check`.**

---

### Task 6: Frontend : catalogue et création d'un article

**Files:**
- Create: `frontend/src/features/items/{api.ts,labels.tsx,ItemsPage.tsx,ItemCreateDialog.tsx,ItemPicker.tsx,items-list.test.tsx}`
- Modify: router (`/items`, `/items/$itemId` minimale), Sidebar (menu principal « Pièces », icône `Package`, `inventory.view_item`), locales, `test/server.ts`

**Interfaces:**
- Produces:
  - `/items` : colonnes Code, Désignation (lien), Famille › sous-famille, Unité, Criticité (badge : Vitale rouge, Importante ambre, Standard gris), Type (puces Stratégique / Consommable / Réparable), À revoir ; filtres recherche, famille (sous-familles incluses), criticité, type, gestion, « À revoir » ; vues enregistrées (`items`) ; export ; « Nouvel article » (`inventory.add_item` sur tous les sites).
  - `ItemCreateDialog` : famille puis sous-famille, attributs de la famille (champs partagés `features/assets/AttributeFields.tsx`), **désignation proposée** en direct (aperçu de l'API, modifiable ; « Reprendre la désignation proposée »), code (vide = automatique, aide « Vide : MEC-ROU-00043 »), unité de sortie, unité d'achat et facteur (« 1 boîte = 10 pce »), criticité, type, gestion, traçabilité, péremption et durée, coût de référence → navigation vers la fiche.
  - `ItemPicker` : champ de recherche (code, désignation, référence) qui propose les articles (`/items/?search=`, et `/items/by-reference/` dès que la saisie ressemble à une référence) ; renvoie l'article choisi. Réutilisé par les équivalences (tâche 7) et les nomenclatures (lot 4.2).
- [ ] **Step 1: Tests** — liste avec badges et puces ; filtres envoyés (`criticality`, `is_strategic`, `review_status`) ; création : la désignation proposée suit les attributs (« Roulement à billes 6205-2RS 25x52x15 »), POST avec `category`, `stock_unit`, `attributes`, `name` ; navigation vers la fiche ; un technicien n'a pas « Nouvel article » ; `ItemPicker` propose un article trouvé par référence.
- [ ] **Step 2–4** : échouer, écrire, contrôles.

---

### Task 7: Frontend : fiche article (références et équivalences)

**Files:**
- Create: `frontend/src/features/items/{ItemPage.tsx,ItemForm.tsx,ReferencesTab.tsx,EquivalencesTab.tsx,item-sheet.test.tsx}`
- Modify: router, locales, `features/audit/api.ts` (historique `items`)

**Interfaces:**
- Produces: `/items/$itemId` : en-tête (photo = dernier document « Photo », code, désignation, badges criticité et type, « À revoir » avec son motif) ; onglets **Général** (classification, unités et conversion, gestion, traçabilité, conditions de stockage, coût de référence ; lecture seule sans `inventory.change_item`) · **Caractéristiques** (attributs de la famille) · **Références et équivalences** (références par type avec le tiers ; ajout, modification, suppression avec `change_itemreference` ; équivalents : article (lien), totale/partielle, sens, conditions ; ajout par `ItemPicker`) · **Documents** (photo, plan, fiche technique) · **Commentaires** · **Historique**. Les onglets « Où utilisé » (4.2), « Stock », « Fournisseurs et prix » (2A) apparaîtront avec leurs lots.
- [ ] **Step 1: Tests** — en-tête ; enregistrement de l'onglet Général (PATCH) ; ajout d'une référence OEM avec son fabricant ; ajout d'une équivalence partielle : conditions exigées côté client ; un acheteur voit le bouton d'ajout de référence mais pas l'édition de l'article ; un technicien voit une fiche en lecture seule.
- [ ] **Step 2–4.**

---

### Task 8: Frontend : recherche par référence

**Files:**
- Create: `frontend/src/features/items/{ReferenceSearchPage.tsx,reference-search.test.tsx}`
- Modify: router (`/items/by-reference?ref=`), `ItemsPage.tsx` (champ « Rechercher une référence » en tête de la liste), locales

**Interfaces:**
- Produces: un champ unique accepte n'importe quelle référence ; chaque résultat montre l'article (code, désignation, criticité), la référence trouvée (type, tiers), ses autres références, puis ses **équivalents** (totale ou partielle, sens, conditions) ; mention « Prix comparés à la phase 2A (conditions d'achat) ». La référence cherchée est dans l'adresse (`?ref=`).
- [ ] **Step 1: Tests** — « 0815-4471 » affiche l'article Schuler, sa référence OEM SKF et l'équivalent FAG ; aucun résultat → message ; l'adresse garde la référence.
- [ ] **Step 2–4.**

---

### Task 9: Jeu de démonstration : 150 articles

**Files:**
- Create: `backend/apps/inventory/seed.py`, `backend/apps/inventory/tests/test_seed.py`
- Modify: `backend/apps/inventory/apps.py` (seeder enregistré avant `assets`)

**Interfaces:**
- Produces: `seed_items(org) -> str` (« 150 articles (7 familles, 21 sous-familles) »), idempotent ; contenu pinné :
  - **Familles** (code, famille technique) : `MEC` Mécanique (`ROU` Roulements, `COU` Courroies, `JOI` Joints, `ACC` Accouplements, `RED` Réducteurs), `ELE` Électrique (`MOT` Moteurs, `CON` Contacteurs, `FUS` Fusibles), `ELN` Électronique (`VAR` Variateurs, `API` Automates et cartes, `CAP` Capteurs), `PNE` Pneumatique (`VER` Vérins, `DIS` Distributeurs, `RAC` Raccords), `HYD` Hydraulique (`POM` Pompes, `FLT` Filtres, `FLE` Flexibles), `CSO` Consommable (`GRA` Graisses, `HUI` Huiles, `USU` Pièces d'usure de soudage), `OUT` Outillage (`OUT` Outillage).
  - **Gabarits** : roulements « Roulement à billes {ref} {d}x{D}x{B} » (attributs `ref`, `d`, `D`, `B`) ; courroies « Courroie trapézoïdale {profile} {length} » ; moteurs « Moteur asynchrone {power} kW {poles} pôles » ; les autres sans gabarit (nom + attributs `in_designation`).
  - **150 articles** répartis sur les sous-familles (≥ 3 chacune), unités `pce`, `L`, `kg`, `m` ; graisses achetées par boîte (`boîte`, facteur 12) ; criticités et types variés (au moins 15 vitaux, des stratégiques, des consommables, des réparables), coût de référence en TND ; dont **trois articles propres à l'ancienne presse PM-80** (réformée au lot 3), dont la désignation finit par « PM-80 » : « Accouplement à griffes PM-80 » (`MEC-ACC`), « Vérin de bridage Ø80 PM-80 » (`PNE-VER`), « Carte d'axe PM-80 » (`ELN-API`) ; le lot 4.2 s'en sert pour la règle 12.
  - **Références** : roulements 6200 à 6210 en versions SKF (OEM, -2RSH) et FAG (OEM, -2RSR) ; **le cas d'école** : `MEC-ROU` « Roulement à billes 6205-2RS 25x52x15 » porte la référence constructeur Schuler « 0815-4471 » et la référence OEM SKF « 6205-2RSH » ; l'article FAG « 6205-2RSR » en est l'équivalent total à double sens ; quelques équivalences partielles avec conditions (ex. joints) et à sens unique.
- [ ] **Step 1: Test** — 150 articles, 7 familles et 21 sous-familles ; second passage identique ; « 0815-4471 » trouvé par `search`, avec son équivalent FAG ; au moins 15 articles vitaux ; codes au format `XXX-XXX-00000`.
- [ ] **Step 2–4** ; puis `seed_demo` sur la pile (deux fois).

---

### Task 10: Documentation et vérification de bout en bout

**Files:** `docs/conception/00-synthese.md` (E28 ; tableau 5.2 : lots 4.1 et 4.2), `02-modele-de-donnees.md` § 12, `03-api.md` § 10, `README.md`, `CLAUDE.md`.

- [ ] **Step 1:** consigner E28 (les 6 points de la section « Écarts ») et mettre la conception à jour.
- [ ] **Step 2:** vérification complète (backend : `pytest`, `ruff`, `makemigrations --check`, `spectacular --fail-on-warn` ; frontend : `test`, `lint`, `typecheck`, `prettier --check`, `build`).
- [ ] **Step 3:** pile : `docker compose up -d --build`, `migrate`, `seed_demo` ; script par le proxy Vite : familles et sous-familles, création d'un article (code et désignation attribués), recherche « 6205 2rs » et « 0815-4471 », équivalents, import de 2 articles dont un faux, export, droits de l'acheteur et du technicien ; objets d'essai supprimés ensuite.

## Contrôles manuels (navigateur, `admin@demo.gmao` / `Demo-2026!`)

1. Pièces : filtrer « Vitale », ouvrir le roulement 6205-2RS, voir ses références et son équivalent FAG.
2. Rechercher la référence « 0815-4471 » : le roulement « Schuler » apparaît avec son équivalent standard.
3. Nouvel article dans Mécanique › Roulements : saisir 6206-2RS, 30, 62, 16 → la désignation se construit, le code est attribué.
4. Administration › Familles d'articles : modifier un gabarit et vérifier l'aperçu.
5. Se connecter en `acheteur@demo.gmao` : ajouter une référence fournisseur à un article ; l'onglet Général reste en lecture seule.
