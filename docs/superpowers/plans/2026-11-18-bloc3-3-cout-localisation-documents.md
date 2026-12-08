# Bloc 3.3 « Centre de coût, localisation, documents, recherche rapide » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (exécution native, choix de l'utilisateur). Étapes en cases à cocher.

**Goal:** finir la fiche machine : centre de coût de la machine repris par ses OT pour l'imputation, chemin de localisation lisible avec voisins et frise des déplacements, documents regroupés avec un bouton « Ajouter un document », recherche rapide pour passer à une autre machine.

**Architecture:** `Asset.cost_center` (machines seulement, centre du site) ; `WorkOrder.cost_center` recopié à la création depuis `machine_of(asset)` (comme la sécurité en 3.1) et utilisé par défaut à la sortie d'une pièce de l'OT. Le reste est de l'écran : en-tête et onglet Localisation (voisins via `GET /assets/tree/?location=`), `DocumentsPanel` avec des groupes optionnels, `AssetPicker` filtrable par nature.

**Tech Stack:** Django 5/DRF, pytest ; React/TS, TanStack Query/Router, Vitest + MSW.

**Spec:** `docs/superpowers/specs/2026-11-17-bloc3-fiche-machine-design.md` (points 2 à 5 de « Validé »).

## Global Constraints

- Interface en français avec i18n FR/EN ; code en anglais ; aucun commit Git.
- Commandes backend : `docker compose run --rm -e RUN_MIGRATIONS=0 backend <commande>` ; schéma `spectacular --validate --fail-on-warn` ; `npm run api:types`.
- Ne jamais modifier le code pendant qu'une suite de tests tourne.
- Le plan d'usine reste au lot 19.

## Review Focus

1. Centre de coût d'un autre site, ou posé sur un composant → refus 400 (et pas d'erreur 500).
2. Sortie d'une pièce d'un OT sans centre de coût (OT sur emplacement, machine sans centre) → comportement actuel inchangé (OT + machine).
3. Centre de coût passé explicitement à la sortie → il l'emporte sur celui de l'OT.
4. Machine non installée → pas de voisins, chemin « Non installée », aucune requête `tree` sans emplacement.
5. Panneau de documents des autres objets (OT, articles, fournisseurs) → inchangé (formulaire en bas, pas de groupes).

---

### Task 1: Centre de coût de la machine et de ses OT (backend)

**Files:**
- Modify: `backend/apps/assets/models/assets.py`, `backend/apps/assets/services/assets.py` (`EDITABLE_FIELDS`, `_validate`), `backend/apps/assets/api/assets.py` (champs `cost_center`, `cost_center_code`, `cost_center_name`, queryset)
- Modify: `backend/apps/work/models/orders.py`, `backend/apps/work/services/orders.py` (`create_work_order`), `backend/apps/work/services/parts_stock.py` (`issue_part`), `backend/apps/inventory/api/stock.py` (`_imputation`), `backend/apps/work/api/orders.py` (lecture `cost_center`, `cost_center_code`)
- Create: migrations `assets/0011_bloc3_cost_center.py`, `work/0020_bloc3_cost_center.py`
- Create: `backend/apps/assets/seed_cost_centers.py` (drapeau `demo_machine_cost_centers`), enregistré après `seed_opportunity`
- Test: `backend/apps/work/tests/test_machine_cost_center.py`

**Interfaces:**
- Produces: `Asset.cost_center` (FK `core.CostCenter`, null, `SET_NULL`, related `assets`) ; `WorkOrder.cost_center` (FK, null, `SET_NULL`, related `work_orders`) ; champs API asset `cost_center` (écriture), `cost_center_code`, `cost_center_name` ; OT `cost_center`, `cost_center_code` (lecture).

- [ ] Tests (RED) :
  - `test_a_machine_takes_a_cost_center_of_its_site` : `update_asset(machine, cost_center=cc)` ; un centre d'un autre site → `ValidationError` sur `cost_center` ; sur un composant → `ValidationError` « Le centre de coût se choisit sur la machine. ».
  - `test_a_work_order_copies_the_machine_cost_center` : OT créé sur un composant de la machine → `wo.cost_center == cc` ; changer ensuite la machine ne change pas l'OT.
  - `test_a_part_issue_is_imputed_to_the_work_order_cost_center` : `issue_part` sans centre → mouvement `cost_center == cc`, `work_order` et `asset` gardés ; avec un centre explicite → ce centre.
  - `test_an_order_without_cost_center_keeps_rule_7` : machine sans centre → mouvement `cost_center is None`, imputé OT + machine.
  - `test_the_asset_api_reads_and_writes_the_cost_center` : PATCH `{cost_center, version}` → 200, `cost_center_code == "CC-PROD"` ; centre d'un autre site → 400.
- [ ] Implémentation ; message de site : « Le centre de coût doit être sur le site de la machine. ».
- [ ] Jeu : centre `CC-UTIL` pour les machines dont la famille ou le nom contient « compress », « chaudière », « four » ou « groupe froid », sinon `CC-PROD` ; recopie sur les OT existants de ces machines (une mise à jour par centre). Résumé « centres de coût : N machines, M OT ».
- [ ] Vert : tests ciblés, `makemigrations --check`, schéma.

### Task 2: Fiche machine — en-tête, centre de coût, recherche rapide (frontend)

**Files:**
- Modify: `frontend/src/features/assets/AssetPage.tsx`, `AssetForm.tsx`, `AssetPicker.tsx` (prop `nodeType?: "MACHINE"`), `frontend/src/features/work-orders/WorkOrderHeader.tsx` (centre de coût affiché), locales
- Test: `frontend/src/features/assets/asset-sheet-3-3.test.tsx`

- [ ] Tests (RED) :
  - le chemin d'en-tête affiche les **noms** (« Usine de Sfax › Bâtiment A › Ligne E1 »), chaque nom est un lien, le code en infobulle ;
  - champ « Centre de coût » (section Gestion, machines seulement) proposant les centres du site ; enregistrement envoie `cost_center` ;
  - champ « Aller à une machine » en tête : choisir une option navigue vers `/assets/<id>` ; la recherche envoie `node_type=MACHINE`.
- [ ] Implémentation ; textes FR « Centre de coût », « Aller à une machine » / EN « Cost center », « Go to a machine ».

### Task 3: Onglet Localisation — voisins et frise

**Files:**
- Modify: `frontend/src/features/assets/LocationTab.tsx`, `api.ts` (`useNeighbours(locationId)` sur `GET /assets/tree/?location=`), locales
- Test: `frontend/src/features/assets/location-tab.test.tsx`

- [ ] Tests (RED) : chemin en noms cliquables (lien `/locations?location=`) ; « Machines voisines » liste les autres machines de l'emplacement (liens), sans la machine elle-même ; machine non installée → pas de section ni de requête ; déplacements en frise (`<ol>`, plus récent en haut : date, de → vers en noms, auteur, motif) ; bouton « Déplacer » en tête de l'onglet pour qui peut modifier.
- [ ] Implémentation (frise sur le modèle de `MountingHistoryTab`).

### Task 4: Documents regroupés et « Ajouter un document »

**Files:**
- Modify: `frontend/src/features/attachments/DocumentsPanel.tsx` (prop `groups?: DocumentGroup[]`), `AssetPage.tsx` (groupes machine), locales
- Test: `frontend/src/features/attachments/documents-groups.test.tsx`

**Interfaces:** `type DocumentGroup = { key: string; kinds: string[] }` ; libellé `documents.groups.<key>` ; groupes machine : `technical` (MANUAL, DATASHEET, DRAWING, ELECTRICAL_DIAGRAM, PNEUMATIC_DIAGRAM, HYDRAULIC_DIAGRAM, CATALOGUE, PHOTO, NAMEPLATE), `safety` (RISK_ASSESSMENT, CE_CERTIFICATE, CERTIFICATE), `plc` (PLC_BACKUP), `other` (le reste).

- [ ] Tests (RED) : avec groupes → une section titrée par groupe non vide (« Technique », « Sécurité », « Automate », « Autres ») ; bouton « Ajouter un document » en haut (droit de modifier) ouvrant une fenêtre (type, titre, fichier) ; le type proposé par défaut est celui du groupe d'où l'on clique « Ajouter » (bouton par section) ; sans groupes → rendu actuel inchangé.
- [ ] Implémentation.

### Task 5: Vérification, docs, registre

- [ ] Backend complet (ruff, format, makemigrations --check, schéma, pytest), frontend (lint, prettier, tsc, vitest).
- [ ] Jeu ×2 (idempotent) ; e2e : centre sur PR-400, OT créé → centre repris, sortie de pièce imputée.
- [ ] Écart **E59** dans `00-synthese.md`, README, CLAUDE.md, registre.
