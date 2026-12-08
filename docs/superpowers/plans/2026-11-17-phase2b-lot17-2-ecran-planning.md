# Lot 17.2 « Écran Planning » — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (exécution native). Pas de commit.

**Goal:** l'écran Planning (04 § 3.7) : backlog à glisser, Gantt par personne et par équipe, calendrier, panneau des candidats, forçage motivé, liste « à réaffecter », graphique charge / capacité ; jeu de démonstration planifié.

**Architecture:** `features/planning/` ; FullCalendar 6.1.22 (`@fullcalendar/react`, `core`, `daygrid`, `timegrid`, `interaction`, `resource`, `resource-timeline`), clé `CC-Attribution-NonCommercial-NoDerivatives` (E5) ; Recharts pour le graphique ; API du lot 17.1.

**Spec:** `docs/superpowers/specs/2026-11-17-lot17-planning-affectation-design.md`.

## Review Focus

1. Dépôt refusé par la règle 13 : la fenêtre de forçage s'ouvre (planificateur) ou un message clair (chef d'équipe) ; l'événement revient à sa place.
2. Avertissements (absence, métier) affichés après un dépôt réussi.
3. Chef d'équipe : seul son équipe dans le Gantt.
4. Écran étroit : backlog au-dessus du planning.
5. Aucune donnée : planning vide sans erreur.

---

### Task 1: Écran Planning

**Files:** `features/planning/{api.ts, PlanningPage.tsx, BacklogPanel.tsx, PlanningCalendar.tsx, CandidatesDialog.tsx, OverrideAssignDialog.tsx, LoadCapacityChart.tsx, planning.test.tsx}`, `router.tsx` (`/planning`), `Sidebar.tsx`, locales, `WidgetCard` (backlog → `/planning`), `package.json`.

- [ ] Tests : backlog listé avec heures et métiers ; panneau des candidats (qui remplit tout, manques, « Affecter » envoie le dépôt) ; forçage motivé après un 400 de la règle 13 ; liste « à réaffecter » ; tableau de charge / capacité (repli accessible du graphique) ; Gantt affiche les affectations de la période.
- [ ] Échouer, implémenter, passer ; lint, types, format, build.

### Task 2: Jeu, documentation, vérifications

**Files:** `work/seed_planning.py` (`seed_planning(org)` enregistré après le préventif), `work/tests/test_seed_planning.py`, docs E53, § 5.4, 03, 04, README, CLAUDE.md, graphe ; essai de bout en bout.

- [ ] Test du jeu (idempotent, affectations planifiées cette semaine et la suivante, backlog non vide, une affectation à réaffecter, aucun e-mail) ; échouer, implémenter, passer.
- [ ] Vérifications complètes, seed ×2, redémarrage, e2e.
