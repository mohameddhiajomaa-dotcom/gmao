# SDD ledger — plan: docs/superpowers/plans/2026-11-17-bloc1-1-symptomes-a-classer.md
Lancé le 2026-11-17 (« Oui c'est ça (responsable maintenance + méthode), commencer le développement »).
Task 1: complete (pas de commit ; tests: test_failure_triage (4) + closure + requests → 29 passed ; RED vu ; migration work/0016_bloc1_symptoms ; liste de valeurs `symptom` créée pour chaque organisation après migration)
Task 1: Ruling: « à classer » efface problème, cause et remède saisis (seule la classe reste) — un code partiel fausserait le Pareto — aucun.
Task 2: complete (pas de commit ; tests: test_failure_triage (10) + failures + closure → 28 passed ; RED vu)
Task 2: Ruling: le mode choisi fixe la classe de l'OT au classement (la classe saisie par le technicien peut être corrigée) — un mode appartient à une seule classe — aucun.
Task 2: Ruling: classement enregistré par `save(update_fields=…)` : version et statut inchangés, journal d'audit de l'OT alimenté (l'historique « Défaillance classée » est la ligne d'audit) — aucun.
Task 3: complete (pas de commit ; tests frontend : DI (symptôme), clôture (recherche par synonyme sans accent, « Autre — à classer »), codes (synonymes), file à classer (liste, classement, accès refusé au technicien) → 23 passed ; lint, types OK ; RED vu pour les 6)
Task 3: Ruling: créer un nouveau mode se fait dans Administration › Codes de défaillance (lien dans la fenêtre « Classer ») plutôt qu'en ligne — écran des codes déjà complet — à intégrer si tu le veux.
Task 3: Ruling: recherche du mode = champ au-dessus des listes en cascade (8 propositions au plus), les listes restent pour qui connaît son code — aucun.
