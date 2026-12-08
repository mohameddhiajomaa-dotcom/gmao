# Lot 26.3 « Écrans terrain » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** l'application terrain `/terrain` (Mes OT, fiche OT terrain, Scanner, Nouvelle DI, Synchro) fonctionne en ligne et hors-ligne sur la base locale du plan 26.2.

**Architecture:** route `/terrain` sœur de la zone connectée (sa propre garde `checkSession`, sa propre mise en page tactile, sans menu latéral) ; chaque saisie passe par `record(kind, entity, payload)` du `TerrainProvider` ; l'affichage lit `view` (instantané + file).

**Tech Stack:** React 19, TanStack Router, react-i18next, composants shadcn existants, `QrScanner` et `SignaturePad` existants.

**Spec:** `docs/superpowers/specs/2026-11-22-lot26-pwa-hors-ligne-livraison-3-design.md` (choix 5, 7, 12, 14, 15).

## Global Constraints

- Libellés en français et en anglais (`terrain.*`).
- Cibles tactiles d'au moins 44 px ; une colonne ; barre du bas fixe « Mes OT · Scanner · + DI · Synchro (n) ».
- Bandeau permanent hors-ligne : « Hors-ligne : vos saisies seront envoyées au retour du réseau ».
- Session expirée : bandeau « Session expirée : reconnectez-vous pour envoyer vos saisies » avec « Se reconnecter » (`/login?redirect=/terrain`).
- Remplacement de composant, retours, pièces sérialisées : lien « Ouvrir la fiche complète (en ligne) » vers `/work-orders/$id`.

## Review Focus

1. Démarrer, chronomètre, tâche, pièce, clôture, Terminer, signature faits hors-ligne : l'écran suit chaque saisie sans attendre le réseau.
2. Conflit de champ : les deux valeurs sont lisibles et les deux choix fonctionnent.
3. Mesure hors tolérance saisie hors-ligne : NOK affiché tout de suite (même règle que le serveur).
4. DI créée hors-ligne avec photo : visible « en attente », puis envoyée dans l'ordre.
5. Ouverture de `/terrain` sans réseau : données locales et bandeau, pas de page de connexion.

---

### Task 1: Routes, mise en page, Mes OT

**Files:**
- Create: `frontend/src/features/terrain/{TerrainShell.tsx, MyWorkOrdersPage.tsx, WorkOrderCard.tsx, format.ts}`
- Modify: `frontend/src/router.tsx` (route `/terrain` et enfants `/`, `work-orders/$workOrderId`, `scan`, `request`, `sync`), `frontend/src/components/layout/Sidebar.tsx` (« Application terrain », icône `Smartphone`, pour qui exécute des OT), `frontend/src/locales/{fr,en}.json`
- Test: `frontend/src/features/terrain/my-work-orders.test.tsx`

- [ ] **Step 1: tests (rouges)** : `lists in-progress, today and overdue work orders, then the next 7 days`, `shows the running timer and pending badge`, `opens offline with the last user and the banner` (fetch rejeté, dernier utilisateur et instantané en base), `redirects to login without session nor last user`.
- [ ] **Step 2:** FAIL ; **Step 3:** implémenter ; **Step 4:** verts.

### Task 2: Fiche OT terrain

**Files:**
- Create: `frontend/src/features/terrain/{WorkOrderPage.tsx, Chronometer.tsx, SafetySection.tsx, TasksSection.tsx, PartsSection.tsx, PhotosSection.tsx, ClosureSection.tsx}`
- Test: `frontend/src/features/terrain/work-order.test.tsx`

**Interfaces:** opérations de 26.1 (`work_order.start`, `timer.start|stop`, `loto.complete`, `task.result` avec `original`, `part.issue` avec `part` ou `new_part`+`item`+`warehouse`, `closure.save` avec `fields` et `original`, `work_order.complete`, `closure.sign`) ; `isOutOfRange(task, value)` comme le serveur.

- [ ] **Step 1: tests (rouges)** : `start then timer then stop records three operations and shows the elapsed time`, `task OK/NOK/NA, measure out of range shows NOK`, `issue a planned part and add a part from the site stock`, `lockout steps done offline unlock Démarrer`, `closure codes chain and report then Terminer then signature`, `photos before and after are kept locally with a pending badge`, `serialized part points to the full sheet`.
- [ ] **Step 2:** FAIL ; **Step 3:** implémenter ; **Step 4:** verts.

### Task 3: Scanner, Nouvelle DI, Synchro

**Files:**
- Create: `frontend/src/features/terrain/{ScanPage.tsx, RequestPage.tsx, SyncPage.tsx}`
- Test: `frontend/src/features/terrain/request.test.tsx`, `sync-page.test.tsx`, `scan.test.tsx`

- [ ] **Step 1: tests (rouges)** :
  - `scan of a machine shows its card from the snapshot with Nouvelle DI`, `unknown code says so`.
  - `new request offline with photo is pending then sent`.
  - `sync page lists pending entries and last sync`, `field conflict shows mine and server and both choices`, `stock conflict offers available, quantity and abandon`, `rejected entry offers retry and abandon`, `Synchroniser maintenant runs a sync`.
- [ ] **Step 2:** FAIL ; **Step 3:** implémenter ; **Step 4:** verts ; suite Vitest complète, `tsc -b`, `eslint`, `prettier --check`, `npm run build`.
