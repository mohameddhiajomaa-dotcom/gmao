# Lot 25.1 « Analyses de stock et KPI avancés » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** analyses de stock de SPEC 10.7 et KPI de SPEC 14 encore absents, selon 02 § 18.

**Architecture:** `analytics/services/advanced.py` (part du préventif partagée, réalisation des PM, backlog en semaines, ponctualité fournisseurs) ; `inventory/services/analyses.py` (valeur, rotation, taux de service, ruptures, ABC × criticité, dormant, obsolètes) ; `GET /kpis/advanced/`, `GET /stock-analyses/` ; Stock › « Analyses », cartes de la page Indicateurs.

**Tech Stack:** Django 5 + DRF, pytest ; React + TS, Vitest + MSW.

**Spec:** `docs/superpowers/specs/2026-11-22-lot25-analyses-kpi-rapports-cartes-design.md` (choix 1 à 11).

## Global Constraints

- Formules de 02 § 18 ; aucune seconde définition d'un calcul existant (valorisation, classification 11.1, ponctualité 10.2, capacité du planning, pannes).
- Coûts de main-d'œuvre jamais exposés à qui ne les voit pas (E56) ; portée par site (règle 18).
- Aucun commit Git ; commandes backend dans Docker.

## Review Focus

- Amélioratif / sécurité pointés : hors de la part du préventif.
- Sortie qui résout une rupture : pas « servie immédiatement ».
- PM réalisé le samedi de sa semaine d'échéance, plan mensuel : dans la tolérance.
- Article jamais sorti mais reçu récemment : dormant.
- Site sans calendrier : backlog en semaines nul (capacité 0), pas d'erreur.

---

### Task 1: KPI avancés

**Files:** Create `backend/apps/analytics/services/advanced.py` ; Modify `backend/apps/analytics/team_indicators.py` (utilise la part partagée), `backend/apps/analytics/api/views.py` (`advanced`) ; Test `backend/apps/work/tests/test_kpi_advanced.py`.

**Interfaces — Produces:** `preventive_split(entries) -> dict(preventive_hours, corrective_hours, preventive_share)` ; `pm_completion(scope) -> dict(due, on_time, rate)` ; `backlog_weeks(user, site_ids) -> dict(remaining_hours, weekly_capacity, weeks)` ; `supplier_on_time(site_ids, end) -> dict(received, on_time, rate)` ; `GET /kpis/advanced/` (filtres des KPI).

- [ ] Tests RED : part avec un OT amélioratif ; PM à temps / hors tolérance / samedi de la semaine ; backlog ; ponctualité ; indicateurs d'équipe recalculés.
- [ ] Code ; vert.

### Task 2: Analyses de stock

**Files:** Create `backend/apps/inventory/services/analyses.py`, `backend/apps/inventory/api/analyses.py` ; Test `backend/apps/work/tests/test_stock_analyses.py`.

**Interfaces — Produces:** `stock_value(site_ids) -> Decimal` ; `rotation(site_ids, end) -> dict(issued_value, average_value, rate)` ; `service_rate(site_ids, start, end) -> dict(requested, served, rate, by_criticality[])` ; `stockouts(site_ids, start, end) -> list` ; `abc_criticality(site_ids) -> list[cell]` ; `dormant(site_ids, months, today) -> list` ; `obsolete(site_ids) -> list` ; `GET /stock-analyses/?site=&months=` (tout en un).

- [ ] Tests RED avec chiffres exacts ; code ; vert ; temps mesuré sur la base de développement.

### Task 3: Écrans

**Files:** Create `frontend/src/features/stock/AnalysesPage.tsx`, `frontend/src/features/kpis/AdvancedCards.tsx` ; Modify StockNav, router, KpiPage, locales ; Test `frontend/src/features/stock/analyses.test.tsx`.

- [ ] Tests Vitest ; code ; tsc, eslint.
