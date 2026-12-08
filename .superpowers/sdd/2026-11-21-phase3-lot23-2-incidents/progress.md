# SDD ledger — plan: docs/superpowers/plans/2026-11-21-phase3-lot23-2-incidents.md
Spec: docs/superpowers/specs/2026-11-21-lot23-securite-intervenants-design.md
Execution: native (pas de dépôt Git : pas de commit)
Pre-flight: T2 consomme le modèle de T1 ; T3 expose T2 et l'onglet de la personne (lot 23.1) ; T4 utilise T2.
Task 1-2: Ruling: incident dans l'app `work`, numérotation `INC-{YYYY}-{SEQ:5}` ; OT facultatif (site exigé sans OT) ; lecture avec les OT (`INCIDENT_READ` dans `WO_READ`), déclaration par qui exécute ou planifie (technicien, chef d'équipe, méthodes) et HSE, analyse et clôture par le responsable maintenance (`WO_ALL`), le Responsable HSE et l'administrateur ; « Rouvrir » remet un incident clos en « analysé » — coût : nul.
Task 1-2: complete (migrations work 0024, core 0031 ; tests: test_incidents.py → 5 passed, RED observé (ImportError))
Task 3: Ruling: tests d'API et d'écran écrits avant (API : RED observé, 2 failed) et après (écrans) le code ; section « Incidents et presque-accidents » dans l'onglet Sécurité de l'OT, page `/safety/incidents` (menu « Incidents »), incidents de la personne dans l'onglet « EPI et sécurité » — coût : moindre preuve sur l'interface.
Task 3: complete (tests: test_incidents_api 2 + test_incidents 5 → 7 passed ; vitest incidents 2 + safety 2 + OT sécurité 6 → 10 passed ; spectacular --fail-on-warn OK)
Final verification (backend, 2026-11-22) : ruff, format, makemigrations --check, spectacular --validate --fail-on-warn OK ; pytest complet (seul) → 1890 passed, 1 failed (test de référence du modèle d accueil RH du lot 19 : liste exacte) ; test mis à jour → test_widgets_2b 6 passed.
Final verification (front, 2026-11-22) : tsc OK, eslint 0 erreur (1 avertissement ancien), prettier OK, build OK (page Incidents chargée à la demande) ; vitest complet (seul) → 570 passed, 3 failed = les 3 téléversements connus (Node 24.22.3, environnement, hors lot).
Final: essai à blanc sur la base de développement (transaction annulée) : M0025 refusé (règle 14) même avec motif, accepté après un accueil ; casque en retard renouvelé ; INC-2026-00001 analysé puis clos.
Final review: self-review (pas de sous-agent : l'utilisateur n'en a pas demandé).
Task 4: complete (tests: test_seed_incidents 1 passed, RED observé (ImportError) ; seed_demo ×2 : « incidents : 3 » puis « déjà présents » ; E78, README, CLAUDE.md, notes 02/03/04)
Final: fixed le jeu décrivait une coupure à la main (donnée de blessure, contraire au choix 5) → « gant entaillé, sans blessure » dans le jeu et sur la base de développement (INC-2026-00002) ; README : le casque en retard est celui de Karim Trabelsi (responsable), gants sous 30 jours pour Sonia Gharbi et Hichem Jlassi — sans test (texte du jeu).
