# Bloc 2.2 « Organisation dans le profil » — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (exécution native, choix de l'utilisateur). Pas de commit (le dossier n'est pas un dépôt Git).

**Goal:** la fiche du personnel montre où la personne se situe (site, service, équipe, chef d'équipe, N+1, collaborateurs, poste, métiers, calendrier et poste du jour) ; l'utilisateur ouvre sa propre fiche par « Mon profil ».

**Architecture:** sélecteur `people.selectors.organisation.organisation_of(employee, viewer)` ; action `GET /employees/{id}/organisation/` ; onglet `features/employees/OrganisationTab.tsx` ; entrée de menu dans `components/layout/Topbar.tsx`.

**Tech Stack:** Django 5/DRF, React/TS, MSW/Vitest.

**Spec:** `docs/superpowers/specs/2026-11-17-bloc2-couts-personnel-design.md` (choix 7 et 8).

## Global Constraints

- Mêmes règles que le plan 2.1 ; écart E56 (partie 2) ; aucune donnée sensible (contact d'urgence, taux, aptitude) dans la réponse.
- Les personnes citées (membres, collaborateurs, N+1) sont filtrées par `visible_employees(viewer)` : on ne révèle pas une fiche qu'on ne peut pas lire, seulement son nom si elle est N+1 ou chef d'équipe.

## Review Focus

1. Personne sans équipe, sans service ou sans N+1 : sections vides lisibles (« Aucune équipe »), pas d'erreur.
2. Technicien sur sa propre fiche : voit son équipe et son chef ; membres limités à ce qu'il peut lire.
3. Membre inactif ou supprimé logiquement : absent de la liste des membres.
4. Jour sans poste (repos, absence) : « Repos » ou « Absent (congé) » au lieu du poste.
5. Compte sans fiche liée : pas d'entrée « Mon profil ».

---

### Task 1: API d'organisation

**Files:** `people/selectors/organisation.py`, `people/api/employees.py` (action `organisation`, même droit de lecture que la fiche), sérialiseur `EmployeeOrganisationSerializer` ; tests `people/tests/test_employee_organisation.py`.

**Interfaces — Produces:** `GET /employees/{id}/organisation/` → `{site: {id, code, name}, department: {id, name, head: Person | null} | null, team: {id, name, leader: Person | null, members: Person[]} | null, manager: Person | null, reports: Person[], job_title: str | null, trades: [{name, is_primary, category}], category, calendar: {name} | null, today: {kind: "SHIFT" | "OFF" | "ABSENT", shift_code, start, end, absence_kind} }` ; `Person = {id, full_name, employee_number, readable: bool}` ; `/me/` expose `employee` (id ou `null`).

- [ ] Tests : chaîne complète (service et son responsable, équipe, chef, 3 membres actifs sans l'inactif, N+1, 2 collaborateurs directs) ; poste du jour d'après le calendrier ; absence du jour → `ABSENT` ; technicien sur sa fiche → 200, sur une autre → 403 ; `readable` faux pour un membre hors de sa portée ; `/me/` donne l'id de la fiche liée.
- [ ] Échouer, implémenter, passer ; schéma et `npm run api:types`.

### Task 2: Onglet « Organisation » et « Mon profil »

**Files:** `features/employees/OrganisationTab.tsx` (cartes : Rattachement — site, service, responsable du service ; Équipe — chef, membres en puces ; Hiérarchie — N+1, collaborateurs directs ; Métier — poste, métiers, catégorie ; Aujourd'hui — calendrier, poste ou repos ; noms cliquables seulement si `readable` ; lien « Voir dans l'organigramme » vers `/org-chart?focus=<id>`), `EmployeePage.tsx` (onglet après « Général »), `OrgChartPage.tsx` (paramètre `focus` : déplie et met en évidence la personne), `components/layout/Topbar.tsx` (« Mon profil » si `me.employee`), i18n ; README (parcours) ; tests `features/employees/organisation.test.tsx`.

- [ ] Tests : onglet affiche équipe, chef, N+1, poste du jour ; sections vides libellées ; nom non lisible sans lien ; « Mon profil » présent avec fiche liée et absent sinon ; organigramme centré sur `focus`.
- [ ] Échouer, implémenter, passer ; vérifications complètes, e2e (technicien : « Mon profil » → onglet Organisation).
