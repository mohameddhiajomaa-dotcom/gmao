# Lot 28.2 « Écrans de la santé » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** onglet « Santé » de la fiche machine, page « Santé des machines » (matrice), santé dans la fiche résumée du plan d'usine, lien du widget.

**Architecture:** `frontend/src/features/health/` (`api.ts`, `HealthTab.tsx`, `HealthPage.tsx`, `HealthBadge.tsx`) ; route `/health` ; entrée de menu ; onglet de `AssetPage` ; ligne « Santé » du panneau du plan d'usine (le serveur ajoute `health` aux machines du plan) ; `WidgetCard`.

**Spec:** `docs/superpowers/specs/2026-11-22-lot28-sante-machines-design.md` (choix 2, 3, 6, 7).

## Global Constraints

- Couleurs : rouge < 40, ambre < 70, vert sinon ; libellés FR/EN de toutes les bandes (test des libellés étendu).
- Tests d'écran écrits et vus rouges **avant** les écrans.

### Task 1: Onglet Santé et page de la matrice

- [ ] Tests (rouges) : `health-tab.test.tsx` (score, bande, quatre composantes avec explications, composante « mesures » absente expliquée), `health-page.test.tsx` (matrice 3 × 3, clic sur A-rouge → liste, lien vers la fiche), `home-4` (lien du widget).
- [ ] Implémenter ; verts.

### Task 2: Plan d'usine

- [ ] Test (rouge) : la fiche résumée d'une machine affiche « Santé : 42 » coloré.
- [ ] Backend : `health` (score, bande) dans les machines du plan (un calcul par lot) ; front ; verts.
- [ ] Vérification complète, documentation (README, `00-synthese` E83, `02`, `03`, `04`, CLAUDE.md).
