# Lot 26.2 « Coquille PWA, base locale et moteur de synchronisation » — plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** l'application s'installe et s'ouvre sans réseau ; les saisies du terrain vont dans une file locale (IndexedDB) envoyée à `/mobile/sync/` dès que possible ; l'écran montre l'instantané avec les saisies en attente par-dessus.

**Architecture:** vite-plugin-pwa (Workbox, `registerType: "prompt"`) ; Dexie, une base par utilisateur ; module `features/terrain/offline/` sans écran : `db.ts` (tables), `session.ts` (session hors-ligne), `outbox.ts` (file et résolutions), `sync.ts` (moteur), `overlay.ts` (vue = instantané + file, fonction pure), `TerrainProvider.tsx` (contexte React, déclencheurs).

**Tech Stack:** vite-plugin-pwa 2.0.0, workbox-window 7.4.1, dexie 4.4.7, fake-indexeddb 6.2.8 (tests), Vitest + MSW.

**Spec:** `docs/superpowers/specs/2026-11-22-lot26-pwa-hors-ligne-livraison-3-design.md` (choix 10 à 13).

## Global Constraints

- Dépendances installées dans le conteneur : `docker compose exec -T frontend npm install …` (versions exactes ci-dessus, `--save-exact`).
- Types de l'API régénérés depuis `backend/schema.yml` (commande du projet) ; aucun type écrit à la main pour les réponses `/mobile/*`.
- Aucune réponse d'API dans le cache du service worker ; `navigateFallbackDenylist` : `/api/`, `/admin/`, `/static/`, `/media/`.
- Nom de base : `gmao-terrain-<user_id>` ; dernier utilisateur : `localStorage["gmao-terrain:last-user"] = {id, full_name}`.
- Déclencheurs : ouverture, `online`, 60 s en ligne, 2 s après une saisie, bouton.
- Ne jamais lancer Vitest en même temps que pytest.

## Review Focus

1. Ouverture sans réseau avec un dernier utilisateur connu : pas de renvoi vers la connexion.
2. Session expirée au retour du réseau : la file reste intacte et part après reconnexion du même utilisateur, jamais d'un autre.
3. Deux synchronisations lancées en même temps : une seule passe.
4. Opération `HELD` : reste en attente et repart au passage suivant.
5. Photo d'une DI encore en attente : envoyée seulement après la DI.

---

### Task 1: Coquille PWA

**Files:**
- Modify: `frontend/package.json` (+ lock), `frontend/vite.config.ts`, `frontend/index.html` (`theme-color`, `apple-touch-icon`), `frontend/src/main.tsx` (enregistrement), `frontend/src/vite-env.d.ts` (`vite-plugin-pwa/client`)
- Create: `frontend/public/icons/pwa-192.png`, `pwa-512.png`, `maskable-512.png`, `apple-touch-icon.png` (générées avec Pillow dans le conteneur backend, script dans le scratchpad), `frontend/src/lib/pwa.ts`
- Test: `frontend/src/lib/pwa.test.ts`

**Interfaces:**
- `registerPwa(register = registerSW)` : à `onNeedRefresh`, toast « Nouvelle version disponible » avec l'action « Recharger » (`updateSW(true)`) ; à `onOfflineReady`, toast « L'application fonctionne aussi hors-ligne ».
- Manifeste : `name` « GMAO Project », `short_name` « GMAO », `start_url` `/terrain`, `scope` `/`, `display` `standalone`, `theme_color` `#0f172a`, `background_color` `#ffffff`, `lang` `fr`.

- [ ] **Step 1:** test rouge `pwa.test.ts` (fonction `register` simulée : les deux toasts, « Recharger » appelle `updateSW(true)`).
- [ ] **Step 2:** installer, configurer, icônes ; test vert ; `npm run build` produit `dist/sw.js` et `dist/manifest.webmanifest` (vérifier `start_url` et le refus de `/api/` dans `sw.js`).

### Task 2: Base locale, session hors-ligne et file

**Files:**
- Create: `frontend/src/features/terrain/offline/{db.ts,session.ts,outbox.ts}`, `frontend/src/test/setup.ts` (+ `import "fake-indexeddb/auto"`)
- Test: `frontend/src/features/terrain/offline/outbox.test.ts`, `session.test.ts`

**Interfaces:**
- `type Snapshot = components["schemas"]["MobileBootstrap"]` ; `type SyncResult = components["schemas"]["MobileSyncResult"]`.
- `class TerrainDb extends Dexie` : `snapshot` (`&id`, une ligne `"current"` : `{id, data, fetchedAt}`), `outbox` (`++seq, &key, entity, status`), `photos` (`&key, targetId, status`), `meta` (`&id`).
- `openTerrainDb(userId) -> TerrainDb` (mémoïsée) ; `deleteTerrainDb(userId)`.
- `OutboxOp = {seq?, key, kind, entity, at, payload, status: "pending"|"conflict"|"rejected", result?: SyncResult, createdAt}`.
- `enqueue(db, kind, entity, payload) -> OutboxOp` ; `pending(db)` (ordre `seq`) ; `issues(db)` ; `resolve(db, key, choice)` avec `choice` : `"retry"`, `"force"` (`payload.force = true`), `"partial"` (`payload.allow_partial = true`), `{quantity}`, `"abandon"` (supprime ; abandonner une `request.create` supprime aussi ses photos) ; une résolution autre qu'abandon remet l'opération `pending` avec une **nouvelle clé**.
- `addPhoto(db, {target, targetId, phase, file}) -> PhotoRow` (`ArrayBuffer` + type + nom).
- `lastUser.get() / set({id, full_name}) / clear()`.
- `checkSession(queryClient) -> {state: "online", me} | {state: "offline", user} | {state: "anonymous"}` : « offline » seulement si l'erreur est réseau (`TypeError` de `fetch`) **et** qu'un dernier utilisateur existe.
- `signOutTerrain(queryClient, confirm: (pending: number) => Promise<boolean>)` : nombre de saisies non envoyées → confirmation ; puis `deleteTerrainDb`, `lastUser.clear()`, `logout`.

- [ ] **Step 1: tests (rouges)** : `enqueue keeps the entry order and a fresh key`, `resolve force/partial/quantity re-queues with a new key`, `abandon a request removes its photos`, `checkSession: network error with a last user is offline`, `checkSession: 401 is anonymous`, `checkSession: network error without last user is anonymous`, `signOutTerrain asks before losing pending entries`.
- [ ] **Step 2:** FAIL ; **Step 3:** implémenter ; **Step 4:** verts.

### Task 3: Moteur de synchronisation et vue

**Files:**
- Create: `frontend/src/features/terrain/offline/{sync.ts,overlay.ts,TerrainProvider.tsx}`
- Test: `frontend/src/features/terrain/offline/sync.test.ts`, `overlay.test.ts`

**Interfaces:**
- `syncOnce(db) -> Promise<SyncReport>` ; `SyncReport = {sent, applied, issues, held, photos, refreshed: boolean, auth: "ok"|"expired", offline: boolean}`.
  1. opérations `pending` par lots de 50 (ordre `seq`) → `APPLIED` supprimée, `CONFLICT`/`REJECTED` marquée avec `result`, `HELD` laissée ;
  2. photos `pending` dont la cible n'a plus d'opération en attente ni en problème → `POST /mobile/photos/` (multipart, `key`) ; 4xx → `rejected` avec le message ;
  3. `GET /mobile/bootstrap/` → `snapshot["current"]`, `meta.lastSync`.
  Erreur réseau → `offline: true`, rien de perdu ; 401 après tentative de rafraîchissement → `auth: "expired"`, rien envoyé de plus.
- Verrou : un seul `syncOnce` à la fois par base (le second appel attend le premier et renvoie son rapport).
- `buildView(snapshot, ops, photos) -> TerrainView` (pure) : `workOrders` avec état local (`base_state` après start/complete, `timerStartedAt`, résultats de tâches, quantités sorties ajoutées, étapes faites, champs de clôture, signature en attente, `pendingCount`, `issueCount`), `pendingRequests` (DI en attente), `orphans` (OT absents de l'instantané mais avec des saisies : gardés, marqués).
- `TerrainProvider` : `{db, user, online, syncing, lastSync, authExpired, view, pendingCount, issueCount, syncNow(), record(kind, entity, payload), addPhoto(...)}` ; abonnements Dexie par `liveQuery` ; déclencheurs de la spec.

- [ ] **Step 1: tests (rouges)** :
  - `sync sends pending operations in order and drops applied ones` (MSW renvoie APPLIED, CONFLICT, REJECTED, HELD → 0 supprimée sauf APPLIED, marques correctes, HELD reste `pending`).
  - `sync uploads photos after operations and waits for a pending request` .
  - `sync stores the snapshot and last sync time`.
  - `network failure keeps everything`, `expired session stops and reports it`.
  - `two concurrent syncs make one round trip`.
  - `buildView: start then timer then task result show immediately`, `buildView keeps work orders with pending entries that left the snapshot`, `buildView adds issued quantities and pending requests`.
- [ ] **Step 2:** FAIL ; **Step 3:** implémenter ; **Step 4:** verts ; `tsc -b`, `eslint`, `prettier --check` propres.
