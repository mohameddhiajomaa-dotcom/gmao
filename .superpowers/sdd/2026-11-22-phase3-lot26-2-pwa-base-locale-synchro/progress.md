# SDD ledger — plan: docs/superpowers/plans/2026-11-22-phase3-lot26-2-pwa-base-locale-synchro.md

Spec: docs/superpowers/specs/2026-11-22-lot26-pwa-hors-ligne-livraison-3-design.md
Execution: native (inline), no git (folder is not a repository).
Task 1: complete (tests: vitest src/lib/pwa.test.ts → 2 passed ; RED vu : module absent ; build : dist/sw.js (navigateFallback /index.html, denylist /api /admin /static /media), dist/manifest.webmanifest start_url /terrain ; icônes générées par Pillow)
Task 2: complete (tests: vitest offline/outbox.test.ts + session.test.ts → 9 passed ; RED vu : modules absents)
Task 3: complete (tests: vitest offline/sync.test.ts + overlay.test.ts → 12 passed ; RED vu : modules absents)
Task 3: Ruling: corps multipart lu en texte dans le test (Node 24 : l'analyse formData() d'undici refuse les File de jsdom, même cause que les 3 tests de téléversement connus) — sans coût ; le contenu du fichier n'est pas vérifié dans jsdom.
Task 3: Ruling: contexte et crochets (useTerrain, useOnline) dans context.ts, fournisseur seul dans TerrainProvider.tsx (règle react-refresh) ; première synchro différée d'un tour (règle set-state-in-effect) — sans coût.
Task 3: Ruling: le moteur ne renvoie pas les saisies d'un OT qui a déjà un conflit ou un refus local, et bloque entre deux lots de 50 les OT d'une saisie non passée — garde l'ordre au-delà d'un lot — sans coût.
