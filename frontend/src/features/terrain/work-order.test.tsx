import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  CODE_CAUSE,
  CODE_CLASS,
  CODE_PROBLEM,
  CODE_REMEDY,
  ITEM_FILTER,
  PART_SEAL,
  STEP_LOCK,
  STEP_UNLOCK,
  STORE,
  TASK_CHECK,
  TASK_MEASURE,
  TECH,
  WO_A,
} from "./fixtures";
import type { OutboxOp } from "./offline/db";
import { openTerrainDb } from "./offline/db";
import { cleanupTerrain, queued, renderTerrain } from "./test-utils";

const PATH = `/terrain/work-orders/${WO_A}`;
let seq = 0;
function done(kind: OutboxOp["kind"], payload: Record<string, unknown> = {}): OutboxOp {
  seq += 1;
  return {
    key: `seed-${seq}`,
    kind,
    entity: WO_A,
    at: new Date(Date.now() - 60_000 + seq).toISOString(),
    payload: { work_order: WO_A, ...payload },
    status: "pending",
    createdAt: new Date().toISOString(),
  };
}
const startedOps = () => [done("loto.complete", { step: STEP_LOCK }), done("work_order.start")];

describe("Application terrain : fiche OT (lot 26.3)", () => {
  beforeEach(() => {
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
      beginPath: vi.fn(),
      moveTo: vi.fn(),
      lineTo: vi.fn(),
      stroke: vi.fn(),
      fillRect: vi.fn(),
    } as unknown as CanvasRenderingContext2D);
    vi.spyOn(HTMLCanvasElement.prototype, "toDataURL").mockReturnValue(
      "data:image/png;base64,iVBORw0KGgo=",
    );
  });
  afterEach(async () => {
    vi.restoreAllMocks();
    await cleanupTerrain();
  });

  it("consignation, démarrage, chrono : chaque geste part en file et se voit tout de suite", async () => {
    const { user } = await renderTerrain(PATH);
    const start = await screen.findByRole("button", { name: "Démarrer l'intervention" });
    expect(start).toBeDisabled();
    expect(screen.getByText("Faites d'abord la consignation.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Fait : Sectionneur Q1 (Consignation)" }));
    await waitFor(() => expect(start).toBeEnabled());
    await user.click(start);
    await user.click(await screen.findByRole("button", { name: "Démarrer le chrono" }));
    expect(await screen.findByRole("button", { name: "Arrêter le chrono" })).toBeInTheDocument();
    expect(screen.getByRole("timer")).toHaveTextContent(/00:00:0\d/);
    await user.click(screen.getByRole("button", { name: "Arrêter le chrono" }));
    await screen.findByRole("button", { name: "Démarrer le chrono" });
    const ops = await queued();
    expect(ops.map((op) => op.kind)).toEqual([
      "loto.complete",
      "work_order.start",
      "timer.start",
      "timer.stop",
    ]);
    expect(ops[0].payload).toEqual({ work_order: WO_A, step: STEP_LOCK });
  });

  it("tâches : OK d'un contrôle, mesure hors tolérance affichée NOK", async () => {
    const { user } = await renderTerrain(PATH, { ops: startedOps() });
    await user.click(
      await screen.findByRole("button", { name: "OK : Contrôler l'absence de fuite" }),
    );
    await user.type(screen.getByLabelText("Valeur mesurée : Mesurer la pression"), "7");
    const measure = screen.getByRole("listitem", { name: "Mesurer la pression" });
    await user.click(within(measure).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() =>
      expect(screen.getByRole("listitem", { name: "Mesurer la pression" })).toHaveTextContent(
        "Résultat : NOK",
      ),
    );
    const results = await queued("task.result");
    expect(results.map((op) => op.payload)).toEqual([
      expect.objectContaining({
        task: TASK_CHECK,
        result: "OK",
        original: { result: "", measured_value: null, comment: "" },
      }),
      expect.objectContaining({ task: TASK_MEASURE, result: "NOK", measured_value: "7" }),
    ]);
  });

  it("pièces : sortie d'une pièce prévue et ajout d'une pièce du stock du site", async () => {
    const { user } = await renderTerrain(PATH, { ops: startedOps() });
    const seal = await screen.findByRole("listitem", { name: "JNT-80" });
    await user.click(within(seal).getByRole("button", { name: "Sortir" }));
    await waitFor(() =>
      expect(screen.getByRole("listitem", { name: "JNT-80" })).toHaveTextContent(
        "Prévu 2 · Sorti 2 · Dispo 8 pce",
      ),
    );
    await user.click(screen.getByRole("button", { name: "Ajouter une pièce" }));
    await user.selectOptions(screen.getByLabelText("Article"), ITEM_FILTER);
    await user.click(screen.getByRole("button", { name: "Sortir cette pièce" }));
    expect(await screen.findByRole("listitem", { name: "FLT-10" })).toBeInTheDocument();
    const issues = await queued("part.issue");
    expect(issues[0].payload).toEqual({
      work_order: WO_A,
      part: PART_SEAL,
      warehouse: STORE,
      quantity: "2",
    });
    expect(issues[1].payload).toMatchObject({ item: ITEM_FILTER, warehouse: STORE, quantity: "1" });
    expect(issues[1].payload.new_part).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("pièce suivie par numéro de série : renvoi vers la fiche complète", async () => {
    await renderTerrain(PATH, { ops: startedOps() });
    const motor = await screen.findByRole("listitem", { name: "MOT-15" });
    expect(within(motor).getByText(/suivie par n° de série/)).toBeInTheDocument();
    expect(within(motor).queryByRole("button", { name: "Sortir" })).not.toBeInTheDocument();
  });

  it("clôture : chaîne des codes et rapport, puis terminer et signer", async () => {
    const { user } = await renderTerrain(PATH, { ops: startedOps() });
    await user.selectOptions(await screen.findByLabelText("Classe"), CODE_CLASS);
    await user.selectOptions(screen.getByLabelText("Problème"), CODE_PROBLEM);
    await user.selectOptions(screen.getByLabelText("Cause"), CODE_CAUSE);
    await user.selectOptions(screen.getByLabelText("Remède"), CODE_REMEDY);
    await user.type(screen.getByLabelText("Rapport d'intervention"), "Joint changé, essai OK.");
    await user.click(screen.getByRole("button", { name: "Enregistrer la clôture" }));
    await waitFor(async () => expect(await queued("closure.save")).toHaveLength(1));
    const [save] = await queued("closure.save");
    expect(save.payload.fields).toEqual({
      failure_class: CODE_CLASS,
      failure_problem: CODE_PROBLEM,
      failure_cause: CODE_CAUSE,
      failure_remedy: CODE_REMEDY,
      completion_report: "Joint changé, essai OK.",
    });
    expect(save.payload.original).toEqual({
      failure_class: null,
      failure_problem: null,
      failure_cause: null,
      failure_remedy: null,
      completion_report: "",
    });

    const finish = screen.getByRole("button", { name: "Terminer l'intervention" });
    expect(finish).toBeDisabled();
    await user.click(
      screen.getByRole("button", { name: "Fait : Sectionneur Q1 (Déconsignation)" }),
    );
    await waitFor(() => expect(finish).toBeEnabled());
    await user.click(finish);
    const pad = await screen.findByLabelText("Zone de signature");
    fireEvent.pointerDown(pad, { clientX: 10, clientY: 10, pointerId: 1 });
    fireEvent.pointerMove(pad, { clientX: 40, clientY: 30, pointerId: 1 });
    fireEvent.pointerUp(pad, { pointerId: 1 });
    await user.click(screen.getByRole("button", { name: "Signer" }));
    expect(await screen.findByText(/Signé par Sami Trabelsi/)).toBeInTheDocument();
    const kinds = (await queued()).map((op) => op.kind);
    expect(kinds.slice(-3)).toEqual(["loto.complete", "work_order.complete", "closure.sign"]);
    const [sign] = await queued("closure.sign");
    expect(sign.payload).toMatchObject({ name: "Sami Trabelsi" });
    expect(String(sign.payload.image)).toMatch(/^data:image\/png/);
    expect((await queued("loto.complete")).at(-1)?.payload.step).toBe(STEP_UNLOCK);
  });

  it("photos avant et après gardées sur le téléphone", async () => {
    const { user } = await renderTerrain(PATH);
    const before = await screen.findByLabelText("Photo avant");
    await user.upload(
      before,
      new File([new Uint8Array([1, 2, 3])], "avant.jpg", { type: "image/jpeg" }),
    );
    expect(await screen.findByText("1 photo(s) en attente d'envoi")).toBeInTheDocument();
    const [photo] = await openTerrainDb(TECH.id).photos.toArray();
    expect([photo.target, photo.targetId, photo.phase]).toEqual(["work_order", WO_A, "BEFORE"]);
  });
});
