# Bloc 1.2 « Analyses des défaillances » — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (exécution native). Pas de commit.

**Goal:** historique des pannes et défaillances par machine, Pareto par mode, taux de défaillances classées, widget « Défaillances à classer », jeu de démonstration.

**Architecture:** `analytics` : définition des défaillances élargie (codées ou à classer), `analytics/failures.py` (liste, Pareto, taux) ; API sous `/kpis/` ; onglet « Défaillances » de la fiche machine ; widget d'accueil.

**Spec:** `docs/superpowers/specs/2026-11-17-bloc1-defaillances-design.md` (choix 5 à 8).

## Global Constraints

- Mêmes règles que le plan 1.1 ; écart E55.

## Review Focus

1. Correctif ouvert : dans l'historique de la machine (« en cours »), pas dans le Pareto ni le MTBF.
2. Composant défaillant : compté pour sa machine.
3. Sans défaillance : taux de classement vide, pas 0 %.
4. Période sans données : Pareto vide sans erreur.
5. Lecture limitée aux sites lisibles (`work.view_workorder`).

---

### Task 1: Analyses (backend)

**Interfaces — Produces:** `analytics.failures.history(scope) -> list[dict]` (`work_order, code, title, state, start, end, downtime_hours, symptom, mode, mode_code, cause, remedy, component_code, to_classify, observed, production_loss`) ; `pareto(scope, by="count"|"downtime") -> list[{mode, code, count, downtime_hours}]` (« À classer » en ligne à part) ; `classified_rate(scope) -> float | None` ; API `GET /kpis/failures/` (`site`, `asset`, `location`, `from`, `to`) → `{rows, pareto, classified_rate, to_classify}` ; résumé `/kpis/summary/` + `classified_rate`.

- [ ] Tests : défaillance « à classer » comptée dans le nombre de défaillances ; Pareto (deux fuites, une vibration, une à classer) ; taux 75 % ; correctif ouvert dans l'historique seulement ; composant rattaché à sa machine ; lecteur d'un autre site → 403.
- [ ] Échouer, implémenter, passer.

### Task 2: Écrans, widget, jeu

**Files:** `features/assets/FailuresTab.tsx` (onglet « Défaillances » : période, tableau, Pareto Recharts, repli tableau accessible), `features/kpis/KpiPage.tsx` (Pareto par mode, taux classées), `analytics/widgets.py` (`failures_to_classify` : responsable et méthodes ; lien `/failures/to-classify`), `work/seed_failures.py` (symptômes sur les DI, synonymes, trois défaillances « à classer ») enregistré après le planning ; docs E55 ; essai de bout en bout.

- [ ] Tests : onglet affiche les lignes et le Pareto ; page Indicateurs affiche le taux ; widget ; jeu idempotent (trois à classer, synonymes de « Fuite (graisse, huile) »).
- [ ] Échouer, implémenter, passer ; vérifications complètes, seed ×2, redémarrage, e2e.
