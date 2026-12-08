# SDD ledger — plan: docs/superpowers/plans/2026-11-22-phase3-lot26-1-api-mobile.md

Spec: docs/superpowers/specs/2026-11-22-lot26-pwa-hors-ligne-livraison-3-design.md
Execution: native (inline), no git (folder is not a repository).
Pre-flight: task 3 consumes task 1 (clock.at) and task 2 (SyncOperation, RequestSource.MOBILE, create_request pk); task 5 consumes tasks 3-4 (apply_batch, snapshot) — consistent.
Task 1: complete (tests: pytest apps/work/tests/test_mobile_clock.py → 6 passed (RED seen: ImportError clock); pytest apps/work → 491 passed)
Task 2: complete (migrations core 0034_lot26_mobile, work 0026_lot26_mobile ; makemigrations lancé)
Task 3: complete (tests: pytest apps/work/tests/test_mobile_sync.py → 16 passed). Note: le fichier de tests a été écrit avant le code, mais lancé seulement après (la suite work tournait) : RED = module absent, non observé.
Task 4: complete (tests: pytest apps/work/tests/test_mobile_bootstrap.py → 5 passed ; RED vu : ImportError ; Ruling: 49 requêtes pour 10 OT → droits mémorisés par OT et permission, 40 au plus — sans coût)
Task 5: complete (tests: test_mobile_api.py + test_mobile_sync.py → 24 passed ; RED vu : 8 failed ; schéma --fail-on-warn sans avertissement ; ruff propre)
Task 5: Ruling: moteur factorisé en record(user, key, kind, entity, at, call) pour que les photos partagent l'idempotence et les points de sauvegarde — sans coût.
Task 3: Ruling: exception renommée SyncOutcomeError (règle N818 de ruff) — sans coût.
