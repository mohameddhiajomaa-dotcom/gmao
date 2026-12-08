import { describe, expect, it } from "vitest";
import {
  ITEM_FILTER,
  PART_SEAL,
  snapshotFixture,
  STORE,
  TASK_CHECK,
  WO_A,
  WO_B,
} from "../fixtures";
import type { OutboxOp } from "./db";
import { buildView } from "./overlay";

let seq = 0;
function op(kind: OutboxOp["kind"], entity: string, payload: Record<string, unknown>): OutboxOp {
  seq += 1;
  return {
    seq,
    key: `key-${seq}`,
    kind,
    entity,
    at: new Date(Date.UTC(2026, 10, 22, 8, seq)).toISOString(),
    payload,
    status: "pending",
    createdAt: new Date().toISOString(),
  };
}

const row = (orphans: string[] = []) => ({
  id: "current" as const,
  data: snapshotFixture(),
  fetchedAt: new Date().toISOString(),
  orphans,
});

describe("Vue du terrain : instantané + saisies en attente (lot 26.2)", () => {
  it("démarrer, chronomètre et résultat de tâche se voient tout de suite", () => {
    const start = op("work_order.start", WO_A, { work_order: WO_A });
    const timer = op("timer.start", WO_A, { work_order: WO_A });
    const result = op("task.result", WO_A, {
      work_order: WO_A,
      task: TASK_CHECK,
      result: "OK",
      measured_value: null,
      comment: "",
    });
    const view = buildView(row(), [start, timer, result], []);
    const wo = view!.workOrders.find((item) => item.id === WO_A)!;
    expect(wo.base_state).toBe("IN_PROGRESS");
    expect(wo.actual_start).toBe(start.at);
    expect(wo.timerStartedAt).toBe(timer.at);
    const task = wo.tasks.find((item) => item.id === TASK_CHECK)!;
    expect([task.result, task.pending]).toEqual(["OK", true]);
    expect(wo.pendingCount).toBe(3);
  });

  it("arrêter le chronomètre en cours du serveur l'arrête à l'écran", () => {
    const view = buildView(row(), [op("timer.stop", WO_B, { work_order: WO_B })], []);
    expect(view!.workOrders.find((item) => item.id === WO_B)!.timerStartedAt).toBeNull();
  });

  it("ajoute les quantités sorties, les pièces ajoutées et les DI en attente", () => {
    const newPart = "0193a1b2-0000-7000-8000-00000000b0ff";
    const view = buildView(
      row(),
      [
        op("part.issue", WO_A, { work_order: WO_A, part: PART_SEAL, quantity: "1" }),
        op("part.issue", WO_A, {
          work_order: WO_A,
          new_part: newPart,
          item: ITEM_FILTER,
          warehouse: STORE,
          quantity: "2",
        }),
        op("request.create", "req-1", { id: "req-1", title: "Bruit anormal", asset: null }),
      ],
      [],
    );
    const wo = view!.workOrders.find((item) => item.id === WO_A)!;
    const seal = wo.parts.find((part) => part.id === PART_SEAL)!;
    expect([seal.quantity_used, seal.available]).toEqual(["1.000", "9.000"]);
    const added = wo.parts.find((part) => part.id === newPart)!;
    expect([added.item_code, added.quantity_used, added.local]).toEqual(["FLT-10", "2.000", true]);
    const filter = view!.items.find((item) => item.id === ITEM_FILTER)!;
    expect(filter.warehouses[0].available).toBe("4.000");
    expect(view!.pendingRequests.map((request) => request.title)).toEqual(["Bruit anormal"]);
  });

  it("marque les OT sortis de la liste et compte les problèmes", () => {
    const conflict = {
      ...op("task.result", WO_A, { work_order: WO_A }),
      status: "conflict" as const,
    };
    const view = buildView(row([WO_A]), [conflict], []);
    const wo = view!.workOrders.find((item) => item.id === WO_A)!;
    expect([wo.orphan, wo.issueCount, wo.pendingCount]).toEqual([true, 1, 0]);
  });
});
