# Lot 25.2 « Rapports PDF et Excel » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** catalogue de rapports exportés en PDF ou Excel en tâche de fond, avec notification (SPEC 14, 04 § 3.13).

**Architecture:** `core.ReportExport` ; `analytics/reports/` (catalogue, un module par rapport : données → PDF WeasyPrint et Excel openpyxl, à partir des services existants) ; tâche Celery `analytics.generate_report` (droits du demandeur) ; notification `REPORT_READY` ; téléchargement réservé au demandeur ; nettoyage quotidien ; écran « Rapports ».

**Tech Stack:** Django 5 + DRF, Celery, WeasyPrint, openpyxl ; React + TS, Vitest + MSW.

**Spec:** `docs/superpowers/specs/2026-11-22-lot25-analyses-kpi-rapports-cartes-design.md` (choix 12).

## Global Constraints

- Mêmes droits et même masquage que les écrans (E56) ; paramètres validés (site parmi les siens, machine visible).
- Fichier jamais servi publiquement ; expiration 7 jours.
- Aucun commit Git.

## Review Focus

- Technicien qui demande le rapport mensuel : coûts de main-d'œuvre masqués dans le PDF et l'Excel.
- Magasinier qui demande un rapport fournisseurs : refusé.
- Autre utilisateur qui télécharge le fichier : 404.
- Échec du rendu : statut « échec », message, notification.
- Rapport expiré : fichier effacé, téléchargement 410.

---

### Task 1: Modèle, catalogue, tâche, API

**Files:** Create `backend/apps/core/models/reports.py` (migration core), `backend/apps/analytics/reports/{__init__,catalogue,render}.py`, `backend/apps/analytics/api/reports.py`, `backend/apps/analytics/tasks.py` ; Modify notifications (`REPORT_READY`), settings (planification du nettoyage) ; Test `backend/apps/work/tests/test_reports.py`.

**Interfaces — Produces:** `ReportExport(organisation, user, report_code, params, file_format, status, file, error, finished_at, expires_at)` ; `catalogue.available(user) -> list[Report]` ; `catalogue.build(report, user, params, file_format) -> (bytes, filename)` ; `GET /reports/`, `POST /reports/{code}/export/`, `GET /report-exports/`, `GET /report-exports/{id}/download/`.

- [ ] Tests RED (droits, masquage, propriétaire, échec, expiration) ; code ; vert.

### Task 2: Les cinq rapports

**Files:** Create `backend/apps/analytics/reports/{maintenance,machine,stock,suppliers,costs}.py`, gabarit `backend/templates/reports/base.html`.

- [ ] Tests : chaque rapport en PDF (%PDF) et en Excel (feuilles attendues) ; code ; vert.

### Task 3: Écran « Rapports »

**Files:** Create `frontend/src/features/reports/{api.ts, ReportsPage.tsx, reports.test.tsx}` ; Modify router, Sidebar, locales.

- [ ] Test Vitest (paramètres, demande, téléchargement d'un rapport prêt) ; code.
