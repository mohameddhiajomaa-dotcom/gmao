# SDD ledger — plan: docs/superpowers/plans/2026-11-17-phase2b-lot13-2-astreintes.md
Spec: docs/superpowers/specs/2026-11-16-lot13-calendriers-absences-astreintes-design.md (validée le 2026-11-16).
Setup: pas de dépôt Git (aucun commit) ; exécution native ; plan écrit et lancé le 2026-11-17 (« lancer 13.2 ») à partir de la conception validée.
Pre-flight: T2 consomme oncall.current (T1) et availability.on_shift (lot 13.1) — cohérent. T3 consomme oncall.generate/current (T1) et WorkRequest.alert_* (T2). T4 consomme oncall.current (T1). T5 consomme les routes de T3 et le widget de T4. T6 consomme oncall.generate.
Ruling: plan écrit puis exécuté sans nouvelle validation — l'utilisateur a demandé « lancer 13.2 » après une conception validée qui couvre le lot — s'il voulait relire le plan avant, il est dans docs/superpowers/plans/2026-11-17-phase2b-lot13-2-astreintes.md.
Task 1: complete (pas de commit ; tests: test_oncall.py → 6 passed, puis pytest apps/people apps/work apps/core → 555 passed + 1 échec traité en tâche 2 ; ruff OK ; makemigrations --check OK)
Task 1: Ruling: people.view_oncallshift ajouté à SITE_READ et ADMIN_READ (donc à tous les rôles) — « tout utilisateur du site » lit l'astreinte en cours (décision 6) — aucun.
Task 2: complete (pas de commit ; tests: test_rule_16_on_call.py → 6 passed ; test_seed_history.py → 2 passed après correction ; ruff OK)
Task 2: Ruling: destinataires « responsables du site » = utilisateurs ayant work.approve_workorder sur le site (comme les approbateurs d'OT) ; l'administrateur en fait partie — rôle de décision sur le site — s'il ne faut que le rôle « Responsable maintenance », filtrer par rôle.
Task 2: Ruling: la règle 16 s'exécute dans create_request (pas en on_commit) pour que la réponse de création porte le message — même raison que la règle 15 — aucun.
Task 2: Ruling: test_seed_history comptait les notifications : la DI urgente du jour du jeu (PR-400) passe maintenant sous suppressed() ; la DI garde alert_mode — convention « jeu sans e-mail » — aucun.
Task 3: complete (pas de commit ; tests: test_oncall_api.py → 5 passed ; pytest complet → 1309 passed ; spectacular OK ; ruff OK)
Task 3: Ruling: tests de l'API placés dans apps/work/tests/test_oncall_api.py (DI, comptes liés aux fiches) — aucun.
Task 3: Ruling: GET /on-call-shifts/current/ renvoie une ligne par site accessible (shift ou null) ; ?site= d'un site non accessible → 404 — aucun.
Task 4: complete (pas de commit ; tests: test_oncall_widget.py + test_dashboard.py → 17 passed ; pytest complet → 1309 passed)
Task 4: Ruling: test_dashboard.py mis à jour (technicien, chef d'équipe, responsable : + « on_call » en fin de modèle) — changement voulu — aucun.
Task 5: complete (pas de commit ; tests: vitest --maxWorkers=2 → 371 passed, puis calendars + work-requests + home → 48 passed après corrections de typage ; lint, typecheck, format:check, build OK)
Task 5: Ruling: sérialiseurs renommés OnCallCurrentSerializer / OnCallGenerateSerializer (noms de schéma « Current » et « GenerateRequest » trop génériques) ; action current sans pagination (pagination_class=None) pour que le schéma décrive la liste réellement renvoyée — aucun.
Task 5: Ruling: le message de la règle 16 s'affiche en toast (15 s) après l'envoi de la DI, en plus du toast « envoyée » — la fenêtre se ferme à l'envoi — si l'utilisateur veut un encart persistant, l'afficher dans « Mes demandes ».
Task 5: Ruling: génération : l'ordre des tours est l'ordre où les personnes sont cochées (rang affiché) — pas de glisser-déposer — aucun.
Task 6: complete (pas de commit ; tests: pytest complet → 1309 passed ; ruff check et format OK ; makemigrations --check OK ; spectacular OK, schéma identique ; frontend 371 passed (--maxWorkers=2), lint, typecheck, format:check, build OK ; migrate ; seed_demo deux passages identiques (md5) « … 186 astreintes » ; restart backend worker beat ; essai de bout en bout 11/11 (e2e.py, règle 16 testée dimanche 10 h et lundi 6 h dans une transaction annulée))
Task 6: Ruling: le jeu garde séparément calendriers et astreintes (deux gardes) — la base de développement, qui avait déjà ses calendriers, reçoit ainsi les astreintes — aucun.
Task 6: Ruling: l'essai de bout en bout crée une vraie DI urgente par l'API (puis l'annule) : ses notifications (dans l'application et Mailpit) restent sur la base de développement — c'est le comportement réel à vérifier — faible.
Final review: self-review (no subagent tool, règle du projet).
Final: minor (deferred): la règle 16 calcule « qui est en poste » personne par personne (≈ 6 requêtes par technicien ou agent de maîtrise du site) à chaque DI urgente — rapide avec 25 personnes, à optimiser si un site en compte des centaines.
Final: minor (deferred): le message de la règle 16 n'apparaît qu'en toast à l'envoi ; « Mes demandes » ne le rappelle pas (le champ on_call_notice est pourtant dans l'API).
Final: minor (deferred): une DI passée en « Urgente » après sa création ne déclenche pas la règle 16 (décision 5 du plan).
Final: minor (deferred): le planning d'astreinte se génère seulement ; un tour se supprime mais ne se modifie pas depuis l'écran (l'API le permet).
