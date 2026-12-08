# Lot 26.4 « Widgets de la phase 3 et livraison 3 » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** les widgets de la phase 3 qui manquent, un jeu de démonstration prêt pour l'application terrain, la documentation de fin de phase 3 et la vérification complète.

**Architecture:** widgets au format commun (`base._result`, `_value`, `_item`) dans `analytics/widgets_phase3.py`, ajoutés au registre et aux modèles par rôle ; jeu : OT du jour et de la semaine du technicien de démonstration ; documentation : README, `00-synthese` (E81, § 5.5), `01`, `03`, `04`, CLAUDE.md.

**Tech Stack:** Django, React, pytest, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-22-lot26-pwa-hors-ligne-livraison-3-design.md` (choix 16, 17).

## Global Constraints

- Widgets : mêmes droits que la liste correspondante (incidents : `work.view_safetyincident` ; AMDEC : `reliability.view_fmea`) et cloisonnement par site.
- Jeu rejouable : deux passages de `seed_demo` sans changement.

## Review Focus

1. Un utilisateur sans le droit ne voit ni le widget ni ses lignes.
2. Le technicien de démonstration a au moins 3 OT à faire aujourd'hui ou cette semaine, dont un avec consignation et un avec pièces.
3. Le README décrit comment essayer le hors-ligne (HTTPS ou `localhost`, application construite).

---

### Task 1: Widgets « Incidents à traiter » et « Actions AMDEC »

**Files:**
- Create: `backend/apps/analytics/widgets_phase3.py`
- Modify: `backend/apps/analytics/widgets.py` (registre, `ROLE_DEFAULTS` : `open_incidents` pour hse, maintenance_manager, management ; `fmea_actions` pour maintenance_manager, planner), front (liens « Voir tout » et lignes : incidents → `/safety/incidents`, AMDEC → `/reliability/fmeas/$id`), locales
- Test: `backend/apps/analytics/tests/test_widgets_phase3.py` (ou dossier de tests existant), `frontend/src/features/home/home-3.test.tsx`

- [ ] **Step 1: tests (rouges)** : `open incidents: open and in progress, most severe first, site scoped`, `fmea actions: not done, overdue first, owner shown`, `without the right the widget is absent`, `role defaults include them`, front `cards link to the lists`.
- [ ] **Step 2:** FAIL ; **Step 3:** implémenter ; **Step 4:** verts. Vérifier que les accueils sécurité sont déjà dans « Habilitations à renouveler » ; sinon, consigner.

### Task 2: Jeu de démonstration terrain

**Files:**
- Modify: le module de jeu des OT (`backend/apps/work/seed*.py`), test de jeu associé

- [ ] **Step 1: test (rouge)** : `technician has work for today and this week` (≥ 3 OT ouverts du technicien de démonstration prévus entre aujourd'hui et J+7, dont un avec consignation et un avec pièces stockées disponibles) — seulement si le jeu actuel ne le fait pas déjà (constater d'abord).
- [ ] **Step 2:** compléter le jeu ; `seed_demo` deux fois sans changement.

### Task 3: Livraison 3

**Files:**
- Modify: `README.md`, `docs/conception/00-synthese.md`, `01-architecture.md`, `03-api.md`, `04-ecrans.md`, `CLAUDE.md`

- [ ] **Step 1:** README : récapitulatif de la phase 3 par lot (20 à 26), parcours par rôle, application terrain (installer, hors-ligne, HTTPS), ce qui reste (phase 4, questions ouvertes, petits défauts reportés).
- [ ] **Step 2:** E81 dans `00-synthese` (+ § 5.5 « Livré le … » et « Phase 3 livrée »), notes dans `01` § 6, `03` § 20, `04` § 4 et § 3.1 ; CLAUDE.md.
- [ ] **Step 3:** vérification complète : suite backend, suite front, `tsc -b`, `eslint`, `prettier --check`, `npm run build`, `makemigrations --check`, schéma, `migrate`, `seed_demo` ×2, essai à blanc de la synchro sur la base de développement (transaction annulée).
