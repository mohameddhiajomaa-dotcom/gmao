# Bloc 4.2 « Vues, cartes et indicateurs mieux présentés » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Vue de mon rôle masquable et rétablissable, vue d'arrivée, annulation d'une suppression, cartes plus lisibles, barre de filtre, courbes et tableaux des indicateurs.

**Architecture:** `DashboardLayout` gagne `hide_role_view` ; `DashboardView` gagne `is_home` ; restauration d'une vue supprimée par recréation (le client garde nom et cartes). Front : `ViewsBar` en menu, grille des cartes, `KpiFilterBar`, tableaux triables.

**Spec:** `docs/superpowers/specs/2026-11-19-bloc4-accueil-indicateurs-design.md` (choix 5 à 9).

## Global Constraints

- i18n FR/EN ; aucun commit ; commandes backend dans Docker.

## Review Focus

1. Masquer la vue de mon rôle sans vue nommée : refusé (il faut une vue de repli).
2. Supprimer la vue d'arrivée : l'accueil retombe sur la vue de mon rôle (ou la première vue).
3. « Annuler » après suppression recrée la vue avec les mêmes cartes et filtres.
4. Tri d'un tableau sur une colonne vide : les lignes sans valeur en dernier.
5. Période personnalisée incomplète : les indicateurs gardent la période précédente.

---

### Task 1: API des vues (masquer, rétablir, vue d'arrivée)

**Files:** `backend/apps/analytics/models.py`, migration `analytics/0004_views_home.py`, `services/dashboard.py`, `api/dashboard.py`, test `tests/test_dashboard_views_bloc4.py`

`PUT /dashboard/role-view/ {hidden: bool}` (refus 400 sans vue nommée) ; `PUT /dashboard/views/{id}/` accepte `is_home` (une seule à la fois) ; au chargement de l'accueil, si l'utilisateur n'a pas de vue active choisie dans la session… la vue d'arrivée devient active à la connexion (`POST /dashboard/arrive/` appelé une fois par session par le front) ; `GET /dashboard/` renvoie `role_view_hidden` et `is_home` par vue.

- [ ] Tests : masquer refusé sans vue ; masquer puis rétablir ; une seule vue d'arrivée ; arrivée active la vue marquée.

### Task 2: Barre des vues et cartes

**Files:** `frontend/src/features/home/{ViewsBar.tsx,HomePage.tsx,WidgetCard.tsx,dashboard-api.ts}`, tests `home-views.test.tsx`, `home.test.tsx`

Menu des vues (étoile « Ouvrir à l'arrivée », « Supprimer la vue de mon rôle », « Rétablir la vue de mon rôle ») ; suppression d'une vue avec « Annuler » (10 s) ; grille `md:grid-cols-2 xl:grid-cols-3` ; chiffre principal en tête de carte ; actions de carte dans « ⋯ ».

- [ ] Tests : masquer / rétablir la vue de mon rôle ; « Annuler » recrée la vue ; étoile envoie `is_home`.

### Task 3: Indicateurs — filtre, courbes, tableaux

**Files:** `frontend/src/features/kpis/{KpiPage.tsx,KpiFilterBar.tsx,CostsChart.tsx,FailurePareto.tsx,SortableTable.tsx}`, test `kpi-page.test.tsx`

Barre de filtre en pastilles et phrase de résumé ; aires empilées avec total ; Pareto avec cumul en % ; tableaux triables, barre de proportion, total en pied.

- [ ] Tests : bouton de période met à jour l'adresse ; tri du tableau des machines ; total en pied.

### Task 4: Vérification, écart E68, README, CLAUDE.md
