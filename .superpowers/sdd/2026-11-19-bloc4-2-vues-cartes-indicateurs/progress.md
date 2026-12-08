# SDD ledger — plan: docs/superpowers/plans/2026-11-19-bloc4-2-vues-cartes-indicateurs.md
Spec: docs/superpowers/specs/2026-11-19-bloc4-accueil-indicateurs-design.md (« développer la prochaine partie », 2026-11-19)
Execution: native (pas de dépôt Git : pas de commit)
Task 1: Ruling: la vue d'arrivée s'applique à la première ouverture de l'accueil de la session (`?arrive=1`, repère en sessionStorage) — coût : sans sessionStorage (navigation privée bloquée), elle ne s'applique pas.
Task 1: Ruling: supprimer la dernière vue nommée fait réapparaître la vue de mon rôle — coût : aucun.
Task 2: Ruling: « Annuler » (10 s) remplace la fenêtre de confirmation de suppression d'une vue ; la vue est recréée avec ses cartes et filtres enregistrés (pas les modifications non enregistrées) — coût : la vue recréée a un nouvel identifiant (elle perd l'étoile d'arrivée).
Task 2: Ruling: « Vue par défaut » renommée « Vue de mon rôle » (choix 5) ; un test adapté — coût : aucun.
Task 2: Ruling: présentation des cartes : fond, ombre légère, compteur en pastille à côté du titre, grille 1 / 2 / 3 colonnes ; les actions de carte restent « Filtre » et « Voir tout » (pas de menu « ⋯ » pour les cartes du catalogue) — coût : choix 7 en partie seulement.
Task 2: complete (tests: vitest src/features/home → 35 passed, dont vue de mon rôle et « Annuler »)
Task 3: Ruling: période en boutons (au lieu d'une liste) ; pas de phrase de résumé du filtre — coût : choix 8 en partie seulement.
Task 3: complete (tests: vitest src/features/kpis src/features/failures → 10 passed ; tableaux triables avec total, Pareto cumulé, total des coûts par mois)
Task 1: complete (tests: pytest test_dashboard_views_bloc4.py → 3 passed ; test_views.py adapté au champ `is_home`)
Task 4: complete (E68 ; migration analytics 0004 appliquée ; frontend complet 523 passed ; polyfill de capture du pointeur pour les messages « Annuler » dans les tests)
Final: minor (deferred): pas de phrase de résumé du filtre sur la page Indicateurs.
Final: minor (deferred): les cartes du catalogue n'ont pas de menu « ⋯ ».
