# SDD ledger — plan: docs/superpowers/plans/2026-11-17-phase2b-lot17-2-ecran-planning.md
Lancé le 2026-11-17 dans la foulée du 17.1 (« Lancer lot 17 »).
Pre-flight: consomme l API du 17.1 (backlog, events, assignments, candidates, load-capacity, to-reassign).
Task 1: complete (pas de commit ; tests: vitest --maxWorkers=2 → 398 passed ; lint, typecheck, build OK ; format OK après prettier sur les traductions ; RED vu : 5 tests en échec avant l'écran)
Task 1: Ruling: fenêtre de forçage du lot 14.2 réutilisée (titre « Exigences non remplies ») ; test ajusté — une seule fenêtre de forçage dans l'application — aucun.
Task 1: Ruling: boucle de rendu corrigée (période mise à jour seulement si elle change, options du calendrier stabilisées) — FullCalendar rappelle datesSet à chaque rendu — aucun.
Task 1: Ruling: la carte d'accueil « Backlog » garde son lien vers les OT — elle est visible de lecteurs qui ne planifient pas — aucun.
Task 1: Ruling: FullCalendar 6.1.22 (dernière version dont tous les plugins sont publiés ; core et react existent en 7.x sans les plugins) — à monter de version ensemble plus tard.
Task 2: complete (pas de commit ; tests: pytest complet → 1442 passed ; ruff, format, makemigrations --check OK ; schéma identique ; seed_demo ×3 identiques : « planning : 10 créneaux sur cette semaine et la suivante, 11 OT au backlog, 1 à réaffecter » ; restart ; essai de bout en bout 11/11 ; docs E53, 03, 04, README, CLAUDE.md, graphe 399 notes ; npm audit : 4 alertes modérées existantes (minimatch), aucune sur FullCalendar)
Task 2: Ruling: seuil du test du jeu abaissé à 2 créneaux — l'enchaînement réduit du test n'a que 4 OT au backlog (pas de préventif) ; 10 créneaux dans la base de démonstration — aucun.
Task 2: Ruling: le jeu marque l'organisation (`settings["demo_planning"]`) pour rester idempotent — aucun champ dédié — aucun.
Task 2: Ruling: l'essai de bout en bout crée et déplace un créneau dans une transaction annulée (client de test, hôte localhost) — base de démonstration intacte — aucun.
Final review: self-review (no subagent tool, règle du projet).
Final: minor (deferred): le glisser-déposer lui-même (FullCalendar) n'est pas couvert par les tests d'écran (jsdom) ; il l'est par l'API et l'essai de bout en bout.
Final: minor (deferred): déposer un OT dans les vues « Semaine » ou « Mois » (sans personnes) affiche seulement un message : il faut la vue Gantt.
Final: minor (deferred): la page n'a pas de lien direct depuis la carte d'accueil « Backlog ».
Final: minor (deferred): le paquet JavaScript principal grossit avec FullCalendar (pas de découpage de la page Planning).
