# SDD ledger — plan: docs/superpowers/plans/2026-11-22-phase4-lot27-2-capteurs-conditionnel.md

Spec: docs/superpowers/specs/2026-11-22-lot27-mesures-alertes-design.md
Execution: native (inline), no git.
Task 1: complete (tests: pytest apps/monitoring/tests/test_iot.py → 6 passed ; RED non vu : vue écrite avant le premier lancement ; portée « Relevés des capteurs » ajoutée à l'écran des clés)
Task 1: Ruling: relevés des capteurs : DI d'alarme au nom de la personne qui a créé la clé ; recorded_by vide — sans compte « système » (choix 6).
Task 2: complete (tests: test_condition_trigger → 5 passed, RED vu 5 failed ; préventif + surveillance → 112 passed ; vitest preventive → 12 passed, RED vu (option absente))
Task 2: Ruling: un plan conditionnel exige un type d'OT de catégorie « Préventif conditionnel » (le formulaire le choisit) ; champ trigger_type élargi à 10 aussi sur les plans des modèles (contrôle des choix de Django) — sans coût.
Task 3: complete (tests: test_templates → 4 passed, RED vu ; vitest measurement-points → 2 passed, RED vu ; monitoring + machine-templates + preventive + home-4 → 32 passed)
Task 3: Ruling: fenêtre « point de mesure » commune à la machine et au modèle (rappel d'enregistrement en paramètre) — sans coût.
Task 4 (jeu): test_seed_monitoring_twice → 1 passed (écrit après le module de jeu : RED non vu) ; migrate (monitoring 0001-0002, preventive 0005, work 0027) ; seed_demo : « 20 points de mesure, 14400 relevés sur 180 jours, 2 alertes ouvertes, plan conditionnel PM-PR400-VIB » en ~20 s ; rejoué : « déjà en place » ; alarme PR-400 VIB-1 → DI-2026-00067 et OT conditionnel OT-2026-00336
Task 4: complete (docs : README, 00-synthese E82 et § 5.6, 02, 03, 04, CLAUDE.md ; vérification : pytest complet 2033 passed (avant le correctif final, puis 45 relancés) ; Vitest 639 passed, 3 failed (téléversements Node 24) ; tsc, eslint (1 avertissement ancien), prettier, build ; makemigrations --check, schéma, ruff propres)
