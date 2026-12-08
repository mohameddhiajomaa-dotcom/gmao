# SDD ledger — plan: docs/superpowers/plans/2026-11-17-phase2b-lot14-1-competences.md
Spec: docs/superpowers/specs/2026-11-17-lot14-competences-habilitations-design.md (écrite au lancement, « lancer lot 14 » du 2026-11-17).
Setup: pas de dépôt Git (aucun commit) ; exécution native.
Pre-flight: T2 consomme les modèles de T1 ; T3 consomme services (T1) et sélecteurs (T2) ; T4 consomme les routes de T3 ; T5 consomme set_level/save_qualification (T1) — cohérent.
Ruling: conception et plans écrits puis exécutés sans validation intermédiaire — l'utilisateur a lancé le lot (« lancer lot 14 ») ; les choix sont listés dans la conception (décisions 1 à 9) et dans le compte rendu — s'il en conteste un, retouche après coup.
Task 1: complete (pas de commit ; tests: apps/work/tests/test_skills.py → 9 passed ; ruff OK ; makemigrations --check OK)
Task 1: Ruling: tests des compétences placés dans apps/work/tests (machines, comptes liés aux fiches, équipes) — aucun.
Task 1: Ruling: supprimer une compétence évaluée est refusé (« Des personnes sont évaluées… ») ; sans niveau, ses cibles partent avec elle (suppression logique) — aucun.
Task 1: Ruling: une formation « Autorisé » prend l'auteur de l'écriture comme `authorized_by` s'il n'est pas donné — aucun.
Task 2: complete (pas de commit ; tests: test_skill_matrix.py → 6 passed ; ruff OK)
Task 3: complete (pas de commit ; tests: test_skills_api.py → 6 passed ; pytest complet → 1330 passed ; spectacular OK ; ruff OK)
Task 3: Ruling: GET /assets/{id}/qualifications/ est une vue de people branchée sur l'adresse des machines (assets n'importe pas people) — sens des dépendances — aucun.
Task 3: Ruling: sérialiseurs préfixés « Skill… » et ENUM_NAME_OVERRIDES SkillLevelEnum / QualificationLevelEnum — collisions de noms dans le schéma (MatrixCell de la classification, enum « level ») — aucun.
Task 4: complete (pas de commit ; tests: vitest --maxWorkers=2 → 376 passed ; lint, typecheck, format:check, build OK)
Task 4: Ruling: la fiche machine a un onglet « Intervenants formés » (machines seulement) plutôt qu'une section de l'onglet Général — plus lisible — aucun.
Task 4: Ruling: l'onglet Compétences de la fiche liste les compétences évaluées ou attendues par la fonction ; « Évaluer » propose toutes les compétences — aucun.
Task 5: complete (pas de commit ; tests: pytest complet → 1331 passed ; ruff OK ; makemigrations --check OK ; schéma identique ; frontend 376 passed ; seed_demo deux passages identiques « compétences : 18 compétences, 123 niveaux évalués, 24 formations machine » ; restart ; essai de bout en bout 14/14 ; docs E48, README, CLAUDE.md, graphe (383 notes))
Task 5: Ruling: l'essai de bout en bout choisissait une machine de Sousse pour le technicien de Sfax (404 attendu) : script corrigé pour vérifier les deux cas (visible à Sfax, caché à Sousse) — aucun.
Task 5: Ruling: l'essai modifie puis rétablit un niveau du jeu (chef d'équipe) : le journal d'audit garde ces deux écritures — faible.
Final review: self-review (no subagent tool, règle du projet).
Final: minor (deferred): la matrice liste toutes les personnes actives visibles (responsable, méthodes, magasiniers compris), lignes vides pour ceux sans compétence ; un filtre « maintenance seulement » serait plus lisible.
Final: minor (deferred): pas de bouton de suppression d'une compétence dans l'écran (l'API la refuse si elle est évaluée, l'accepte sinon).
Final: minor (deferred): l'évaluation depuis l'écran date le niveau du jour (l'API accepte une date).
