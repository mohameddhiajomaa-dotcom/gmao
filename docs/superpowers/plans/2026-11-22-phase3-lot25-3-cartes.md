# Lot 25.3 « Carte des sites et cartes de chaleur » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** carte géographique des sites (SPEC 4.2) et carte de chaleur des pannes et des coûts par zone du plan d'usine (SPEC 4.3).

**Architecture:** `GET /sites/map/` (app `analytics`, lit sites, machines, OT, KPI) ; `GET /floor-plans/{id}/heatmap/` (point dans polygone sur les positions actuelles) ; page « Carte des sites » (react-leaflet, tuiles OSM) ; calque « Carte de chaleur » du plan d'usine ; livraison du lot.

**Tech Stack:** Django 5 + DRF ; React + TS, react-leaflet 5, Vitest + MSW.

**Spec:** `docs/superpowers/specs/2026-11-22-lot25-analyses-kpi-rapports-cartes-design.md` (choix 13 à 15).

## Global Constraints

- Disponibilité et pannes par les fonctions des KPI ; coûts sans main-d'œuvre pour qui ne la voit pas.
- Sites de l'utilisateur seulement.
- Aucun commit Git.

## Review Focus

- Site sans coordonnées : listé à côté, pas d'erreur.
- Zone sans machine : 0, pas d'erreur ; polygone dégénéré : ignoré.
- Machine posée hors de toute zone : comptée nulle part.
- Utilisateur sans accès au site du plan : 404.
- Technicien : carte de chaleur des coûts sans main-d'œuvre.

---

### Task 1: API des cartes

**Files:** Create `backend/apps/analytics/services/maps.py`, `backend/apps/analytics/api/maps.py` ; Modify `config/api_v1.py`, `apps/assets/api/floor_plans.py` (action `heatmap`) ; Test `backend/apps/work/tests/test_maps.py`.

- [ ] Tests RED ; code ; vert.

### Task 2: Écrans

**Files:** Create `frontend/src/features/maps/{api.ts, SitesMapPage.tsx, sites-map.test.tsx}` ; Modify floor-plans (calque), router, Sidebar, locales.

- [ ] Tests Vitest ; code.

### Task 3: Livraison du lot 25

- [ ] E80, § 5.5, notes 02/03/04, README, CLAUDE.md ; vérification complète (pytest seul, Vitest seul, statiques, seed ×2, essai à blanc : un rapport produit pour un technicien avec masquage, la carte des sites, une carte de chaleur).
