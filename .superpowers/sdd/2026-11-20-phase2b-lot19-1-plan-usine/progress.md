# SDD ledger — plan: docs/superpowers/plans/2026-11-20-phase2b-lot19-1-plan-usine.md
Spec: docs/superpowers/specs/2026-11-20-lot19-plan-usine-livraison-2b-design.md
Execution: native (pas de dépôt Git : pas de commit, scripts task-start/task-done inutilisables)
Pre-flight: T3 consomme les modèles de T1 et les services de T2 ; T4 expose T2/T3 ; T7-T9 consomment l API de T4 — un seul exécutant, pas de conflit.
Task 1: Ruling: dépendance pypdfium2 5.15.2 (Apache/BSD) ajoutée par uv, images backend, worker et beat reconstruites — coût : un paquet binaire de plus.
Task 1: Ruling: FloorPlan reçoit `status_message` (motif d'échec de conversion) en plus de 02-modèle — coût : nul.
Task 1: complete (migrations locations 0002, assets 0013, inventory 0013 ; droits view/add/change/delete_floorplan dans LOCATION_READ/ALL)
Task 2: Ruling: services du plan dans `apps/locations/floor_plans.py` (module voisin de `services.py`, pas de paquet) ; `documents.attach(validated=…)` pour un SVG contrôlé ou une image produite par le serveur — coût : nul.
Task 2: Ruling: SVG refusé aussi s'il déclare un DOCTYPE ou une ENTITY (XXE, bombe d'entités) — coût : un SVG exporté avec DOCTYPE doit être réexporté.
Task 2: complete (tests: pytest apps/locations/tests/test_floor_plans.py → 25 passed)
Task 3: Ruling: verrou `select_for_update(of=("self",))` sur la machine (jointure externe vers l'emplacement) — coût : nul.
Task 3: complete (tests: pytest test_positions.py test_floor_plans.py test_status_moves.py → 46 passed)
Task 4: Ruling: l'API du plan (plans, zones, points, calques, état en direct, positions) vit dans `apps/assets/api/floor_plans.py` : calques et état en direct combinent plan, machines et OT ; les modèles restent dans `locations` (D22) — coût : nul.
Task 4: Ruling (corrige la conception, choix 7) : pas de lien plusieurs-à-plusieurs machine ↔ point ; le point de consignation de la fiche sécurité (bloc 3.1, `MachineIsolationPoint`) reçoit `safety_point` (sectionneur ou vanne d'un plan du site), recopié dans les étapes LOTO de l'OT (`LotoStep.safety_point`) ; le point du plan liste les machines qui y sont reliées (lecture) — évite deux listes de consignation — coût : le lien se fait depuis l'onglet Sécurité de la machine, pas depuis le plan.
Task 4: Ruling: énergies du point de sécurité alignées sur celles de la consignation (ELECTRICAL…OTHER, sans CHEMICAL de 02-modèle) — coût : pas d'énergie chimique.
Task 4: Ruling: filtres de `live` appliqués côté serveur et repris dans l'écran — coût : nul.
Task 4: complete (migrations locations 0002, assets 0013, inventory 0013, work 0022 ; tests: test_floor_plans_api 11, test_positions, test_floor_plans, test_machine_safety → 54 passed ; spectacular --validate sans avertissement)
Task 5: Ruling: jeu dans `apps/assets/seed_floor_plans.py` (touche machines, magasins et fiches sécurité), inscrit après les centres de coût ; positions créées directement (implantation initiale datée de 400 jours) ; trois déplacements historisés (PM-160, RS-07, CV-11) ; points de consignation des six fiches sécurité reliés aux points du plan, et étapes LOTO des OT ouverts — coût : nul.
Task 5: complete (tests: pytest test_seed_floor_plans.py → 1 passed, jeu ×2 idempotent ; base de développement : 3 plans, 59 machines placées)
Task 6: Ruling: leaflet 1.9.4, react-leaflet 5.0.0, @types/leaflet 1.9.20 (versions exactes) ; installés aussi dans le volume node_modules du conteneur frontend — coût : trois paquets de plus.
Task 6: complete (tests: vitest geometry.test.ts → 6 passed)
Task 7: Ruling: dans les tests, Leaflet est remplacé par un double (machines, clics sur le plan) ; un test de fumée monte le vrai PlanMap dans jsdom — coût : le rendu fin (zoom, glisser) n'est vérifié qu'à l'écran.
Task 7: Ruling: « Voir sur le plan » sans plan dans l'adresse : la page lit la position actuelle de la machine (`GET /assets/{id}/position/`) pour ouvrir son plan et son site — coût : une requête de plus.
Task 7: Ruling: recentrage « Où est… » au zoom du plan entier + 1, dépendant des coordonnées seulement (le rafraîchissement de 30 s ne recentre pas) — corrigé après capture réelle — coût : nul.
Task 8: Ruling: panneau d'édition : colonnes en `min-w-0` (débordement des champs vu sur la capture réelle) — coût : nul.
Task 8: complete (tests: vitest floor-plans → 9 passed ; capture réelle Playwright/Chrome : plan A, badges d'OT, zone dangereuse, fiche résumée, recherche PR-630, mode édition)
Task 9: Ruling: liens ajoutés : fiche machine › Localisation (« Voir sur le plan », frise des positions), Sécurité de la machine (« Point sur le plan » par point de consignation, code cliquable), OT (en-tête « Voir sur le plan », code du point sur chaque étape LOTO) — coût : nul.
Task 9: complete (tests: vitest complet 116 fichiers → 546 passed ; location-tab 4 passed)
Task 10: complete (documentation avec 19.2 : E72, 04-écrans § 3.2, README, CLAUDE.md)
Final review: self-review (pas de sous-agent : l'utilisateur n'en a pas demandé).
Final: fixed filtre `?status=` de `/live/` qui aurait pu filtrer le plan lui-même — déjà neutralisé (`filterset_fields=[]` sur l'action), test test_live_status_filter_is_about_machines_not_the_plan ajouté (vert).
Final: fixed 3 tests du tableau de bord (modèle du responsable : + 3 widgets 2B) après la suite complète.
Final: minor (deferred): pas de carte de chaleur des pannes et des coûts par zone (phase 3, API heatmap) ni de carte multi-sites.
Final: minor (deferred): une zone ne se modifie que par ses attributs ; sa forme se redessine (pas d'édition des sommets).
Final: minor (deferred): le glisser-déposer et le zoom réels (Leaflet) ne sont pas couverts par les tests (jsdom) ; vérifiés par capture Playwright dans l'application.
Final: minor (deferred): un SVG exporté avec un DOCTYPE est refusé (à réexporter sans, ou en PNG).
Final: minor (deferred): sur le plan d'un bâtiment, « Machines non placées » liste aussi celles d'un niveau qui a son propre plan.
Final: minor (deferred): l'image du plan A de la base de développement garde l'ancienne étiquette du TGBT (le jeu corrigé ne redessine pas un plan existant).
Final verification (2026-11-20) : backend ruff, format, makemigrations --check, spectacular --validate (schéma identique) OK ; pytest complet 1682 passed + 3 corrigés et 1 ajouté → analytics + plan + widgets 143 passed ; frontend tsc, eslint (1 avertissement ancien, MovementsTab), prettier, build (page Plan d'usine chargée à la demande : 188 Ko) OK, vitest 117 fichiers → 549 passed ; seed_demo ×2 (seule différence : 20 → 22 relevés, ajoutés au premier passage) ; capture réelle (Chrome headless) sans erreur de page.
