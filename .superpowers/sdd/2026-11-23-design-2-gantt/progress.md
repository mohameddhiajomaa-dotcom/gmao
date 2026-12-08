# SDD ledger — plan: docs/superpowers/plans/2026-11-23-design-2-gantt.md

Spec: docs/superpowers/specs/2026-11-23-refonte-design-design.md
Execution: native (inline), no git ; règle « développer tout puis revenir ».
Task 1: complete (tests: gantt.test 3 + planning-gantt 2 → RED vu (5 échecs) ; src/features/planning → 46 passed ; tsc propre)
Task 1: Ruling: le titre de l'événement (« ⚠ OT-… · titre ») est gardé pour l'infobulle et l'accessibilité ; la carte lit `extendedProps` (code, titre, machine, look) — coût si faux : nul.
Task 1: Ruling: les couleurs « à réaffecter » (orange plein) et « forcée » (violet plein) deviennent une bordure tiretée et un point violet, la priorité gardant le liseré — coût si faux : un repère visuel à revoir.
Task 2: complete (tests: gantt-content 6 → RED vu (module absent) ; planning-gantt « jauge calée sur la plage affichée » → RED vu ; src/features/planning → 52 passed ; tsc, eslint propres ; captures `captures/g3-*.png` relues : cartes à liseré (mois, semaine), jauges d'équipe, initiales, postes, astreintes, légende)
Task 2: Ruling: jauge d'équipe calée sur la plage horaire affichée (début et fin de poste) au lieu de 0 h – 24 h : FullCalendar coupait l'événement et masquait le libellé (vu sur capture) — coût si faux : nul.
Task 2: Ruling: en vue semaine (créneaux de 2 h), une affectation courte reste une carte étroite (code tronqué) ; lisible en vue jour et en mois — à revoir si gênant (largeur des créneaux).
Final: Ruling: le Gantt s'ouvrait défilé d'une heure (FullCalendar défile par défaut à 6 h, la grille commence à 5 h) : lundi et la première jauge étaient coupés (« ı / 48 h ») — `scrollTime` = début de la plage ; vérifié sur capture `captures/g4-teams.png` (défilement non mesurable en jsdom), planning 52/52 — coût si faux : nul.
Final review: self-review + conseiller (pas de relecteur indépendant).
Final: minor (deferred): en vue semaine (créneaux de 2 h), une affectation courte reste une carte étroite au code tronqué.
