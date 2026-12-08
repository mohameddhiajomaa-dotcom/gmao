# Lot 19 — Plan d'usine interactif et livraison de la phase 2B — conception

Date : 2026-11-20. Lancé par « continuer » après le lot 18 (dernier lot de la phase 2B, conception § 5.4).
Règle de travail : tout développer puis faire le bilan (mémoire « développer tout puis revenir ») ;
les points ouverts sont tranchés ci-dessous (« mes choix ») et restent à vérifier.

Sources : SPEC 4.3 (plan d'usine), règle 6, SPEC 14 (accueil) ; conception D22, 02-modèle (FloorPlan,
PlanZone, SafetyPoint, AssetPosition, Warehouse.floor_plan), 03-api § emplacements, 04-écrans § 3.2.

## 1. Périmètre

Deux plans :

- **19.1 « Plan d'usine »** : plans des bâtiments et niveaux (import, calibrage, versions), positions
  des machines historisées (règle 6), zones, points de sécurité et de consignation, magasins placés ;
  écran Plan d'usine (consultation en direct, calques et filtres, « Où est la machine X ? », fiche
  résumée) et mode édition ; accès depuis la fiche machine et depuis l'OT ; jeu de démonstration.
- **19.2 « Widgets 2B et livraison »** : widgets d'accueil de la phase 2B encore absents, modèles
  par rôle, contrôle du jeu de démonstration, README de fin de phase 2B.

Hors périmètre (conception) : carte de chaleur des pannes et des coûts par zone (phase 3, API
`heatmap`), carte géographique multi-sites (phase 3), score de santé (phase 4, affiché « — »).

## 2. Mes choix (à vérifier)

1. **Site recopié sur le plan.** `FloorPlan.site` (copie du site de l'emplacement) : le plan suit le
   cloisonnement par site comme toutes les ressources (règle 18). Un plan actif par emplacement
   (bâtiment ou niveau) ; l'emplacement doit être de type bâtiment ou niveau.
2. **Formats.** PNG, JPG et WebP affichés tels quels ; **SVG** accepté s'il ne contient ni script,
   ni gestionnaire d'événement (`on…=`), ni `foreignObject`, ni lien externe (`javascript:`,
   `http…` dans `href`) — sinon refus ; il est servi avec une politique de sécurité qui interdit
   tout script. **PDF** : la première page est convertie en PNG (150 dpi) par la tâche Celery
   `locations.convert_floor_plan` (bibliothèque pypdfium2, licence Apache/BSD, ajoutée au backend) ;
   le plan reste « En conversion » jusque-là, puis « Prêt » ou « Échec ».
3. **Calibrage obligatoire avant le placement.** Deux points cliqués sur l'image et leur distance
   réelle → mètres par pixel. Toutes les coordonnées (machines, zones, points, magasins) sont en
   mètres depuis le coin haut-gauche de l'image. Sans calibrage, le plan s'affiche mais rien ne se
   place (bandeau « Calibrer le plan »). Recalibrer ou passer à une nouvelle version garde les
   positions en mètres (D22).
4. **Placement par sélection puis clic** au lieu du glisser-déposer depuis la liste latérale : on
   choisit une machine non placée dans la liste, puis on clique sur le plan ; un marqueur placé se
   déplace en le faisant glisser ou en saisissant x, y. Rotation et emprise (largeur × profondeur en
   mètres, rectangle tourné avec la machine) dans le panneau de la machine. Plus simple, utilisable
   au clavier pour la saisie, comme E27. Pas de bibliothèque de dessin (Leaflet-Geoman) : zones
   dessinées point par point (clic), « Terminer », « Annuler le dernier point » ; une zone se
   modifie par ses attributs ou se redessine.
5. **Règle 6 sur le plan.** Chaque placement ou déplacement ferme la position actuelle (`valid_to`)
   et en crée une nouvelle (`moved_by`, motif facultatif) ; « Retirer du plan » ferme la position.
   Une machine ne se place que sur le plan de son bâtiment ou de son niveau (emplacement de la
   machine sous celui du plan) ; si la machine change d'emplacement hors de ce bâtiment ou niveau,
   sa position est fermée automatiquement. L'onglet Localisation de la fiche montre la frise des
   positions sur le plan sous celle des déplacements.
6. **Statuts en direct** : couleurs de SPEC 4.3 (vert en service, rouge en panne, orange en
   maintenance, gris à l'arrêt), badge du nombre d'OT ouverts, contour rouge si un OT est en retard ;
   rafraîchis toutes les 30 s (`/floor-plans/{id}/live/`). Les filtres famille, criticité, statut et
   « OT en retard » s'appliquent dans l'écran sur la réponse (quelques dizaines de machines par
   plan) ; l'API accepte aussi les paramètres de 03-api.
7. **Points de sécurité** (corrigé à l'exécution, E72 (5) : le lien se fait depuis les points de consignation de la fiche sécurité, pas par une liste de machines sur le point) : types de 02-modèle (sectionneur, vanne, armoire électrique, extincteur,
   douche de sécurité, secours, point de rassemblement, autre) et énergie ; un sectionneur ou une
   vanne se rattache aux machines qu'il consigne (lien plusieurs-à-plusieurs). La fiche résumée de
   la machine et l'onglet « Sécurité » de l'OT (consignation) listent ces points avec un lien vers
   le plan. Les étapes LOTO restent saisies comme avant (pas de lien obligatoire étape → point).
8. **Droits** : lecture `locations.view_floorplan` (avec la lecture des emplacements, donc pour
   tous les rôles qui voient les emplacements) ; édition (plan, calibrage, versions, zones, points,
   positions des machines et des magasins) `locations.change_floorplan` (administrateur, responsable
   maintenance, méthodes : ceux qui gèrent les emplacements).
9. **Écran** : entrée « Plan d'usine » (`/floor-plans`) dans la section principale ; choix du site
   puis du plan (bâtiment ou niveau) ; `/floor-plans/{id}?asset=…` centre et met en surbrillance une
   machine (« Voir sur le plan » depuis la fiche machine et l'OT). Sur téléphone, le panneau de la
   fiche résumée passe sous le plan.
10. **Jeu de démonstration** : trois plans dessinés par le jeu (Pillow), un par bâtiment (rez-de-
    chaussée de BAT-A, BAT-B, BAT-C), calibrés (0,05 m par pixel), zones reprenant l'arbre
    (ateliers, lignes, une zone ATEX 2 en peinture, une zone dangereuse aux presses), machines
    placées dans leur zone, sectionneurs rattachés aux machines, extincteurs, douche, secours,
    point de rassemblement, magasins placés ; quelques déplacements historisés.

### Widgets de la phase 2B (19.2)

11. Nouveaux widgets, au format commun des widgets :
    - **Modifications de paramètres à approuver** (`parameter_approvals`, responsable : demandes
      en attente sur les paramètres critiques — « approbations … paramètres critiques » de 04 § 3.1) ;
    - **Paramètres hors tolérance** (`parameter_alerts`, « alertes ouvertes » : relevés hors
      tolérance des 7 derniers jours, le plus récent par paramètre) ;
    - **Affectations à réaffecter** (`assignments_to_reassign`, méthodes, chef d'équipe) ;
    - **Charge de la semaine** (`week_load`, méthodes : heures planifiées, capacité, taux et
      personnes au-delà de 75 %, mêmes seuils que le Planning) ;
    - **Besoins de formation** (`training_needs`, RH, responsable : personnes sous le niveau cible
      de leur fonction, par compétence).
    Ajoutés aux modèles par rôle ; une disposition déjà enregistrée garde ses choix et reçoit
    les nouveaux widgets de son rôle, visibles (comportement existant du lot 12.2).
12. **Livraison** : jeu de démonstration complet de la phase 2B vérifié (volumes de SPEC 17),
    README « Phase 2B » (récapitulatif par lot, parcours par rôle, ce qui reste), CLAUDE.md et
    synthèse (E72, E73).

## 3. Modèle de données

App `locations` :

- `FloorPlan` : `site`, `location` (bâtiment ou niveau), `name`, `version`, `status` (READY,
  CONVERTING, FAILED), `image_document` (affiché), `source_document` (fichier d'origine), `width_px`,
  `height_px`, `meters_per_pixel`, `calibration` (`{p1:[x,y], p2:[x,y], distance_m}` en pixels),
  `is_active`, suppression logique. Unicité : un plan vivant par emplacement.
- `PlanZone` : `floor_plan`, `location` (facultatif, même site), `name`, `zone_type` (WORKSHOP, LINE,
  DANGER, ATEX, STORAGE, OTHER), `atex_zone` (0, 1, 2, 20, 21, 22 ; ATEX seulement), `polygon`
  (liste de `[x_m, y_m]`, 3 points au moins), `color`.
- `SafetyPoint` : `floor_plan`, `code` (unique par plan), `label`, `point_type`, `energy_type`
  (facultatif), `x_m`, `y_m`, suppression logique.

App `assets` :

- `AssetPosition` : `asset` (machine), `floor_plan`, `x_m`, `y_m`, `rotation_deg` (0 à 359),
  `width_m`, `depth_m` (emprise facultative), `valid_from`, `valid_to`, `moved_by`, `reason`.
  Unicité partielle : une position ouverte par machine. (Écart à 02-modèle : emprise en rectangle
  largeur × profondeur au lieu d'un polygone libre — choix 4.)
- ~~`Asset.isolation_points`~~ (remplacé à l'exécution) : `MachineIsolationPoint.safety_point` et `LotoStep.safety_point` (app `work`).

App `inventory` : `Warehouse.floor_plan`, `x_m`, `y_m` (facultatifs).

## 4. API

| Méthode | Chemin | Rôle |
|---|---|---|
| CRUD | `/floor-plans/` | Liste filtrable (`site`, `location`), création multipart (`location`, `name`, `file`), modification du nom, suppression logique. |
| GET | `/floor-plans/{id}/image/` | Image affichée (SVG avec politique de sécurité stricte). |
| POST | `/floor-plans/{id}/calibrate/` | `{p1, p2, distance_m}`. |
| POST | `/floor-plans/{id}/new-version/` | Nouvelle image (multipart) ; positions conservées ; calibrage conservé si les dimensions sont identiques, sinon à refaire. |
| GET | `/floor-plans/{id}/layers/` | Machines placées, zones, points, magasins, et machines du bâtiment non placées. |
| GET | `/floor-plans/{id}/live/` | Statut, OT ouverts, OT en retard, famille, criticité par machine placée. |
| CRUD | `/plan-zones/`, `/safety-points/` | Filtre `floor_plan` ; points : `assets` (machines consignées). |
| GET, PUT, DELETE | `/assets/{id}/position/` | Position actuelle ; placer ou déplacer (historisé) ; retirer du plan. |
| GET | `/assets/{id}/positions/` | Frise des positions. |
| GET | `/assets/{id}/plan-summary/` | Fiche résumée : statut, OT en cours, prochaine PM, points de consignation. |
| PUT | `/warehouses/{id}/position/` | Placer un magasin (`floor_plan`, `x_m`, `y_m` ; vide = retirer). |

## 5. Écrans

```text
┌ Plan d'usine ───────────────────────────────────────────────────────────────────────┐
│ Site [SFX ▾]  Plan [BAT-A · Rez-de-chaussée ▾]   Où est… [PR-4____]   [Modifier]    │
│ Calques ☑ Machines ☑ Zones ☑ Sécurité ☑ Magasins   Filtres: Statut▾ Famille▾ …      │
├───────────────────────────────────────────────────────────────┬─────────────────────┤
│  (plan, zoom, déplacement ; icônes colorées, badge OT)        │ PR-400 Presse 400 t │
│                                                               │ ● En panne          │
│                                                               │ OT en cours …       │
│                                                               │ Prochaine PM 12/12  │
│                                                               │ Consignation Q12    │
│                                                               │ [Ouvrir la fiche]   │
└───────────────────────────────────────────────────────────────┴─────────────────────┘
Édition : [Calibrer] [Nouvelle version] [Placer] [Dessiner une zone] [Point de sécurité]
          [Placer un magasin]  · liste « Machines non placées » · panneau de l'élément choisi
```

## 6. Tests

Backend : modèles et services (calibrage, versions, contrôles SVG, conversion PDF avec un PDF
généré, règle 6 et fermeture automatique, droits et cloisonnement), API, jeu. Frontend : page
(liste des plans, calques, filtres, recherche, fiche résumée, mode édition par actions), conversions
de coordonnées en fonctions pures ; Leaflet remplacé dans les tests par un double léger.
