# SDD ledger — plan: docs/superpowers/plans/2026-11-16-phase2a-lot12-2-widgets-livraison.md

Lancé le 2026-11-16 (« lancer 12.2 »). Exécution native, aucun commit (pas de dépôt Git).
Pre-flight: T2 consomme le module widgets_supply et les helpers de T1 ; T3 consomme les types d éléments de T1/T2 ; T4 consomme tous les widgets. Aucun conflit.
Task 1: Ruling: tests des widgets dans apps/purchasing/tests/test_supply_widgets.py (et non apps/analytics/tests/) — ils réutilisent les fixtures des achats (BC, conditions, magasins) — coût si faux : un fichier à déplacer.
Task 1: Ruling: inventory.services.counts.due_lines est déjà public ; rien à renommer.
Task 1: complete (pas de commit ; tests: pytest apps/analytics apps/inventory apps/purchasing → 534 passed ; ruff OK). Sélecteur inventory/selectors.py (BELOW_REORDER_POINT, BELOW_SAFETY_STOCK, below_thresholds) utilisé par /stock/ et le widget.
Task 2: Ruling: quatre tests de test_dashboard.py figeaient les anciens modèles par rôle (acheteur sans widget, responsable sans « DA à approuver ») ; mis à jour selon les modèles du plan — coût si faux : aucun, c'est le changement voulu.
Task 2: complete (pas de commit ; tests: pytest complet → 1236 passed + 4 échecs attendus de test_dashboard.py mis à jour, puis pytest apps/analytics → 100 passed ; spectacular OK, schema.yml régénéré ; ruff OK ; makemigrations --check OK). AUTO_ORIGINS déplacé dans purchasing/models/requests.py ; quality.receipt_lines et receipt_metrics publics.
Task 3: test_saved_layout_receives_the_new_role_widgets passe d'emblée : le service de l'accueil ajoutait déjà les widgets du modèle à une disposition enregistrée (comportement inchangé, voulu par le plan) ; le test fige ce comportement avec les nouveaux modèles.
Task 3: Ruling: « Voir tout » du stock = /stock?alert=below_reorder_point (le nom du filtre de la page Stock) au lieu de ?below_reorder_point=true ; la page Stock lit ce paramètre et montre aussi les lignes sans stock (une pièce à 0 est la plus urgente) — coût si faux : un paramètre à renommer.
Task 3: complete (pas de commit ; tests: npm run test → 357 passed ; lint, typecheck, format:check, build OK ; backend test_dashboard.py 14 passed). Message « Aucun widget » mis à jour (seuls les widgets du personnel restent à venir, 2B).
Task 4: test_demo_supply passe d'emblée : le jeu existant remplit déjà les 8 nouveaux widgets pour leurs rôles de démonstration ; aucun complément de jeu.
Task 4: complete (pas de commit ; tests: pytest complet → 1242 passed ; ruff check et format OK ; makemigrations --check OK ; schéma identique ; frontend 357 passed, lint, typecheck, format:check, build OK ; seed_demo deux passages identiques ; restart backend worker beat ; essai par rôle via l'API et Vite 31/31 ; README de fin de phase 2A, conception (E45), CLAUDE.md, graphe Obsidian régénéré (376 notes)).
Final review: self-review (no subagent tool, règle du projet).
Final: minor (deferred): « DA à approuver » vérifie le droit d'approuver DA par DA (quelques requêtes par DA soumise) ; à regrouper si les DA soumises deviennent nombreuses.
Final: minor (deferred): une ligne de « Stock sous les seuils » ouvre la fiche de la pièce sur son premier onglet, pas directement sur « Réapprovisionnement ».
Final: minor (deferred): « composants : 4 remplacements » sur la base de développement : les deux remplacements des essais de bout en bout du lot 12.1 s'ajoutent aux deux du jeu.
