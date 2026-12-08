# SDD ledger — plan: docs/superpowers/plans/2026-11-23-design-3-feuilles-de-temps.md

Spec: docs/superpowers/specs/2026-11-23-refonte-design-design.md
Execution: native (inline), no git ; règle « développer tout puis revenir ».
Task 1: complete (tests: week-visuals 4 → RED vu (module absent, puis weekRange absent) ; timesheets → 6 passed ; tsc, eslint propres)
Task 1: Ruling: les boutons « Soumettre / Valider / Refuser / Rouvrir » restent sous la feuille (le plan les mettait dans l'en-tête) : la carte d'en-tête porte la navigation de semaine (‹ 23 – 29 nov. 2026 ›, « Cette semaine ») — coût si faux : déplacer un bloc.
Task 1: Ruling: le résumé texte « Total … » est remplacé par les quatre tuiles ; la ligne des heures au-delà du poste (approuvées, non couvertes) est gardée — coût si faux : nul.
Task 2: complete (tests: timesheets.test « le valideur refuse » → RED vu (liste « À valider » absente) ; suite complète → 688/691 (3 téléversements connus sous Node 24 : attachments « ajoute un document », documents-groups « ajoute un document… », work-requests « …avec sa photo ») ; tsc, prettier propres ; eslint : 1 avertissement antérieur (items/MovementsTab.tsx) ; construction de production vérifiée (sélecteurs `:where`/`:not` gardés) ; captures `captures/ts1-*.png`, `ts2-dialog.png` relues (fenêtre de validation tient dans 4xl) ; documentation : 00-synthese E84, 04 § 2.1, README (section et parcours), CLAUDE.md)
Final review: self-review + conseiller (pas de relecteur indépendant), sur les trois plans de la refonte.
Final: minor (deferred): `formatHours` formate toujours en français (« 1,5 h » dans l'interface anglaise) — comportement antérieur gardé.
Final: minor (deferred): clés i18n devenues inutiles : `people.sections`, `preventive.navLabel`, `timesheets.previous`, `timesheets.next`, `timesheets.summary`, `timesheets.summaryLine`.
