import type { OperationKind } from "./offline/db";

/** Enregistre une saisie sur l'OT de la fiche (ajoute `work_order` à la charge utile). */
export type Entry = (kind: OperationKind, payload?: Record<string, unknown>) => void;
