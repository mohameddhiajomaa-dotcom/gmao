# SDD ledger — plan: docs/superpowers/plans/2026-11-17-bloc1-2-analyses-defaillances.md
Lancé le 2026-11-17 (« Oui c'est ça (responsable maintenance + méthode), commencer le développement »).
Task 1: complete (pas de commit ; constaté le 2026-11-17 : `analytics/services/failure_analysis.py`, `GET /kpis/failures/`, `classified_rate` ; registre non tenu pendant l'exécution, complété après coup)
Task 2: complete (pas de commit ; `FailuresTab.tsx`, `FailurePareto.tsx`, widget, `work/seed_failures.py`, E55 consigné)
Vérification du 2026-11-17 : backend failure_analysis + failure_triage + seed_failures + closure → 28 passed ; frontend failures-tab + kpi-page + closure → 14 passed.
Final: suite backend complète 2026-11-17 : ruff, format, makemigrations --check, schéma OK, 1486 passed (41 min).
Final: correction : `seed_failures` mettait à jour le symptôme DI par DI avec une jointure DI → OT (≈ 5 s par requête sur une base aux statistiques périmées) ; une mise à jour par symptôme, par identifiants ; test_seed_failures → 1 passed.
Final: jeu ×2 identique (SEED_IDEMPOTENT ; « défaillances : 3 à classer, 66 DI avec symptôme ») ; redémarrage ; e2e : /kpis/failures/ 37 lignes, Pareto, taux 87,5 %, file à classer 3 (« Dégagement d'huile au pied du vérin »…), technicien 403, frontend 200.
