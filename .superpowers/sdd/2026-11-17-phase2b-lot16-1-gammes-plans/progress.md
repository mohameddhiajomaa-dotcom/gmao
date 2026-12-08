# SDD ledger — plan: docs/superpowers/plans/2026-11-17-phase2b-lot16-1-gammes-plans.md
Spec: conception existante (02 § 9, 01 § 2.3, 03, 04) ; choix listés dans le plan (décisions 1 à 8).
Setup: pas de dépôt Git (aucun commit) ; exécution native ; lancé le 2026-11-17 (« Lancer lot 16 »).
Pre-flight: T2 consomme les modèles (T1) ; T3 consomme next_due (T2) et l'écouteur de relevés (assets) ; T4 consomme T1–T3 ; T5 consomme WorkOrder.pm_plan (T1) ; T6 consomme T4–T5 ; T7 consomme T1–T3 — cohérent.
Ruling: plan écrit et exécuté sans validation intermédiaire (l'utilisateur a lancé le lot) ; découpage en deux plans (16.1 puis 16.2) — choix à vérifier dans le compte rendu.
Task 1: complete (pas de commit ; tests: apps/preventive/tests/test_job_plans.py → 5 passed ; ruff OK ; makemigrations --check OK)
Task 1: Ruling: les tests du préventif importent les fixtures des OT (preventive/tests/conftest.py : `from apps.work.tests.conftest import *`) — évite de les dupliquer — aucun.
Task 1: Ruling: migration de l'OT renommée 0014_pm_plan ; nouvelle app « preventive » ajoutée à INSTALLED_APPS et MANAGED_APPS — aucun.
Task 2: complete (pas de commit ; tests: test_schedule.py → 6 passed ; ruff OK)
Task 2: Ruling: test corrigé (relevé de 480 → 520 h) : avec un seul relevé sous l'échéance et sans moyenne, l'échéance compteur n'a pas de date et le calendrier l'emporte, ce qui est le comportement voulu — aucun.
Task 2: Ruling: un compteur revenu sous la valeur de réarmement (remise à zéro) repart de zéro pour l'échéance — aucun.
Task 3: complete (pas de commit ; tests: apps/preventive → 17 passed ; ruff OK)
Task 3: Ruling: décision 5 précisée : un OT préventif annulé compte comme une échéance sautée (le calendrier passe à la suivante) au lieu d'être regénéré — l'anti-doublon (plan, échéance) l'impose — si l'utilisateur veut une regénération, il faudra une nouvelle date d'échéance.
Task 3: Ruling: un déclencheur compteur ne génère qu'une fois entre deux réarmements (pas de nouvel OT chaque jour tant que le précédent n'est pas clôturé, même sans « skip_if_open ») — aucun.
Task 3: Ruling: l'OT généré passe directement à « Approuvé » par une écriture du statut et de l'historique (sans transition de workflow, qui exige un utilisateur) puis réserve le kit par le service existant — si un workflow personnalisé exige des contrôles à l'approbation, ils ne s'appliquent pas aux OT générés.
Task 3: Ruling: test corrigé (date de comparaison après annulation) — erreur du test, pas du code — aucun.
Task 4: (tests: test_api.py → 3 passed ; écrits avant le code mais non lancés avant : pas d'échec observé d'abord — risque faible)
Task 4: Ruling: gammes = référentiel de l'organisation (écriture avec un rôle valable sur tous les sites : méthodes ou responsable « tous sites ») ; plans préventifs par site — aucun.
Task 5: (tests: test_widget.py + test_dashboard.py → 16 passed ; modèles méthodes, responsable, chef d'équipe + « pm_this_week »)
Task 4: complete (pytest complet → 1405 passed ; spectacular OK ; makemigrations --check OK)
Task 5: complete (pytest complet → 1405 passed)
Task 6: complete (pas de commit ; tests: vitest --maxWorkers=2 → 386 passed, puis preventive + work-orders → 39 passed après correction (libellé des types d'OT, déclaration i18n) ; lint, format OK ; typecheck OK)
Task 6: Ruling: éditeur de gamme limité à l'en-tête et aux tâches (le kit et les compétences se saisissent par l'API et le jeu) ; éditeur de plan : création avec un déclencheur (calendrier ou compteur) — écran plus simple — à compléter si l'utilisateur veut éditer le kit et plusieurs déclencheurs à l'écran.
Task 6: Ruling: sérialiseurs préfixés (JobPlanTask, JobPlanKit, PMTrigger) — noms de schéma « Task », « Trigger », « Kit » trop génériques — aucun.
Task 7: complete (pas de commit ; tests: pytest complet → 1406 passed ; ruff OK ; makemigrations --check OK ; schéma identique ; frontend 386 passed, lint, typecheck, format:check (après prettier sur PmPlansPage), build OK ; seed_demo : « préventif : 20 gammes, 75 plans préventifs », passages 2, 3 et 4 identiques ; restart ; essai de bout en bout 11/11 ; docs E51, README, CLAUDE.md, graphe (391 notes))
Task 7: Ruling: le premier passage de seed_demo sur une base existante diffère des suivants (le résumé des OT est écrit avant que le préventif génère ses OT) ; à partir du deuxième, identique — même situation qu'au lot 11.1 — aucun.
Task 7: Ruling: l'essai de bout en bout crée un OT par « Générer maintenant » puis libère son kit et le supprime (suppression logique) — base de développement propre — aucun.
Final review: self-review (no subagent tool, règle du projet).
Final: minor (deferred): l'éditeur d'écran ne gère ni le kit ni les compétences de la gamme, ni plusieurs déclencheurs ou la modification d'un plan existant (l'API le permet).
Final: minor (deferred): pas d'aperçu des 5 prochaines échéances ni de l'historique des OT d'un plan (04-ecrans), prévu avec le prévisionnel (16.2).
Final: minor (deferred): un workflow d'OT personnalisé qui ajoute des contrôles à l'approbation ne s'applique pas aux OT générés (statut écrit directement).
Final: minor (deferred): la génération quotidienne parcourt tous les plans actifs (environ trois requêtes par plan) — à surveiller au-delà de quelques milliers de plans.
