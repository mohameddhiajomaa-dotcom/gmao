# SDD ledger — plan: docs/superpowers/plans/2026-11-16-phase2a-lot12-1-remplacement-composant.md

Lancé le 2026-11-16 (« lancer 12.1 »). Exécution native, aucun commit (pas de dépôt Git).
Pre-flight: T2 consomme replace_component/replaceable_components/MountingHistory (T1) ; T3 consomme les routes de T2 ; T4 consomme le service de T1. Aucun conflit.
Task 1: complete (pas de commit ; tests: pytest apps/work apps/assets apps/inventory → 553 passed ; ruff OK ; makemigrations --check OK). Migration assets/0009_mounting_history. Pas d'audit sur MountingHistory (journal lui-même, comme AssetMovement).
Task 2: Ruling: tests de /assets/{id}/mounting-history/ placés dans apps/work/tests/test_replacement_api.py (et non apps/assets/tests/test_mounting_history_api.py) — ils ont besoin d'un OT et des fixtures du remplacement, déplacées dans apps/work/tests/conftest.py — coût si faux : un fichier de test à déplacer.
Task 2: complete (pas de commit ; tests: pytest complet → 1220 passed ; ruff OK après tri des imports de orders.py ; spectacular --validate --fail-on-warn OK, schema.yml régénéré).
Task 3: complete (pas de commit ; tests: npm run test → 353 passed ; lint, typecheck, format:check, build OK). Écart mineur : le prix de la pièce posée est affiché dans la section de l'OT ; ItemPicker prérempli avec la pièce de remplacement.
Task 1: Ruling: MountingHistory n'est pas enregistré dans le journal d'audit — c'est déjà un historique immuable de fait (comme AssetMovement) — coût si faux : une ligne audit.register à ajouter.
Task 4: complete (pas de commit ; tests: pytest complet → 1221 passed ; ruff check et format OK ; makemigrations --check OK ; schéma identique ; frontend 353 passed, lint, typecheck, format:check, build OK ; migrate (assets.0009) ; seed_demo deux fois « composants : 2 remplacements » ; restart backend worker beat ; essai de bout en bout 12/12).
Task 4: Ruling: sur la base de développement, aucun OT en cours n'avait de composant dont la pièce était en stock : le jeu a créé deux OT correctifs « Remplacement … » passés en cours (prévu par le plan) — coût si faux : deux OT de démonstration de plus.
Final review: self-review (no subagent tool, règle du projet).
Final: minor (deferred): « Disponible : N » de la fenêtre porte sur le magasin principal ; choisir un autre magasin ne met pas ce chiffre à jour (le serveur contrôle quand même le stock réel).
Final: minor (deferred): l'action mounting-history hérite des paramètres de filtre de la liste des machines dans le schéma OpenAPI (criticité, nature…), sans effet.
