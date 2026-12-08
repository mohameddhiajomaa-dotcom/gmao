# Lot 19.1 « Plan d'usine » — plan d'exécution

Conception : `docs/superpowers/specs/2026-11-20-lot19-plan-usine-livraison-2b-design.md` (choix 1 à 10).
Écart : E72. Exécution native, TDD, tests à chaque tâche ; pas de commit (pas de dépôt Git).
Registre : `.superpowers/sdd/2026-11-20-phase2b-lot19-1-plan-usine/progress.md`.

Commandes : `docker compose run --rm -e RUN_MIGRATIONS=0 backend <commande>` ; frontend en local
(`npm run test`, `npm run typecheck`, `npm run lint`).

## Tâche 1 — Modèles, migrations, droits

- `apps/locations/models.py` : `FloorPlan`, `PlanZone`, `SafetyPoint` (+ choix `PlanStatus`,
  `ZoneType`, `AtexZone`, `SafetyPointType`, `EnergyType`). `PlanZone` et `SafetyPoint` :
  `default_permissions = ()` (droits du plan).
- `apps/assets/models/positions.py` : `AssetPosition` ; `Asset.isolation_points` (M2M).
- `apps/inventory/models/stock.py` : `Warehouse.floor_plan`, `x_m`, `y_m`.
- `apps/core/system_roles.py` : `LOCATION_READ` + `locations.view_floorplan` ;
  `LOCATION_ALL` + `add/change/delete_floorplan`.
- Migrations : locations 0002, assets, inventory.
- Tests : contraintes (un plan vivant par emplacement, une position ouverte par machine).

## Tâche 2 — Import et calibrage

- `apps/locations/services/floor_plans.py` (le module `services.py` devient un paquet ou un module
  voisin `floor_plans.py`) : `create_floor_plan(location, name, upload, user)`, `new_version`,
  `calibrate(plan, p1, p2, distance_m)`, `check_svg(content)`, `image_size(...)`.
- Formats : PNG, JPG, WebP (Pillow pour les dimensions), SVG contrôlé, PDF → tâche
  `locations.convert_floor_plan` (pypdfium2, première page, 150 dpi).
- Documents rattachés au plan (`DocumentKind.FLOOR_PLAN`) ; `apps/core/targets` : cible
  `locations.floorplan`.
- Tests : chaque format, SVG refusé (script, `onload`, `foreignObject`, lien externe), PDF converti,
  calibrage (échelle, distance nulle ou points confondus refusés), nouvelle version (positions
  gardées, calibrage gardé si mêmes dimensions).

## Tâche 3 — Positions (règle 6), zones, points, magasins

- `apps/assets/services/positions.py` : `place(asset, plan, x_m, y_m, rotation_deg, width_m,
  depth_m, reason, user)`, `remove(asset, user)`, `close_if_left(asset)` appelé par `move_asset`.
  Contrôles : machine seulement, non réformée, plan prêt et calibré, même site, emplacement de la
  machine sous celui du plan, coordonnées dans l'image.
- `apps/locations/services/floor_plans.py` : `save_zone`, `save_safety_point` (dans l'image,
  polygone de 3 points au moins, ATEX seulement pour une zone ATEX, emplacement du même site).
- Magasin : `place_warehouse(warehouse, plan, x_m, y_m)`.
- Tests : historisation, fermeture automatique au changement de bâtiment, refus.

## Tâche 4 — API

- `apps/locations/api/floor_plans.py` : `FloorPlanViewSet` (CRUD, `image`, `calibrate`,
  `new-version`, `layers`, `live`), `PlanZoneViewSet`, `SafetyPointViewSet`.
- `apps/assets/api/positions.py` : actions `position` (GET/PUT/DELETE), `positions`, `plan-summary`
  sur `AssetViewSet` (mixin).
- `apps/inventory/api` : `position` (PUT) sur les magasins.
- `config/api_v1.py` : routes. Schéma OpenAPI régénéré, types du frontend régénérés.
- Tests API : droits (lecteur, éditeur, autre site → 404), `live`, `layers`.

## Tâche 5 — Jeu de démonstration

- `apps/locations/seed_floor_plans.py` : trois images dessinées (Pillow), plans calibrés, zones,
  points, machines placées par zone, magasins, déplacements historisés ; idempotent ; enregistré
  après les machines et les magasins.
- Test du jeu (×2 idempotent).

## Tâche 6 — Frontend : dépendances, API, géométrie

- `leaflet` 1.9.4, `react-leaflet` 5.0.0, `@types/leaflet`.
- `src/features/floor-plans/api.ts` (hooks), `geometry.ts` (mètres ↔ Leaflet, calibrage, rectangle
  tourné) + tests.

## Tâche 7 — Écran de consultation

- `FloorPlansPage.tsx` (`/floor-plans`, `/floor-plans/$planId`), `PlanMap.tsx` (Leaflet CRS.Simple,
  image, marqueurs colorés, badges, zones, points, magasins), `PlanToolbar` (calques, filtres,
  « Où est… »), `MachineSummaryPanel`. Rafraîchissement toutes les 30 s.
- Tests (Leaflet doublé) : liste, filtres, recherche, fiche résumée, `?asset=`.

## Tâche 8 — Mode édition

- Création d'un plan, nouvelle version, calibrage (deux clics + distance), placement des machines
  (liste des non placées, clic), déplacement (glisser ou x/y), rotation et emprise, retrait ; zones
  (dessin point par point, attributs) ; points de sécurité (machines consignées) ; magasins.
- Tests des actions par formulaires.

## Tâche 9 — Liens et intégration

- Barre latérale « Plan d'usine » ; fiche machine : bouton « Voir sur le plan », frise des positions
  dans l'onglet Localisation ; OT : « Voir sur le plan » et points de consignation dans l'onglet
  Sécurité ; i18n FR/EN.

## Tâche 10 — Documentation

- E72 dans `docs/conception/00-synthese.md` ; 04-écrans § 3.2 « Livré » ; README ; CLAUDE.md.
