# SDD ledger — plan: docs/superpowers/plans/2026-11-19-bloc7-1-scanner-qr.md
Spec: docs/superpowers/specs/2026-11-19-bloc7-scan-qr-di-design.md (« lancer le bloc 7 », 2026-11-19)
Execution: native (pas de dépôt Git : pas de commit)
Pre-flight: T1 (QrScanner) → T2 (ScanAssetButton, formulaires) ; consomme `scanCode` (lot 8).
Task 1: Ruling: dépendance jsQR 1.4.0 (sans dépendances, environ 250 Ko) pour les navigateurs sans `BarcodeDetector` (iPhone, Firefox) — coût : un paquet de plus à maintenir.
Task 1: Ruling: la lecture tourne environ 6 fois par seconde et s'arrête au premier code lu (un même QR vu sur plusieurs images n'est résolu qu'une fois) — coût : aucun.
Task 1: complete (tests: vitest src/components/scan → 3 passed)
Task 2: Ruling: le bouton est aussi ajouté au formulaire « Nouvel OT » (choix 6) ; l'OT n'a pas de champ source — coût : aucun.
Task 2: Ruling: le cas « machine changée à la main après un scan → source Web » est codé mais non couvert par un test dédié — coût : faible.
Task 2: complete (tests: vitest scan-request.test.tsx → 2 passed)
Task 3: complete (frontend complet 112 fichiers → 528 passed ; eslint, prettier, tsc OK ; `npm run build` OK ; aucun changement serveur ; E69, README, CLAUDE.md)
Final review: self-review (pas de sous-agent).
Final: minor (deferred): la caméra n'est pas testable en environnement de test ; seule la saisie de secours l'est.
Final: minor (deferred): pas de lampe torche ni de choix de caméra.
