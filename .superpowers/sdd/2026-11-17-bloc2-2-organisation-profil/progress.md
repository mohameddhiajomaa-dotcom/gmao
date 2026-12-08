# SDD ledger — plan: docs/superpowers/plans/2026-11-17-bloc2-2-organisation-profil.md
Task 1: complete (pas de commit ; RED vu (404, 5 échecs) ; tests: test_employee_organisation → 5 passed ; ruff OK)
Task 1: Ruling: `/me/` n'expose pas `employee` — `GET /employees/me/` existe déjà et alimente « Ma fiche » — aucun.
Task 1: Ruling: une fiche hors de portée → 404 (comme la fiche elle-même), pas 403 — même règle que `retrieve` — aucun.
Task 2: complete (pas de commit ; RED vu (onglet absent, 3 échecs) ; tests: organisation.test (3) → passed ; suite frontend 430 passed ; tsc, eslint, prettier OK ; backend people 148 passed, ruff, schéma OK)
Task 2: Ruling: pas d'entrée « Mon profil » ajoutée — « Ma fiche » existe déjà dans le menu utilisateur (lot 5) et ouvre la fiche liée — aucun.
Task 2: Ruling: un membre ou collaborateur hors de portée du lecteur est affiché par son nom sans lien (`readable` faux), pas masqué — l'organisation de son équipe reste lisible sans ouvrir d'autres fiches — un technicien voit les noms de son équipe (déjà visibles sur le planning).
Final: e2e technicien (`technicien@demo.gmao`) : /employees/me/ puis /organisation/ → « Maintenance Sfax », « Équipe mécanique » (Hichem Jlassi, 5 membres), N+1, calendrier « Maintenance 2×8 », poste AM du jour.
Final review: self-review (no subagent tool — règle du projet).
Final: minor (deferred): `organisation_of` lit `visible_employees` en entier pour calculer `readable` (une requête d'identifiants ; à restreindre aux personnes citées si l'organisation grandit).
