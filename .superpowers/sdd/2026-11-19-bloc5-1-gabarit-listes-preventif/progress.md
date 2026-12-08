# SDD ledger — plan: docs/superpowers/plans/2026-11-19-bloc5-1-gabarit-listes-preventif.md
Spec: docs/superpowers/specs/2026-11-19-bloc5-ecrans-encombres-design.md (lancé le 2026-11-19 « lancer le bloc 5 » ; règle « développe tout puis reviens »)
Execution: native (pas de dépôt Git : pas de commit, BASE sans objet)
Pre-flight: T1 (composants) → T4–T6 ; T2 (schémas stock, pm_plans, ressources) → T3 (FilterBar ressources) → T5/T6 ; T3 (legacy, toggles) → T4/T5.
Task 1: complete (tests: vitest src/components/page → 4 passed)
Task 2: Ruling: schéma `stock` dans un module séparé `apps/inventory/conditions_stock.py` (celui des articles est déjà long) ; la politique effective est traduite en `Q` (`policy_q`) au lieu d'une annotation — le moteur ne construit que des `Q` — coût : deux définitions de la politique effective à garder alignées (`EFFECTIVE_POLICY` et `policy_q`).
Task 2: Ruling: tests écrits avant le code mais lancés une première fois après l'implémentation (erreurs de fixture lot) : l'échec initial n'a pas été observé sur le code absent — coût : faible, les tests vérifient des comptes précis.
Task 2: complete (tests: pytest test_stock_conditions.py + test_pm_conditions.py → 9 passed ; ruff OK ; migration core 0027 ; makemigrations --check ; spectacular --validate ; api:types)
Task 3: complete (tests: vitest src/features/filters → 15 passed, dont filters-legacy.test.tsx ; tsc OK) — ToggleChip ajouté pour les bascules
Task 4: Ruling: les bascules « Ouverts », « Mes OT », « En retard » restent hors des vues enregistrées (la barre n'enregistre que l'arbre) ; une ancienne vue qui avait « En retard » est convertie en règle `overdue` — coût : une nouvelle vue ne retient pas « Mes OT » ni « Ouverts ».
Task 4: Ruling: colonnes regroupées pour alléger : le type passe sous le titre, le responsable sous l'équipe — coût : plus de colonne « Type » séparée.
Task 4: Ruling: la recherche texte passe par la recherche intelligente (« Rechercher « … » dans le texte ») avec une ligne « Texte recherché » effaçable, la zone de recherche séparée est retirée — coût : aucun.
Task 4: complete (tests: vitest src/features/work-orders → 50 passed puis work-orders-list 7 passed ; eslint, tsc, prettier OK)
Task 5: Ruling: la recherche par référence fabricant reste dans l'en-tête des articles en version compacte (champ + « Rechercher ») au lieu d'un simple lien — elle est utile et prend une ligne de moins — coût : aucun.
Task 5: Ruling: `useUrlFilter` / `useListFilter` acceptent un filtre de départ (`fallback`) : le lien de l'accueil `/stock?alert=…` devient la règle `alert` du filtre sur mesure — coût : la requête n'envoie plus `below_reorder_point=true` mais `where` (test de l'accueil adapté).
Task 5: Ruling: un clic sur une tuile de seuil décoche « En stock seulement » (un seuil s'examine aussi sur les lignes à zéro, comme le lien de l'accueil) — coût : la bascule change sans que l'utilisateur la touche.
Task 5: Ruling: sous-navigation du stock ajoutée aussi aux pages Mouvements, Inventaires et Réceptions (et non seulement Stock) — c'est son but — coût : deux tests adaptés (lien « Réceptions » en double avec le menu latéral).
Task 5: complete (tests: vitest src/features/stock src/features/purchasing src/features/home src/features/items → 116 passed ; eslint, tsc, prettier OK ; spectacular + api:types)
Task 6: Ruling: la gamme passe sous la machine dans la cellule « Machine » (une colonne de moins) ; la liste reste chargée d'un bloc (200 plans au plus, comme avant) avec le filtre côté serveur — coût : au-delà de 200 plans sur un site, les suivants ne s'affichent pas (inchangé).
Task 6: Ruling: sous-navigation Préventif ajoutée aussi à Prévisionnel, Routes et Gammes — coût : aucun.
Task 6: complete (tests: vitest src/features/preventive → 11 passed ; eslint, tsc, prettier OK)
Task 7: Ruling: la vérification complète (suites entières, écart E64) est faite une fois à la fin du bloc 5, avec 5.2 et 5.3 — les trois plans touchent les mêmes écrans — coût : un défaut croisé se verrait plus tard.
Task 7: complete (tests: backend inventory/preventive/purchasing/core/common/work → 1157 passed ; après les retouches finales, test_seed_stock + test_requests* → verts ; frontend 110 fichiers → 523 passed ; eslint, prettier, tsc OK ; e2e base de dev ; E64–E66 ; migration core 0027 appliquée)
