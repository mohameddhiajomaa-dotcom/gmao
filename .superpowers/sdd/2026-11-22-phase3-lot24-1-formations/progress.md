# SDD ledger — plan: docs/superpowers/plans/2026-11-22-phase3-lot24-1-formations.md
Task 1: complete (migration people 0011_lot24_trainings ; tests: test_trainings_models 2 passed, RED observé (ImportError))
Task 2: Ruling: la règle 20 s'applique avec le seul droit « valider les participations » (les RH n'écrivent pas les niveaux de la matrice, qui restent au responsable et au chef d'équipe) ; l'évaluateur enregistré est le valideur — coût : un RH fait monter un niveau via une formation réussie.
Task 2: Ruling: écarts de la matrice extraits en `skills.skill_gaps`, partagés par le widget « Besoins de formation » et le plan — coût : nul.
Task 2: complete (tests: test_trainings_services 5 passed + test_widgets_2b 6 passed, RED observé (ImportError puis 3 failed : objet non rafraîchi))
Task 3: complete (tests: test_trainings_api 5 passed, RED observé (5 failed : routes absentes) ; spectacular --fail-on-warn OK)
Task 4: complete (vitest trainings 2 passed + employees 28 passed ; tsc, eslint OK ; tests d'écran écrits après le code)
Task 5: Ruling: widget « Formations à venir » (30 jours, et les prévues dont la date est passée « à déclarer réalisées » en tête) ajouté au modèle RH ; les tests de listes exactes du modèle RH (lots 19 et 23) mis à jour — coût : nul.
Task 5: Ruling: jeu sans effet sur la matrice (SST, Lean 5S, perfectionnement d'une compétence déjà au niveau visé), formations prévues sur les deux compétences aux écarts les plus nombreux (une dans 21 jours, une il y a 2 jours non déclarée réalisée) et un recyclage d'habilitation prévu dans 35 jours — la démonstration de la règle 20 se fait en validant ces formations — coût : nul.
Task 5: complete (tests: test_trainings_widget 1 passed (écrit avant, lancé après le code : RED non observé) + analytics et widgets 141 passed ; test_seed_trainings 1 passed, RED observé (ImportError))
