# SDD ledger — plan: docs/superpowers/plans/2026-11-20-phase2b-lot19-2-widgets-livraison.md
Spec: docs/superpowers/specs/2026-11-20-lot19-plan-usine-livraison-2b-design.md
Execution: native (pas de dépôt Git : pas de commit)
Task 1: Ruling: « Paramètres hors tolérance » = dernier relevé de chaque paramètre s'il est hors tolérance et date de moins de 7 jours (alerte « ouverte » : un retour dans la tolérance la ferme) ; la conception disait « le plus récent relevé hors tolérance » — coût : un écart passager déjà corrigé n'apparaît plus.
Task 1: Ruling: les éléments des widgets de paramètres ouvrent la fiche de la machine (type `asset`), « Voir tout » vers « Paramètres à approuver » ou la liste des machines ; nouveau type `employee` (fiche de la personne) — coût : pas d'ouverture directe sur l'onglet Paramètres.
Task 1: Ruling: modèles par rôle : responsable + paramètres à approuver, hors tolérance, besoins de formation ; méthodes + charge de la semaine, à réaffecter ; chef d'équipe + à réaffecter (affiché seulement avec le droit de planifier) ; RH + besoins de formation — coût : une disposition déjà enregistrée garde ses choix et reçoit les nouveaux widgets de son rôle, visibles (comportement du lot 12.2).
Task 1: complete (tests: pytest test_widgets_2b.py → 6 passed)
Task 2: complete (tests: vitest home → 35 passed, home-2b → 2 passed)
Task 3: Ruling: jeu `apps/analytics/seed_2b.py` : deux relevés de température d'huile de la PR-250 (52 puis 58,5 °C) pour une alerte ouverte ; rien si le dernier relevé est déjà hors tolérance — coût : à chaque nouveau passage du jeu après un relevé dans la tolérance, deux relevés de plus.
Task 3: complete (base de développement : seed_demo ×2, seule différence 20 → 22 relevés comptés au second passage (ajoutés au premier) ; volumes : 2 sites, 3 plans, 60 machines, 25 personnes, 150 articles, 16 tiers, 21 gammes, 316 OT ; widgets : 1 modification à approuver, 1 paramètre hors tolérance, 19 personnes sous la cible, 1 affectation à réaffecter, charge 13,25 h / 760 h)
Task 4: complete (README phase 2B, 04-écrans § 3.1 et 3.2, synthèse E72, E73 et § 5.4, CLAUDE.md)
