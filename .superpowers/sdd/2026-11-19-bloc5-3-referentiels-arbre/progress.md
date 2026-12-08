# SDD ledger — plan: docs/superpowers/plans/2026-11-19-bloc5-3-referentiels-arbre.md
Spec: docs/superpowers/specs/2026-11-19-bloc5-ecrans-encombres-design.md (lancé le 2026-11-19 « lancer le bloc 5 » ; règle « développe tout puis reviens »)
Execution: native (pas de dépôt Git : pas de commit, BASE sans objet)
Task 1: complete (tests: vitest src/components/tree → 5 passed dont SearchTree.test.tsx 3)
Task 2: Ruling: le nombre d'articles est calculé une fois par requête (dictionnaire en contexte du sérialiseur) plutôt que par annotation, car la famille additionne ses sous-familles — coût : une requête de plus par liste.
Task 2: Ruling: onglets de la fiche : Général (gabarit et aperçu), Caractéristiques, Articles, Historique ; « Nouvelle famille » passe dans l'en-tête de page — coût : un test adapté (clic sur l'onglet Caractéristiques).
Task 2: Ruling: le lien « Voir les N articles » ouvre `/items?f=` (filtre sur mesure, règle famille) — coût : aucun.
Task 2: complete (tests: pytest test_categories_count.py + test_categories.py → 17 passed ; vitest src/features/item-categories → 6 passed ; spectacular + api:types)
Task 3: Ruling: actions de chaque code dans « ⋯ » avec un libellé selon le niveau (« Ajouter un problème / une cause / un remède ») ; tests adaptés aux menus — coût : un clic de plus pour agir.
Task 3: complete (tests: vitest src/features/failure-codes → 5 passed dont « recherche par synonyme et inactifs masqués » ; tsc, eslint OK)
Final review: self-review (pas de sous-agent : consigne de la session) — relecture des Review Focus des plans 5.1, 5.2, 5.3 et essai sur la base de développement.
Final: fixed le jeu de démonstration ne donnait aucun emplacement par défaut aux lignes de stock : le contenu des emplacements (demande de l'utilisateur) était toujours vide — `assign_bins` (idempotent, déterministe) appelé par `seed_stock` ; test `test_the_stock_seed` étendu (toutes les lignes placées dans leur magasin, rien ne bouge au second passage).
Final: fixed `required_levels` faisait une requête par DA dans la liste — passe par les lignes préchargées ; couvert par test_requests_unpriced.py et test_requests.py.
Final: minor (deferred): une ancienne vue enregistrée qui portait une recherche texte (`search`) n'est pas reconvertie (seuls les critères de filtre le sont).
Final: minor (deferred): les tuiles des propositions n'ont pas de montant estimé.
Final: minor (deferred): pas de test écran pour la mention « À chiffrer » d'une ligne de DA (le serveur est testé).
Final: minor (deferred): la liste des plans préventifs et la grille des emplacements restent limitées à 200 lignes.
