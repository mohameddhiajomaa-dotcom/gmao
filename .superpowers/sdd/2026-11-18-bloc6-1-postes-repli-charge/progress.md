# SDD ledger — plan: docs/superpowers/plans/2026-11-18-bloc6-1-postes-repli-charge.md
Spec: docs/superpowers/specs/2026-11-18-bloc6-planning-design.md (validée le 2026-11-18 ; seuils 60 % / 75 % fixés par l'utilisateur)
Execution: native (pas de dépôt Git : pas de commit, BASE sans objet)
Pre-flight: T1 produit `shifts`/`loads` (types générés) consommés par T3 (fond, plage, recalage), T4 (synthèse via teamDays) et T5 (tableau) — noms et formes alignés dans le plan ; T2 produit les fonctions pures consommées par T3, T4, T5 et T6 (`coverage`) — signatures du plan.
Task 1: complete (tests: pytest apps/work/tests/test_planning.py → 8 passed ; ruff OK ; spectacular OK ; api:types ; tsc OK)
Task 2: complete (tests: vitest gantt.test.ts → 10 passed)
Task 3: Ruling: jsdom ne rend pas les événements FullCalendar (sonde : 0 .fc-event, 4 expanders, libellés d'heure rendus) — le test d'écran porte sur la plage horaire (« 05 h » absent, « 07 h » présent) ; fond des postes, synthèse et recalage sont couverts par gantt.test.ts — coût si faux : une erreur de correspondance événement ↔ ressource passerait les tests (à voir à l'essai manuel).
Task 3: Ruling: postes en fond et synthèse d'équipe seulement dans les vues Gantt (jour, semaine), pas dans Semaine / Mois — sinon les postes de toutes les personnes se superposent — coût : pas de poste visible en vue Semaine.
Task 3: complete (tests: vitest planning.test.tsx → plage calée sur les postes)
Task 4: Ruling: « Tout replier / Tout déplier » recrée le calendrier (`key`, `resourcesInitiallyExpanded`) en gardant vue et date ; seul ce choix global est mémorisé (FullCalendar n'expose pas d'événement de repli équipe par équipe) — coût : le repli d'une seule équipe est oublié au rechargement.
Task 4: Ruling: la pastille d'équipe additionne toute l'équipe même avec le filtre « Personne » ; pas de pastille les jours sans charge ni poste — coût : aucune.
Task 4: complete (tests: vitest planning.test.tsx → repli, déplier, choix mémorisé relu)
Task 5: Ruling: en vue Mois, le tableau a une colonne par jour (défilement horizontal) — coût : tableau large.
Task 5: complete (tests: vitest src/features/planning → 22 passed ; eslint 0, tsc OK, prettier OK)
Task 6: Ruling: la section « Postes et horaires » liste les régimes (nom, régime, cycle) sans les équipes et personnes affectées — l'API `work-calendars` ne les donne pas et la vue du mois coûterait une requête par calendrier — coût : il faut ouvrir « Équipes et régimes » pour voir qui suit quel régime.
Task 6: e2e (base de dev, lecture) GET /planning/events/ SFX 16–22/11 → 200, 12 personnes, 60 créneaux (AM, J, M, N), 84 lignes de charge, overloads ⊂ loads.
Task 6: complete (tests: ruff OK, format OK (576), makemigrations --check « No changes detected », pytest → 1554 passed (4 h 41) ; vitest → 466 passed, eslint 0, tsc OK, prettier OK ; seed_demo ×2 → sorties identiques)
Final review: self-review (no subagent tool) — relecture des points de la Review Focus : dépôt sur une ligne d'équipe annulé, clic sur pastille sans effet, repli global garde vue et date, créneaux calculés une fois par personne et réutilisés pour la capacité.
Final: minor (deferred): le repli d'une seule équipe n'est pas mémorisé au rechargement.
Final: minor (deferred): pas de postes ni de synthèse d'équipe en vues Semaine / Mois.
Final: minor (deferred): tableau de charge large en vue Mois (une colonne par jour).
Final: minor (deferred): régimes listés sans les équipes affectées dans « Postes et horaires ».
Final: minor (deferred): déplacer un OT déjà placé hors du poste ne le recale pas (seul le dépôt depuis le backlog est recalé).
