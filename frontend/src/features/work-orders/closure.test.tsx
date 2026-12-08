import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { workOrder, WO_ID } from "./fixtures";

const id = (n: number) => `0193a1b2-0000-7000-8000-0000000010${String(n).padStart(2, "0")}`;
const tree = [
  {
    id: id(1),
    code: "MEC",
    label: "Mécanique",
    level: "CLASS",
    children: [
      {
        id: id(2),
        code: "MEC-FUI",
        label: "Fuite (graisse, huile)",
        level: "PROBLEM",
        synonyms: ["Dégagement d'huile"],
        children: [
          {
            id: id(3),
            code: "MEC-FUI-C1",
            label: "Joint détérioré",
            level: "CAUSE",
            children: [
              {
                id: id(4),
                code: "MEC-FUI-C1-R1",
                label: "Remplacement du joint",
                level: "REMEDY",
                children: [],
              },
            ],
          },
        ],
      },
    ],
  },
  {
    id: id(5),
    code: "ELE",
    label: "Électrique",
    level: "CLASS",
    children: [
      { id: id(6), code: "ELE-DIS", label: "Disjonction", level: "PROBLEM", children: [] },
    ],
  },
];

const checks = [
  { key: "codes", label: "Codes de défaillance (classe, problème, cause, remède)", ok: false },
  { key: "hours", label: "Heures réelles (au moins un pointage terminé)", ok: true },
  { key: "report", label: "Rapport d'intervention", ok: false },
  { key: "signature", label: "Signature", ok: false },
];

describe("onglet Clôture", () => {
  let patches: unknown[];
  let signatures: Record<string, string>[];
  let pdfRequested: boolean;
  let cleared: boolean;

  beforeEach(() => {
    tokenStore.set("token");
    patches = [];
    signatures = [];
    pdfRequested = false;
    cleared = false;
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
      beginPath: vi.fn(),
      moveTo: vi.fn(),
      lineTo: vi.fn(),
      stroke: vi.fn(),
      clearRect: vi.fn(),
      fillRect: vi.fn(),
      lineWidth: 2,
      lineCap: "round",
      strokeStyle: "#000",
      fillStyle: "#fff",
    } as unknown as CanvasRenderingContext2D);
    vi.spyOn(HTMLCanvasElement.prototype, "toDataURL").mockReturnValue(
      "data:image/png;base64,iVBORw0KGgo=",
    );
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-orders/:id/transitions/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/closure-check/", () => HttpResponse.json(checks)),
      http.get("*/api/v1/failure-codes/tree/", () => HttpResponse.json(tree)),
      http.get("*/api/v1/work-orders/:id/", () =>
        HttpResponse.json(workOrder({ base_state: "COMPLETED", production_stopped: false })),
      ),
      http.patch("*/api/v1/work-orders/:id/closure/", async ({ request }) => {
        patches.push(await request.json());
        return HttpResponse.json(workOrder({ base_state: "COMPLETED" }), {
          headers: { "X-Signature-Cleared": cleared ? "1" : "0" },
        });
      }),
      http.post("*/api/v1/work-orders/:id/sign/", async ({ request }) => {
        signatures.push((await request.json()) as Record<string, string>);
        return HttpResponse.json(
          workOrder({
            base_state: "COMPLETED",
            signed_by_name: "Nadia Ben Salah",
            signed_at: "2026-11-09T10:00:00Z",
          }),
        );
      }),
      http.get("*/api/v1/work-orders/:id/pdf/", () => {
        pdfRequested = true;
        return new HttpResponse("%PDF-1.7", {
          headers: { "Content-Type": "application/pdf" },
        });
      }),
      http.get("*/api/v1/assets/", () => HttpResponse.json(page([]))),
    );
  });

  afterEach(() => vi.restoreAllMocks());

  async function openClosure() {
    const view = renderWithRouter(`/work-orders/${WO_ID}`);
    await view.user.click(await screen.findByRole("tab", { name: "Clôture" }));
    return view;
  }

  it("affiche les conditions de clôture", async () => {
    await openClosure();
    const list = await screen.findByRole("list", { name: "Conditions de clôture" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(4);
    expect(items[0]).toHaveTextContent("À faire");
    expect(items[1]).toHaveTextContent("OK");
  });

  it("filtre les problèmes selon la classe et enregistre les quatre codes", async () => {
    const { user } = await openClosure();
    const problem = await screen.findByLabelText("Problème");
    expect(within(problem).queryByRole("option", { name: /MEC-FUI/ })).toBeNull();
    await user.selectOptions(screen.getByLabelText("Classe"), id(1));
    expect(within(problem).getByRole("option", { name: /MEC-FUI/ })).toBeInTheDocument();
    expect(within(problem).queryByRole("option", { name: /ELE-DIS/ })).toBeNull();
    await user.selectOptions(problem, id(2));
    await user.selectOptions(screen.getByLabelText("Cause"), id(3));
    await user.selectOptions(screen.getByLabelText("Remède"), id(4));
    await user.type(screen.getByLabelText("Rapport d'intervention"), "Joints remplacés");
    await user.click(screen.getByRole("button", { name: "Enregistrer la clôture" }));
    await waitFor(() => expect(patches).toHaveLength(1));
    expect(patches[0]).toMatchObject({
      version: 3,
      failure_class: id(1),
      failure_problem: id(2),
      failure_cause: id(3),
      failure_remedy: id(4),
      completion_report: "Joints remplacés",
    });
  });

  it("trouve le mode par un synonyme, sans accent (bloc 1)", async () => {
    const { user } = await openClosure();
    await user.type(
      await screen.findByLabelText("Rechercher un mode de défaillance"),
      "degagement",
    );
    await user.click(
      await screen.findByRole("button", { name: /MEC-FUI · Fuite \(graisse, huile\)/ }),
    );
    expect(screen.getByLabelText("Classe")).toHaveValue(id(1));
    expect(screen.getByLabelText("Problème")).toHaveValue(id(2));
  });

  it("« Autre — à classer » envoie le constat du technicien (bloc 1)", async () => {
    const { user } = await openClosure();
    await user.selectOptions(await screen.findByLabelText("Classe"), id(1));
    await user.selectOptions(screen.getByLabelText("Problème"), "__other__");
    expect(screen.queryByLabelText("Cause")).toBeNull();
    await user.type(screen.getByLabelText("Constat"), "Dégagement d'huile au vérin");
    await user.click(screen.getByRole("button", { name: "Enregistrer la clôture" }));
    await waitFor(() => expect(patches).toHaveLength(1));
    expect(patches[0]).toMatchObject({
      failure_class: id(1),
      failure_problem: null,
      failure_to_classify: true,
      failure_observed: "Dégagement d'huile au vérin",
    });
  });

  it("signe le rapport", async () => {
    const { user } = await openClosure();
    const pad = await screen.findByLabelText("Zone de signature");
    fireEvent.pointerDown(pad, { clientX: 10, clientY: 10, pointerId: 1 });
    fireEvent.pointerMove(pad, { clientX: 40, clientY: 30, pointerId: 1 });
    fireEvent.pointerUp(pad, { pointerId: 1 });
    await user.click(screen.getByRole("button", { name: "Signer" }));
    await waitFor(() => expect(signatures).toHaveLength(1));
    expect(signatures[0].name).toBe("Nadia Ben Salah");
    expect(signatures[0].image.startsWith("data:image/png")).toBe(true);
  });

  it("prévient quand une modification efface la signature", async () => {
    cleared = true;
    const { user } = await openClosure();
    await user.type(await screen.findByLabelText("Rapport d'intervention"), "Complément");
    await user.click(screen.getByRole("button", { name: "Enregistrer la clôture" }));
    expect(await screen.findByText(/signature a été effacée/)).toBeInTheDocument();
  });

  it("ouvre le bon de travail en PDF", async () => {
    const { user } = renderWithRouter(`/work-orders/${WO_ID}`);
    URL.createObjectURL = vi.fn(() => "blob:pdf");
    URL.revokeObjectURL = vi.fn();
    const open = vi.spyOn(window, "open").mockImplementation(() => null);
    await user.click(await screen.findByRole("button", { name: "Bon de travail (PDF)" }));
    await waitFor(() => expect(pdfRequested).toBe(true));
    await waitFor(() => expect(open).toHaveBeenCalled());
  });
});
