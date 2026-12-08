# SDD ledger — plan: docs/superpowers/plans/2026-11-21-phase3-lot22-2-analyses-fiabilite.md
Spec: docs/superpowers/specs/2026-11-21-lot22-amdec-fiabilite-design.md
Execution: native (pas de dépôt Git : pas de commit)
Pre-flight: T3 lit les AMDEC du lot 22.1 (C max) ; T4 consomme les routes de T1–T3 ; T5 nourrit T2 (composants défaillants). Un seul exécutant.
Task 1: Ruling: le Pareto par coût compte les pannes (correctifs clôturés codés) de la machine et de ses composants, pas toute la maintenance ; sans droit sur la main-d'œuvre : coût hors main-d'œuvre, signalé (`labor_included=false`) — coût : nul.
Task 1-3: complete (tests: test_reliability_analyses.py 6 + test_reliability, test_failure_analysis, test_api existants → 40 passed ; RED observé : 6 failed)
Task 1-3: Ruling: routes `GET /kpis/failure-pareto/?by=machine|cost` (le Pareto par mode reste dans `/kpis/failures/`), `GET /kpis/component-types/`, `top-assets?by=failures|downtime|cost` (+ `cost`, `criticality`, `fmea_max_criticality`, `fmea`) ; test d'API (masquage pour un chef d'équipe) écrit après les routes — coût : moindre preuve sur la couche HTTP.
Task 4: complete (tests: vitest src/features/kpis → 10 passed (2 nouveaux) ; tsc, eslint, prettier OK ; clé existante `kpis.costWithoutLabor` réutilisée, nouvelle clé `operatingColumn`)
Task 5: complete (tests: test_seed_failed_components 1 passed, RED observé (ImportError) ; seed_demo ×2 sur la base de développement : 37 pannes complétées puis 0 ; MTBF par type non vide (MOT, VAR, ROU, POM, VER, TOR))
Final verification (2026-11-21) : backend ruff, format, makemigrations --check, spectacular --validate --fail-on-warn OK ; pytest complet (seul) → 1857 passed. Front : tsc OK, eslint 0 erreur (1 avertissement ancien), prettier OK (test des indicateurs reformaté), build OK (pages AMDEC chargées à la demande) ; vitest complet (seul) → 566 passed, 3 failed = les 3 téléversements connus (Node 24.22.3, environnement, hors lot).
Final review: self-review (pas de sous-agent : l'utilisateur n'en a pas demandé).
