# Bloc 4.1 « Widgets et indicateurs sur mesure » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Chacun crée ses widgets (source + filtre sur mesure + affichage), visibles sur l'accueil et sur la page Indicateurs.

**Architecture:** modèle `analytics.CustomWidget` ; module `apps/analytics/custom.py` : registre des sources (queryset limité au périmètre de l'utilisateur), calcul (Nombre, Répartition, Évolution, Liste) à partir du schéma du moteur de filtres ; API `/custom-widgets/` ; l'accueil les traite comme des cartes `custom:<id>`.

**Tech Stack:** Django 5 + DRF, React + TypeScript, Recharts, TanStack Query, Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-11-19-bloc4-accueil-indicateurs-design.md` (choix 1 à 4, 9 pour « Mes indicateurs »).

## Global Constraints

- i18n FR/EN ; aucun commit ; commandes backend dans Docker.
- Un widget calcule avec les droits de celui qui le regarde, jamais de l'auteur.

## Review Focus

1. Un widget partagé ouvert par un utilisateur limité à un site ne montre que ce site.
2. Un filtre devenu invalide (valeur supprimée, champ retiré) : la carte affiche un message, pas une erreur 500.
3. Regroupement sur un champ vide (OT sans équipe) : une barre « (vide) ».
4. Somme d'un champ numérique sur une source vide : 0, pas « null ».
5. Un widget supprimé disparaît de l'accueil sans casser la vue qui le citait.

---

### Task 1: Modèle, sources et calcul

**Files:** `backend/apps/analytics/models.py` (+ `CustomWidget`), migration `analytics/0003_custom_widget.py`, `backend/apps/analytics/custom.py`, test `backend/apps/analytics/tests/test_custom_widgets.py`

`CustomWidget(BaseModel)` : `organisation`, `owner` (User), `name` (80), `resource` (choix : work_orders, work_requests, assets, items, stock, pm_plans), `where` (JSON, arbre), `display` (COUNT, BREAKDOWN, TREND, LIST), `group_by` (clé de champ, vide), `date_field` (clé de champ, vide), `measure` (COUNT, SUM, AVG), `measure_field` (clé, vide), `months` (6, 12, 24), `is_shared`, `on_home`, `on_indicators`.
`custom.compute(widget, user) -> {total, values:[{key,label,value}], series:[{month,value}], items:[{id,code,label,link}], unit}` ; `custom.validate(data)` (champs connus du schéma, types : regroupement sur choice / ref, date sur date / datetime, mesure sur number).

- [ ] Tests : Nombre et somme ; Répartition avec « (vide) » ; Évolution sur 12 mois ; Liste ; périmètre (utilisateur d'un seul site) ; validation (regroupement sur un champ texte refusé).

### Task 2: API

**Files:** `backend/apps/analytics/api/custom.py`, `config/api_v1.py`, test `test_custom_widgets_api.py`

`/custom-widgets/` (liste : les miens + partagés ; création ; modification et suppression par l'auteur) ; `POST /custom-widgets/preview/` (définition → données, sans enregistrer) ; `GET /custom-widgets/{id}/data/`. Accueil : `layout_for` ajoute `custom:<id>` (on_home, miens ou partagés) ; `GET /dashboard/widgets/custom:<id>/` renvoie les données du widget ; un code inconnu est ignoré.

- [ ] Tests : un autre utilisateur ne modifie pas ; partagé visible ; aperçu ; filtre invalide → 400 lisible ; la carte apparaît masquée puis visible dans la disposition.

### Task 3: Éditeur et carte

**Files:** `frontend/src/features/custom-widgets/{api.ts,WidgetEditor.tsx,CustomWidgetBody.tsx}`, `home/WidgetCard.tsx`, `home/HomePage.tsx` (« + Créer un widget » en mode Personnaliser), test `custom-widgets.test.tsx`

Éditeur : nom, source, filtre (bouton qui ouvre le constructeur du bloc 6.3 sur la source), affichage (4 tuiles), champs selon l'affichage (regroupement, date, mois), mesure, cases accueil / indicateurs / partager, aperçu en direct (`preview`), Enregistrer.
Carte : Nombre en grand ; Répartition en barres horizontales ; Évolution en courbe ; Liste ; « Modifier » et « Supprimer » pour l'auteur.

- [ ] Tests : création avec aperçu puis enregistrement ; la carte d'accueil d'un widget s'affiche (barres) ; suppression.

### Task 4: Page Indicateurs « Mes indicateurs »

**Files:** `frontend/src/features/kpis/KpiPage.tsx`, test `kpi-page.test.tsx`

Section « Mes indicateurs » : widgets `on_indicators` en grille, « + Nouvel indicateur » (même éditeur, case indicateurs cochée).

- [ ] Test : la section liste un indicateur et ouvre l'éditeur.

### Task 5: Vérification, écart E67
