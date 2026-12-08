import { liveQuery } from "dexie";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { TerrainContext, useOnline, type TerrainContextValue } from "./context";
import {
  isIssue,
  openTerrainDb,
  readMeta,
  type OutboxOp,
  type PhotoRow,
  type SnapshotRow,
} from "./db";
import { buildView } from "./overlay";
import { addPhoto, enqueue, resolve, resolvePhoto } from "./outbox";
import type { TerrainUser } from "./session";
import { syncOnce, type SyncReport } from "./sync";

const EVERY = 60_000;
const AFTER_ENTRY = 2_000;

type LocalState = {
  row?: SnapshotRow;
  ops: OutboxOp[];
  photos: PhotoRow[];
  lastSync?: string;
  loaded: boolean;
};

/**
 * Contexte de l'application terrain (lot 26.2, E81) : base locale de l'utilisateur, vue
 * (instantané + saisies en file), synchronisation à l'ouverture, au retour du réseau, toutes les
 * 60 s et 2 s après chaque saisie.
 */
export function TerrainProvider({ user, children }: { user: TerrainUser; children: ReactNode }) {
  const db = useMemo(() => openTerrainDb(user.id), [user.id]);
  const online = useOnline();
  const [local, setLocal] = useState<LocalState>({ ops: [], photos: [], loaded: false });
  const [syncing, setSyncing] = useState(false);
  const [authExpired, setAuthExpired] = useState(false);
  const [lastReport, setLastReport] = useState<SyncReport>();
  const soon = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => {
    void navigator.storage?.persist?.().catch(() => false);
    const subscription = liveQuery(async () => ({
      row: await db.snapshot.get("current"),
      ops: await db.outbox.orderBy("seq").toArray(),
      photos: await db.photos.toArray(),
      lastSync: await readMeta<string>(db, "lastSync"),
      loaded: true,
    })).subscribe({
      next: setLocal,
      error: () => setLocal((state) => ({ ...state, loaded: true })),
    });
    return () => subscription.unsubscribe();
  }, [db]);

  const syncNow = useCallback(async () => {
    if (!navigator.onLine) return;
    setSyncing(true);
    try {
      const report = await syncOnce(db);
      setLastReport(report);
      setAuthExpired(report.auth === "expired");
    } catch {
      // Base fermée (déconnexion, changement d'utilisateur) ou réponse inattendue : le prochain
      // passage reprendra ; rien n'est perdu, les saisies restent dans la file.
    } finally {
      setSyncing(false);
    }
  }, [db]);

  useEffect(() => {
    if (!online) return;
    const first = setTimeout(() => void syncNow(), 0);
    const timer = setInterval(() => void syncNow(), EVERY);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [online, syncNow]);

  useEffect(() => () => clearTimeout(soon.current), []);

  const later = useCallback(() => {
    clearTimeout(soon.current);
    soon.current = setTimeout(() => void syncNow(), AFTER_ENTRY);
  }, [syncNow]);

  const value = useMemo<TerrainContextValue>(() => {
    const view = buildView(local.row, local.ops, local.photos);
    return {
      db,
      user,
      online,
      loaded: local.loaded,
      syncing,
      lastSync: local.lastSync,
      lastReport,
      authExpired,
      view,
      ops: local.ops,
      photos: local.photos,
      pendingCount:
        local.ops.filter((op) => op.status === "pending").length +
        local.photos.filter((photo) => photo.status === "pending").length,
      issueCount:
        local.ops.filter(isIssue).length +
        local.photos.filter((photo) => photo.status === "rejected").length,
      syncNow,
      record: async (kind, entity, payload) => {
        const op = await enqueue(db, kind, entity, payload);
        later();
        return op;
      },
      addPhoto: async (photo) => {
        const row = await addPhoto(db, photo);
        later();
        return row;
      },
      resolve: async (key, choice) => {
        await resolve(db, key, choice);
        later();
      },
      resolvePhoto: async (key, choice) => {
        await resolvePhoto(db, key, choice);
        later();
      },
    };
  }, [db, user, online, local, syncing, lastReport, authExpired, syncNow, later]);

  return <TerrainContext.Provider value={value}>{children}</TerrainContext.Provider>;
}
