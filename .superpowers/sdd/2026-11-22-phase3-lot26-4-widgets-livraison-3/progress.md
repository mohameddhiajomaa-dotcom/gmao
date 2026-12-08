# SDD ledger — plan: docs/superpowers/plans/2026-11-22-phase3-lot26-4-widgets-livraison-3.md

Spec: docs/superpowers/specs/2026-11-22-lot26-pwa-hors-ligne-livraison-3-design.md
Execution: native (inline), no git (folder is not a repository).
Task 1: complete (tests: pytest apps/reliability/tests/test_widgets_phase3.py → 4 passed ; RED vu : 3 failed ; vitest home-3.test.tsx → 1 passed, RED vu) ; accueils sécurité déjà dans « Habilitations à renouveler » (test_safety_widgets, lot 23.1)
Task 2: complete (tests: pytest apps/work/tests/test_seed_terrain.py → 1 passed ; RED vu : module absent ; seed_demo sur la base de développement : « 3 OT du technicien de démonstration », rejoué : « déjà en place » ; instantané du technicien : 5 OT, 85 ko)
Task 2: Ruling: le graissage hérite de la consignation de la fiche sécurité de sa machine (bloc 3.1) — attendu, sans coût.
Task 3: complete (docs : README, 00-synthese E81 et § 5.5, 01 § 6, 03 § 20, 04 § 3.1 et § 4, CLAUDE.md ; vérification : pytest complet 1981 passed + 5 failed = listes de widgets par rôle figées, mises à jour (intentionnel), relance 71 passed ; ruff, format, makemigrations --check, schéma --fail-on-warn propres ; Vitest 627 passed, 3 failed (téléversements connus sous Node 24) ; tsc, eslint (1 avertissement ancien), prettier, build (sw.js, 162 entrées précachées) ; migrate (core 0034, work 0026) ; seed_demo ×2 (« déjà en place ») ; essai à blanc sur la base de développement : 11 saisies appliquées, rejeu identique, chrono 1,58 h à l'heure du téléphone, conflit de champ détaillé)
Ruling: base de développement : les deux OT de démonstration créés sur CP-01 et CP-02 ont été rattachés à PR-250 et CV-01 (le jeu choisit désormais ces machines) — sans coût.
Ruling: types d'éléments de widget « incident » et « fmea » ajoutés au sérialiseur (sinon le front ne peut pas les typer) — sans coût.
Ruling: articles de l'instantané réservés aux sites où l'on lit le stock (inventory.view_itemstock) ; le disponible des pièces prévues reste visible comme sur la fiche OT — test ajouté après le code.
Ruling: clés UUID créées avec getRandomValues quand crypto.randomUUID manque (adresse http du réseau local) — test ajouté après le code.
Ruling: base locale d'un autre utilisateur effacée à la connexion d'un nouvel utilisateur si elle n'a plus rien à envoyer (choix 11) — test ajouté après le code.
Final review: self-review + conseiller (pas de relecteur indépendant).
Final: fixed saisie appliquée effacée de la file avant le nouvel instantané (l'écran revenait en arrière pendant la synchro, ou jusqu'au réseau suivant) — statut « applied » gardé jusqu'à l'instantané — test sync.test « une saisie appliquée reste à l'écran… » RED→GREEN, Vitest 629/632 (3 téléversements Node 24)
Final: fixed jeu terrain : étapes de consignation en double quand la machine a sa fiche sécurité (PR-250) — étapes manuelles seulement si l'OT n'en a pas — vérifié par essai à blanc sur les données complètes ; test_seed_terrain 1 passed
Final: fixed types « Photo avant » / « Photo après » sans libellé dans les pièces jointes — test document-kinds RED→GREEN
Final: minor (deferred): chrono resté en cours hors-ligne non plafonné à 24 h à l'arrêt
Final: minor (deferred): stop_timer ne vérifie pas la semaine verrouillée à l'heure d'arrêt
Final: minor (deferred): photos non compressées (limite des documents 20 Mo)
Final: minor (deferred): déconnexion du bureau sans effacer la base terrain
Final: minor (deferred): libellés des champs en conflit en français seulement
