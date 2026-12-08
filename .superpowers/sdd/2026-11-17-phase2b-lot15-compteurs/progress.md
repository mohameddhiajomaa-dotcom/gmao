# SDD ledger — plan: docs/superpowers/plans/2026-11-17-phase2b-lot15-compteurs.md
Spec: conception existante (D17, E4, 02 Meter/MeterReading/MountingHistory, règle 19) ; pas de document de conception séparé (choix listés dans le plan).
Setup: pas de dépôt Git (aucun commit) ; exécution native ; lancé le 2026-11-17 (« Commencer le lot 15 »).
Pre-flight: T2 consomme add_reading (T1) ; T3 consomme T1–T2 ; T4 consomme life_ratio (T2) ; T5 consomme T3–T4 ; T6 consomme add_reading — cohérent.
Ruling: plan écrit et exécuté sans validation intermédiaire, comme les lots 13.2 et 14 — l'utilisateur a lancé le lot ; les choix sont dans le plan et le compte rendu.
Task 1: complete (pas de commit ; tests: apps/work/tests/test_meters.py → 6 passed ; ruff OK ; makemigrations --check OK)
Task 1: Ruling: tests du lot 15 rangés dans apps/work/tests (machines, OT, comptes) — aucun.
Task 1: Ruling: modèle et service écrits avant d'avoir lancé les tests de la tâche 1 (pas d'échec observé d'abord) — risque faible, les six cas sont couverts.
Task 1: Ruling: l'usage (usage_since_install, life_alert_sent_at) et les valeurs calculées du compteur sont hors du journal d'audit (ils changent à chaque relevé) — aucun.
Task 2: complete (pas de commit ; tests: test_rule_19_component_life.py + test_rule_05_replacement.py → 18 passed ; ruff OK)
Task 2: Ruling: l'usage et l'alerte (services/usage.py) ont été écrits avec la tâche 1 (add_reading les appelle) : six des sept tests de la tâche 2 sont passés du premier coup ; seul le test du remplacement a échoué puis réussi — risque faible.
Task 2: Ruling: un composant sans durée de vie prévue cumule quand même son usage (l'alerte attend une durée de vie) — l'usage reste juste si la durée est saisie plus tard — aucun.
Task 3: complete (pas de commit ; tests: test_meters_api.py → 5 passed ; suite complète à la fin de la tâche 4)
Task 3: Ruling: tests de l'API écrits puis lancés après le code (pas d'échec observé d'abord) — risque faible.
Task 3: Ruling: relevés autorisés à qui modifie la machine ou exécute des OT sur le site (technicien, chef d'équipe), décision 6 ; usage_since_install en lecture seule et life_alert_pct modifiable dans la fiche de l'actif — aucun.
Task 4: complete (pas de commit ; tests: test_component_life_widget.py + test_dashboard.py → 17 passed ; pytest complet → 1382 passed ; spectacular OK)
Task 4: Ruling: le widget affiche les composants à 75 % et plus (orange) et compte ceux au seuil (rouge) ; ajouté aux modèles responsable maintenance et méthodes (test_dashboard mis à jour) — aucun.
Task 5: complete (pas de commit ; tests: vitest --maxWorkers=2 → 382 passed, puis assets + meters → 42 passed après corrections de typage ; lint, typecheck, format:check, build OK)
Task 5: Ruling: GET /meters/{id}/readings/ rend les 200 derniers relevés sans pagination (le schéma les décrivait en liste) — l'écran n'en montre pas plus — si un historique complet est utile, paginer et adapter le schéma.
Task 5: Ruling: l'historique affiché est celui du compteur choisi dans le tableau (le premier par défaut) — aucun.
Task 6: complete (pas de commit ; tests: pytest complet → 1383 passed ; ruff OK ; makemigrations --check OK ; schéma identique ; frontend 382 passed (suite complète avant la correction de typage de la fixture ; assets + meters → 42 passed après) ; seed_demo deux passages identiques « compteurs : 62 compteurs, 2480 relevés, 4 composants en fin de vie » ; restart ; essai de bout en bout 9/9 ; docs E50, README, CLAUDE.md, graphe (388 notes))
Task 6: Ruling: le jeu donne une durée de vie prévue (8 000 à 30 000 h, en tournant) à tous les composants qui n'en avaient pas, et fixe l'usage « consommé avant les compteurs » de six composants (trois au-delà de 90 %, alerte considérée comme envoyée ; trois entre 75 et 90 %) — données de démonstration — les durées sont arbitraires, à corriger sur des données réelles.
Task 6: Ruling: relevés tous les 14 jours (et non chaque semaine) pour garder le jeu rapide (≈ 45 s) — aucun.
Final review: self-review (no subagent tool, règle du projet).
Final: minor (deferred): la source « OT » d'un relevé existe mais aucun écran ne propose de relever les compteurs à la clôture d'un OT.
Final: minor (deferred): l'historique des relevés montre les 200 derniers seulement.
Final: minor (deferred): la durée de vie des composants n'apparaît que sur la fiche de la machine (pas sur celle du composant) et ignore les composants sans durée prévue.
Final: minor (deferred): la moyenne par jour ne tient pas compte des arrêts (jours fériés, week-ends) : moyenne calendaire.
