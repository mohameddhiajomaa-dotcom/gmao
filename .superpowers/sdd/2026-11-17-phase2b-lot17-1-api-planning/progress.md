# SDD ledger — plan: docs/superpowers/plans/2026-11-17-phase2b-lot17-1-api-planning.md
Lancé le 2026-11-17 (« Lancer lot 17 ») ; spec : docs/superpowers/specs/2026-11-17-lot17-planning-affectation-design.md.
Pre-flight: T2 consomme planner_scope (T1) ; T3 consomme planner_scope et la notion de charge de T1 ; 17.2 consomme toute l API.
Task 1: complete (pas de commit ; tests: pytest apps/work/tests/test_planning.py → 6 passed ; RED vu : ImportError planning)
Task 1: Ruling: fixture day_shifts (poste 7 h–15 h, lundi à vendredi, équipe mécanique) ajoutée au conftest de work — partagée par les tests du planning — aucun.
Task 2: complete (pas de commit ; tests: pytest apps/work/tests/test_planning_schedule.py → 7 passed ; RED vu : AttributeError schedule)
Task 2: Ruling: test du chef d'équipe corrigé (second OT vierge) — l'OT devenait « de son équipe » dès qu'un membre y était affecté (is_team, lot 6.1) — aucun.
Task 2: Ruling: un déplacement ou un étirement recalcule les heures prévues = durée du créneau ; un dépôt sur une ligne existante garde ses heures — à revoir si l'utilisateur veut l'inverse.
Task 3: complete (pas de commit ; tests: pytest apps/work apps/people → 441 passed ; ruff, format, makemigrations --check OK ; schéma valide ; RED vu : AttributeError candidates)
Task 3: Ruling: check_assignment_detailed ajouté aux exigences (nature de chaque manque) ; check_assignment le réutilise — classer par le texte traduit serait fragile — aucun.
Task 3: Ruling: un manque de la règle 13 se force (planificateur, motif) comme au lot 14.2, même une habilitation expirée (la maquette 04 disait « forçage impossible ») — règle déjà livrée — à durcir si tu le souhaites.
Final review: self-review (no subagent tool, règle du projet).
Final: minor (deferred): les candidats recalculent postes et capacité personne par personne (environ 6 requêtes chacune) — à surveiller au-delà de quelques dizaines de personnes par site.
Final: minor (deferred): la capacité est comptée sur le métier principal seulement ; une personne polyvalente n'apporte rien aux autres métiers.
