# Bloc 7.1 « Scanner de QR code » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Remplir la machine d'une DI (et d'un OT) en scannant son QR code avec l'appareil photo.

**Architecture:** composant `components/scan/QrScanner.tsx` (caméra, `BarcodeDetector` sinon jsQR, saisie de secours) ; bouton `features/assets/ScanAssetButton.tsx` qui résout le texte lu par `GET /scan/` et rend une machine ; branché dans `NewRequestDialog` (source « QR ») et `WorkOrderCreateDialog`.

**Tech Stack:** React + TypeScript, jsQR 1.4.0, Vitest. Aucun changement serveur.

**Spec:** `docs/superpowers/specs/2026-11-19-bloc7-scan-qr-di-design.md`.

## Global Constraints

- i18n FR/EN ; aucun commit ; dépendance à version exacte (`jsqr@1.4.0`).
- Le flux de la caméra est toujours arrêté à la fermeture de la fenêtre.

## Review Focus

1. Caméra refusée ou absente : message et saisie manuelle, pas de fenêtre vide.
2. Fermer la fenêtre pendant la lecture : la caméra s'éteint.
3. QR d'un article ou d'un emplacement : refusé avec un message, la machine reste inchangée.
4. Le même QR lu deux fois de suite : une seule résolution.
5. DI remplie par scan puis machine changée à la main : la source redevient « Web ».

---

### Task 1: Composant de lecture

**Files:** `frontend/src/components/scan/QrScanner.tsx`, `package.json` (+ jsqr), test `frontend/src/components/scan/QrScanner.test.tsx`

`QrScanner({ open, title, onResult(text), onClose })` : vidéo `facingMode: environment`, boucle de détection (≈ 6 images / s), arrêt des pistes à la fermeture ; erreurs `NotAllowedError`, `NotFoundError`, pas de `mediaDevices` → message ; champ « Code de la machine » (Entrée → `onResult`).

- [ ] Tests : sans `mediaDevices`, le message et la saisie apparaissent ; Entrée appelle `onResult` ; fermeture arrête les pistes (getUserMedia simulé).

### Task 2: Bouton de scan de machine et formulaires

**Files:** `frontend/src/features/assets/ScanAssetButton.tsx`, `work-requests/NewRequestDialog.tsx`, `work-orders/WorkOrderCreateDialog.tsx`, test `work-requests/scan-request.test.tsx`

- [ ] Tests : saisie d'un code reconnu → machine remplie, « Machine reconnue » affiché, DI envoyée avec `source: "QR"` ; code d'article → message, machine inchangée ; changement manuel de machine → `source: "WEB"`.

### Task 3: Vérification, écart E69, README, CLAUDE.md
