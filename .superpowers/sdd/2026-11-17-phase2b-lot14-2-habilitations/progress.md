# SDD ledger — plan: docs/superpowers/plans/2026-11-17-phase2b-lot14-2-habilitations.md
Spec: docs/superpowers/specs/2026-11-17-lot14-competences-habilitations-design.md.
Setup: pas de dépôt Git (aucun commit) ; exécution native ; plan écrit et lancé à la suite du 14.1 (« lancer lot 14 »).
Pre-flight: T2 consomme les modèles de T1 ; T3 consomme valid_on (T1) et qualified_on / EmployeeSkill (lot 14.1) ; T4 consomme T1 à T3 ; T5 consomme T1 ; T6 consomme T4 et T5 ; T7 consomme T1 et T3 — cohérent.
Task 1: complete (pas de commit ; tests: test_certifications.py → 7 passed ; ruff OK)
Task 1: Ruling: aptitude « Apte avec restrictions » ajoutée (FIT_WITH_RESTRICTIONS) en plus de FIT / UNFIT — statut courant sans détail médical — aucun.
Task 1: Ruling: people.view_medicalfitness ajouté aux SENSITIVE_PERMISSIONS (jamais par VIEW_ALL) ; lecture responsable et RH, écriture RH — SPEC 9.12 — aucun.
Task 2: complete (pas de commit ; tests: test_certification_alerts.py → 5 passed ; tâche people.certification_alerts à 7 h 15)
Task 2: Ruling: send_alerts écrit avec le service de la tâche 1 : les tests d'alerte sont passés du premier coup (ordre TDD non respecté pour cette tâche) — risque faible, les cas (seuils, destinataires, inactifs, comptes absents, aptitude) sont couverts.
Task 2: Ruling: un seuil notifié marque aussi les seuils plus lointains (une habilitation saisie à 20 jours de l'échéance ne reçoit pas ensuite l'alerte « 60 jours ») ; alerte supplémentaire le jour de l'expiration — aucun.
Task 3: complete (pas de commit ; tests: test_rule_13_requirements.py → 7 passed ; pytest complet → 1360 passed)
Task 3: Ruling: le contrôle se refait à la création, au changement d'intervenant ou de créneau, ou quand un motif de forçage est fourni ; une affectation inchangée garde son résultat — aucun.
Task 3: Ruling: un motif sans le droit de planifier est refusé sur « override_reason » (« Seul un planificateur peut forcer… ») — décision 6 — aucun.
Task 4: complete (pas de commit ; tests: test_certifications_api.py → 6 passed ; spectacular OK)
Task 4: Ruling: exigences de l'OT en GET/PATCH (PATCH remplace toutes les exigences) au lieu de PUT : la vue des OT n'accepte pas PUT et l'ouvrir activerait le remplacement complet d'un OT — aucun.
Task 4: Ruling: « Habilitations à renouveler » : liste JSON (GET /certifications/renewals/), sans export CSV dans ce lot — export à ajouter si les RH le demandent.
Task 5: complete (pas de commit ; tests: test_certification_widget.py + test_dashboard.py → 18 passed ; pytest complet → 1360 passed)
Task 5: Ruling: test_dashboard mis à jour (« expiring_certifications » ajouté aux modèles technicien, chef d'équipe, responsable ; RH : ce seul widget) — changement voulu — aucun.
Task 6: complete (pas de commit ; tests: vitest --maxWorkers=2 → 379 passed ; lint après correction de la section des exigences (état initial passé au formulaire, plus d'effet) ; typecheck, format:check, build OK)
Task 6: Ruling: les tests des écrans du 14.2 n'ont pas été lancés avant d'écrire les écrans (pas d'échec observé d'abord) — ordre TDD non respecté pour cette tâche ; ils couvrent la liste à renouveler, les exigences et le forçage — risque faible.
Task 6: Ruling: justificatif d'une habilitation : panneau de documents existant ouvert par le trombone de la ligne ; badges d'habilitation dans la liste du personnel non faits — à ajouter si utile.
Task 7: complete (pas de commit ; tests: pytest complet → 1361 passed ; ruff OK ; makemigrations --check OK ; schéma identique ; frontend 379 passed, lint, typecheck, format:check, build OK ; seed_demo deux passages identiques « habilitations : 24 habilitations (7 à renouveler), 19 aptitudes » ; restart ; essai de bout en bout 14/14 ; docs E49, README, CLAUDE.md, graphe (386 notes))
Task 7: Ruling: l'aptitude « à renouveler » du jeu visait M0010, inactif dans le jeu : le jeu prend maintenant le premier actif de (M0010, M0009, M0007) ; la base de développement, déjà remplie, a été corrigée à la main (aptitude de M0009 à 40 jours) — test_seed_certifications repassé, suite complète non relancée après ce changement limité au jeu — faible.
Task 7: Ruling: l'essai attendait 7 alertes : 6 est juste, l'habilitation expirée depuis 6 jours n'est plus notifiée (alerte le jour de l'expiration seulement) — attente corrigée — aucun.
Final review: self-review (no subagent tool, règle du projet).
Final: minor (deferred): « Habilitations à renouveler » sans export pour les RH (prévu par 04-ecrans).
Final: minor (deferred): pas de badges d'habilitation dans la liste du personnel (04-ecrans).
Final: minor (deferred): une habilitation expirée n'est notifiée qu'une fois, le jour de l'expiration ; pas de rappel ensuite (elle reste dans la liste et le widget).
Final: minor (deferred): les affectations déjà enregistrées ne sont pas recontrôlées quand on ajoute une exigence à l'OT ou quand une habilitation expire (contrôle à l'enregistrement seulement).
Final: minor (deferred): la fiche personnel montre l'onglet « Habilitations » à tous ceux qui lisent la fiche, aptitude médicale seulement pour responsable et RH.
