import { createContext, useContext, useSyncExternalStore } from "react";
import type { OperationKind, OutboxOp, Payload } from "./db";
import type { PhotoPhase, PhotoRow, PhotoTarget, TerrainDb } from "./db";
import type { TerrainView } from "./overlay";
import type { Resolution } from "./outbox";
import type { TerrainUser } from "./session";
import type { SyncReport } from "./sync";

export type TerrainContextValue = {
  db: TerrainDb;
  user: TerrainUser;
  online: boolean;
  loaded: boolean;
  syncing: boolean;
  lastSync?: string;
  lastReport?: SyncReport;
  authExpired: boolean;
  view: TerrainView | null;
  ops: OutboxOp[];
  photos: PhotoRow[];
  pendingCount: number;
  issueCount: number;
  syncNow: () => Promise<void>;
  record: (kind: OperationKind, entity: string, payload: Payload) => Promise<OutboxOp>;
  addPhoto: (photo: {
    target: PhotoTarget;
    targetId: string;
    phase: PhotoPhase;
    file: File;
  }) => Promise<PhotoRow>;
  resolve: (key: string, choice: Resolution) => Promise<void>;
  resolvePhoto: (key: string, choice: "retry" | "abandon") => Promise<void>;
};

export const TerrainContext = createContext<TerrainContextValue | null>(null);

function subscribeOnline(callback: () => void) {
  window.addEventListener("online", callback);
  window.addEventListener("offline", callback);
  return () => {
    window.removeEventListener("online", callback);
    window.removeEventListener("offline", callback);
  };
}

export function useOnline(): boolean {
  return useSyncExternalStore(subscribeOnline, () => navigator.onLine);
}

export function useTerrain(): TerrainContextValue {
  const value = useContext(TerrainContext);
  if (!value) throw new Error("useTerrain hors de TerrainProvider");
  return value;
}
