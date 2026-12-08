import type { components } from "@/lib/api/schema";
import type { OutboxOp, PhotoRow, Snapshot, SnapshotRow, SnapshotWorkOrder } from "./db";

type Task = components["schemas"]["MobileTask"];
type Part = components["schemas"]["MobilePart"];
type Step = components["schemas"]["MobileLotoStep"];
type Item = components["schemas"]["MobileItem"];

export type ViewTask = Task & { pending: boolean };
export type ViewStep = Step & { pending: boolean };
export type ViewPart = Part & { pending: boolean; local: boolean };
export type ViewWorkOrder = Omit<SnapshotWorkOrder, "tasks" | "parts" | "loto_steps"> & {
  tasks: ViewTask[];
  parts: ViewPart[];
  loto_steps: ViewStep[];
  /** Chronomètre en cours (du serveur, ou démarré sur le téléphone). */
  timerStartedAt: string | null;
  pendingCount: number;
  issueCount: number;
  orphan: boolean;
  signaturePending: boolean;
  photos: PhotoRow[];
};
export type PendingRequest = {
  id: string;
  title: string;
  asset: string | null;
  urgency: string;
  at: string;
  status: OutboxOp["status"];
  photos: number;
};
export type TerrainView = {
  generatedAt: string;
  fetchedAt: string;
  profile: Snapshot["profile"];
  workOrders: ViewWorkOrder[];
  pendingRequests: PendingRequest[];
  machines: Snapshot["machines"];
  items: Item[];
  failureCodes: Snapshot["failure_codes"];
  symptoms: Snapshot["symptoms"];
};

function quantity(value: unknown): number {
  const number = Number(value ?? 0);
  return Number.isFinite(number) ? number : 0;
}

function fixed(value: number): string {
  return value.toFixed(3);
}

function lower(items: Item[], itemId: string | null | undefined, warehouse: unknown, by: number) {
  const item = items.find((row) => row.id === itemId);
  const line = item?.warehouses.find((row) => row.id === warehouse) ?? item?.warehouses[0];
  if (line) line.available = fixed(Math.max(quantity(line.available) - by, 0));
}

/** Applique une saisie en attente sur l'OT (copie de travail), comme le fera le serveur. */
function apply(wo: ViewWorkOrder, op: OutboxOp, items: Item[]): void {
  const payload = op.payload;
  switch (op.kind) {
    case "work_order.start":
      if (wo.base_state !== "IN_PROGRESS" && wo.base_state !== "COMPLETED") {
        wo.base_state = "IN_PROGRESS";
        wo.actual_start ??= op.at;
        wo.can_start = false;
      }
      break;
    case "work_order.complete":
      wo.base_state = "COMPLETED";
      wo.actual_end = op.at;
      wo.can_complete = false;
      break;
    case "timer.start":
      wo.timerStartedAt = op.at;
      break;
    case "timer.stop":
      wo.timerStartedAt = null;
      break;
    case "loto.complete": {
      const step = wo.loto_steps.find((row) => row.id === payload.step);
      if (step) Object.assign(step, { done_at: op.at, pending: true });
      break;
    }
    case "task.result": {
      const task = wo.tasks.find((row) => row.id === payload.task);
      if (task) {
        Object.assign(task, {
          result: (payload.result as string) ?? "",
          measured_value: (payload.measured_value as string | null) ?? null,
          comment: (payload.comment as string) ?? "",
          done_at: op.at,
          pending: true,
        });
      }
      break;
    }
    case "part.issue": {
      const taken = quantity(payload.quantity);
      const id = (payload.part ?? payload.new_part) as string;
      let part = wo.parts.find((row) => row.id === id);
      if (!part && payload.new_part) {
        const item = items.find((row) => row.id === payload.item);
        part = {
          id,
          item_id: (payload.item as string) ?? null,
          item_code: item?.code ?? "",
          item_name: item?.name ?? "",
          unit: item?.unit ?? "",
          stocked: true,
          serialized: false,
          warehouse_id: (payload.warehouse as string) ?? null,
          quantity_planned: fixed(0),
          quantity_used: fixed(0),
          available: null,
          pending: true,
          local: true,
        };
        wo.parts.push(part);
      }
      if (part) {
        part.quantity_used = fixed(quantity(part.quantity_used) + taken);
        if (part.available != null)
          part.available = fixed(Math.max(quantity(part.available) - taken, 0));
        part.pending = true;
        lower(items, part.item_id, payload.warehouse ?? part.warehouse_id, taken);
      }
      break;
    }
    case "closure.save":
      wo.closure = { ...wo.closure, ...((payload.fields as object) ?? {}) };
      break;
    case "closure.sign":
      wo.closure = { ...wo.closure, signed_at: op.at, signed_by_name: String(payload.name ?? "") };
      wo.signaturePending = true;
      break;
    default:
      break;
  }
}

/**
 * Ce que montre l'application terrain (lot 26.2, E81) : l'instantané du dernier passage, avec les
 * saisies encore en file appliquées par-dessus dans l'ordre (les conflits et refus ne sont pas
 * appliqués : ils attendent un choix à l'écran Synchro).
 */
export function buildView(
  row: SnapshotRow | undefined,
  ops: OutboxOp[],
  photos: PhotoRow[],
): TerrainView | null {
  if (!row) return null;
  const data: Snapshot = structuredClone(row.data);
  const orphans = new Set(row.orphans ?? []);
  const items = data.items;
  const workOrders: ViewWorkOrder[] = data.work_orders.map((wo) => ({
    ...wo,
    tasks: wo.tasks.map((task) => ({ ...task, pending: false })),
    parts: wo.parts.map((part) => ({ ...part, pending: false, local: false })),
    loto_steps: wo.loto_steps.map((step) => ({ ...step, pending: false })),
    timerStartedAt: wo.my_timer_started_at,
    pendingCount: 0,
    issueCount: 0,
    orphan: orphans.has(wo.id),
    signaturePending: false,
    photos: photos.filter((photo) => photo.targetId === wo.id),
  }));
  const byId = new Map(workOrders.map((wo) => [wo.id, wo]));
  const pendingRequests: PendingRequest[] = [];
  const sorted = [...ops].sort((left, right) => (left.seq ?? 0) - (right.seq ?? 0));
  for (const op of sorted) {
    if (op.kind === "request.create") {
      if (op.status === "applied") continue;
      pendingRequests.push({
        id: op.entity,
        title: String(op.payload.title ?? ""),
        asset: (op.payload.asset as string | null) ?? null,
        urgency: String(op.payload.urgency ?? "NORMAL"),
        at: op.at,
        status: op.status,
        photos: photos.filter((photo) => photo.targetId === op.entity).length,
      });
      continue;
    }
    const wo = byId.get(op.entity);
    if (!wo) continue;
    if (op.status === "conflict" || op.status === "rejected") {
      wo.issueCount += 1;
      continue;
    }
    if (op.status === "pending") wo.pendingCount += 1;
    apply(wo, op, items);
  }
  return {
    generatedAt: data.generated_at,
    fetchedAt: row.fetchedAt,
    profile: data.profile,
    workOrders,
    pendingRequests,
    machines: data.machines,
    items,
    failureCodes: data.failure_codes,
    symptoms: data.symptoms,
  };
}
