# Lot 18.2 « Paramètres réels, alertes et programmes automates » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Relevés réels comparés à la référence (recette ou valeur de base), alerte et DI en option ; programmes automates versionnés avec sauvegarde.

**Architecture:** `ParameterReading`, `ControllerProgram` dans `apps/assets/models/parameters.py` ; services `apps/assets/services/readings.py`, `programs.py` ; API ; sections « Relevés » et « Programmes » de l'onglet.

**Spec:** même conception (choix 4, 5, 8).

## Review Focus

1. Relevé exactement sur la tolérance : dans la tolérance.
2. Paramètre sans tolérance : jamais hors tolérance.
3. Import CSV avec une ligne fausse : rapport par ligne, les bonnes enregistrées.
4. Paramètre « alerte et DI » hors tolérance deux fois de suite : une seule DI ouverte.
5. Sauvegarde d'un programme : empreinte calculée, la version précédente du même appareil n'est plus « en service ».

---

### Task 1: Modèles et migration (`assets/0013_lot18_readings_programs.py`)
### Task 2: Services relevés (référence, tolérance, alerte, DI), import CSV ; programmes (empreinte, en service). Tests `test_readings_programs.py`.
### Task 3: API (`/parameters/{id}/readings/`, `/assets/{id}/parameter-readings/import/`, `/assets/{id}/programs/`).
### Task 4: Écrans (relevés et pastilles, import, programmes) ; tests.
### Task 5: Démonstration, vérification, écart E71, README, CLAUDE.md.
