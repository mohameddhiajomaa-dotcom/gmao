# SDD ledger — plan: docs/superpowers/plans/2026-11-18-bloc6-2-deplacements-gamme.md
Spec: docs/superpowers/specs/2026-11-18-bloc6-2-planning-filtres-design.md (l'utilisateur a demandé le 2026-11-18 de tout développer d'un bloc : « développe tout puis reviens après »)
Execution: native (pas de dépôt Git : pas de commit, BASE sans objet)
Pre-flight: T1 produit la 409 `confirmation` et `confirm_reason` consommés par T2 (useAssign) — noms alignés ; T3 indépendante.
Task 1: Ruling: changement d'équipe seulement si l'équipe d'avant ET la nouvelle existent et diffèrent (vers une personne sans équipe : pas de fiche) — sinon `test_move_an_event` (déplacement vers une personne sans équipe) demanderait une confirmation sans « autre équipe » — coût : passer un OT à quelqu'un sans équipe n'est pas contrôlé.
Task 1: Ruling: exception nommée `ConfirmationRequiredError` (règle ruff N818) au lieu de `ScheduleConfirmationRequired` — coût : aucun.
Task 1: Ruling: l'équipe de l'OT est mise à jour par `update()` (sans incrément de version ni entrée d'audit) ; la trace `WorkOrderScheduleChange` en garde la mémoire — coût : le journal d'audit de l'OT ne montre pas ce changement d'équipe.
Task 1: complete (tests: pytest test_planning_moves.py + test_planning_schedule.py → 16 passed ; ruff OK ; spectacular OK ; api:types ; tsc OK ; migration work 0021)
Task 2: Ruling: le forçage de la règle 13 repasse par `assign` (au lieu d'un appel direct) pour qu'une confirmation de déplacement puisse suivre (dialogue « Proposer des intervenants » qui force d'emblée) — coût : aucun.
Task 2: Ruling: le test d'historique est dans `work-order-sheet.test.tsx` (où la fiche OT est montée) plutôt que dans `move-confirm.test.tsx` — coût : aucun.
Task 2: Ruling: fichiers i18n réécrits par JSON.stringify : les clés numériques d'un objet (échelle AHP « 1 »…« 9 ») sont réordonnées, sans effet fonctionnel — coût : diff cosmétique.
Task 2: complete (tests: vitest src/features/planning → 26 passed ; work-order-sheet → 8 passed ; eslint 0 ; tsc OK ; prettier)
Task 3: Ruling: « Métiers » : total d'heures = somme des durées des actions du métier (pas multipliée par l'effectif), comme le plan — coût : un lecteur qui veut les heures-personne doit multiplier.
Task 3: complete (tests: pytest test_maintenance_tab.py → 7 passed ; vitest maintenance.test.tsx → 2 passed ; eslint, tsc, prettier OK)
Task 4: Ruling: le jeu `seed_planning` passe à la personne / au jour suivant quand un dépôt demanderait une confirmation (hors semaine ou autre équipe) — un planificateur de démonstration ne sort pas un préventif de sa semaine — coût : la répartition du jeu change un peu.
Task 4: Ruling: le README est mis à jour une seule fois, à la livraison du bloc (plan 6.4, tâche 6) — coût : aucun.
Task 4: complete (tests: makemigrations --check « No changes detected » ; pytest apps/work apps/preventive → 433 passed ; E61 ajouté)
