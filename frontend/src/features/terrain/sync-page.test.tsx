import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { PART_SEAL, TASK_CHECK, WO_A, WO_B } from "./fixtures";
import type { OutboxOp } from "./offline/db";
import { cleanupTerrain, queued, renderTerrain } from "./test-utils";

function issue(
  kind: OutboxOp["kind"],
  entity: string,
  status: "conflict" | "rejected",
  result: Partial<NonNullable<OutboxOp["result"]>>,
  payload: Record<string, unknown> = {},
): OutboxOp {
  return {
    key: `${kind}-${entity}`,
    kind,
    entity,
    at: new Date().toISOString(),
    payload: { work_order: entity, ...payload },
    status,
    createdAt: new Date().toISOString(),
    result: {
      key: `${kind}-${entity}`,
      status: status === "conflict" ? "CONFLICT" : "REJECTED",
      entity,
      code: "",
      message: "",
      errors: {},
      detail: {},
      result: {},
      ...result,
    },
  };
}

const fieldConflict = issue(
  "task.result",
  WO_A,
  "conflict",
  {
    code: "changed",
    message: "Modifié entre-temps sur le serveur.",
    detail: { fields: [{ field: "result", label: "résultat", mine: "OK", server: "NOK" }] },
  },
  { task: TASK_CHECK, result: "OK" },
);
const stockConflict = issue(
  "part.issue",
  WO_B,
  "conflict",
  {
    code: "stock_short",
    message: "Stock insuffisant.",
    detail: { available: "2.000", requested: "5.000" },
  },
  { part: PART_SEAL, quantity: "5" },
);
const refused = issue("work_order.complete", "0193a1b2-0000-7000-8000-00000000d0c3", "rejected", {
  code: "conditions_missing",
  message: "Conditions manquantes pour « Terminé ».",
  errors: { conditions: ["Déconsignation à faire : Q1"] },
});

describe("Application terrain : synchro (lot 26.3)", () => {
  afterEach(cleanupTerrain);

  it("liste l'attente et la dernière synchro ; « Synchroniser maintenant » envoie", async () => {
    const pendingOp: OutboxOp = {
      key: "pending-1",
      kind: "timer.start",
      entity: WO_A,
      at: new Date().toISOString(),
      payload: { work_order: WO_A },
      status: "pending",
      createdAt: new Date().toISOString(),
    };
    const { user, sent } = await renderTerrain("/terrain/sync", { ops: [pendingOp] });
    const waiting = await screen.findByRole("region", { name: "En attente d'envoi (1)" });
    expect(within(waiting).getByText("Chrono démarré · OT-2026-00151")).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "Synchroniser maintenant" }));
    await waitFor(() => expect(sent.map((op) => op.kind)).toContain("timer.start"));
    expect(await screen.findByText(/Dernière synchro/)).toBeInTheDocument();
  });

  it("conflit de champ : les deux valeurs et les deux choix", async () => {
    const { user } = await renderTerrain("/terrain/sync", { ops: [fieldConflict] });
    const card = await screen.findByRole("listitem", { name: "Résultat de tâche · OT-2026-00151" });
    expect(within(card).getByRole("cell", { name: "OK" })).toBeInTheDocument();
    expect(within(card).getByRole("cell", { name: "NOK" })).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "Garder ma saisie" }));
    await waitFor(async () => {
      const [again] = await queued("task.result");
      expect(again.status).toBe("pending");
      expect(again.payload.force).toBe(true);
      expect(again.key).not.toBe(fieldConflict.key);
    });
  });

  it("stock insuffisant : sortir le disponible, changer la quantité ou abandonner", async () => {
    const { user } = await renderTerrain("/terrain/sync", { ops: [stockConflict] });
    const card = await screen.findByRole("listitem", { name: "Sortie de pièce · OT-2026-00142" });
    expect(within(card).getByText("Disponible : 2 · demandé : 5")).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Sortir le disponible" })).toBeEnabled();
    expect(within(card).getByRole("button", { name: "Abandonner" })).toBeInTheDocument();
    const quantity = within(card).getByLabelText("Nouvelle quantité");
    await user.clear(quantity);
    await user.type(quantity, "2");
    await user.click(within(card).getByRole("button", { name: "Modifier la quantité" }));
    await waitFor(async () => {
      const [again] = await queued("part.issue");
      expect([again.status, again.payload.quantity]).toEqual(["pending", "2"]);
    });
  });

  it("refus : le message, réessayer ou abandonner", async () => {
    const { user } = await renderTerrain("/terrain/sync", { ops: [refused] });
    const card = await screen.findByRole("listitem", { name: /Fin d'intervention/ });
    expect(within(card).getByText("Conditions manquantes pour « Terminé ».")).toBeInTheDocument();
    expect(within(card).getByText("Déconsignation à faire : Q1")).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "Abandonner" }));
    await waitFor(async () => expect(await queued()).toHaveLength(0));
    expect(await screen.findByText("Rien à régler.")).toBeInTheDocument();
  });
});
