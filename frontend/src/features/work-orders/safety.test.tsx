import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { WORK_TECHNICIAN_PERMISSIONS } from "@/features/work-requests/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { workOrder, WO_ID } from "./fixtures";

const GLOVES = "0193a1b2-0000-7000-8000-000000000f51";
const HELMET = "0193a1b2-0000-7000-8000-000000000f52";
const ppe = [
  { id: GLOVES, domain: "ppe", code: "GANTS", label_fr: "Gants de protection", is_active: true },
  { id: HELMET, domain: "ppe", code: "CASQUE", label_fr: "Casque", is_active: true },
];
const lockStep = {
  id: "l1",
  phase: "LOCK",
  sequence: 1,
  isolation_point: "Sectionneur Q1",
  energy_type: "ELECTRICAL",
  instruction: "",
  done_by_name: null,
  done_at: null,
  verified_by_name: null,
  verified_at: null,
};
const unlockStep = { ...lockStep, id: "u1", phase: "UNLOCK" };
const permit = {
  id: "p1",
  permit_type: "HOT_WORK",
  number: "PF-001",
  status: "DRAFT",
  issued_by_name: null,
  issued_at: null,
  valid_from: "2026-11-09T07:00:00Z",
  valid_to: "2026-11-09T17:00:00Z",
  conditions: "",
  is_valid_now: false,
};

describe("onglet Sécurité", () => {
  let patches: unknown[];
  let stepsPosted: unknown[];
  let completed: string[];

  beforeEach(() => {
    tokenStore.set("token");
    patches = [];
    stepsPosted = [];
    completed = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-orders/:id/transitions/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/", () =>
        HttpResponse.json(
          workOrder({
            requires_loto: true,
            requires_permit: true,
            ppe: [{ id: GLOVES, label: "Gants de protection" }],
            loto_done: { lock: "0/1", unlock: "0/1" },
          }),
        ),
      ),
      http.patch("*/api/v1/work-orders/:id/", async ({ request }) => {
        patches.push(await request.json());
        return HttpResponse.json(workOrder());
      }),
      http.get("*/api/v1/lookups/", () => HttpResponse.json(page(ppe))),
      http.get("*/api/v1/work-orders/:id/loto-steps/", () =>
        HttpResponse.json([lockStep, unlockStep]),
      ),
      http.post("*/api/v1/work-orders/:id/loto-steps/", async ({ request }) => {
        const body = await request.json();
        stepsPosted.push(body);
        return HttpResponse.json({ ...lockStep, id: "l2", ...(body as object) }, { status: 201 });
      }),
      http.post("*/api/v1/work-orders/:id/loto-steps/:stepId/complete/", ({ params }) => {
        completed.push(String(params.stepId));
        return HttpResponse.json({ ...lockStep, done_by_name: "Nadia Ben Salah" });
      }),
      http.get("*/api/v1/work-orders/:id/permits/", () => HttpResponse.json([permit])),
    );
  });

  async function openSafety() {
    const view = renderWithRouter(`/work-orders/${WO_ID}`);
    await view.user.click(await screen.findByRole("tab", { name: /Sécurité/ }));
    return view;
  }

  it("signale la sécurité reprise de la fiche machine (bloc 3.1)", async () => {
    server.use(
      http.get("*/api/v1/work-orders/:id/", () =>
        HttpResponse.json(workOrder({ safety_from_machine: true })),
      ),
    );
    await openSafety();
    expect(await screen.findByText(/Repris de la fiche machine/)).toBeInTheDocument();
  });

  it("coche un EPI requis", async () => {
    const { user } = await openSafety();
    await user.click(await screen.findByRole("checkbox", { name: "Casque" }));
    await waitFor(() => expect(patches).toHaveLength(1));
    expect(patches[0]).toEqual({ version: 3, ppe_ids: [GLOVES, HELMET] });
  });

  it("ajoute une étape de consignation et la marque faite", async () => {
    const { user } = await openSafety();
    const locks = await screen.findByRole("region", { name: "Consignation" });
    await user.type(within(locks).getByLabelText("Point d'isolement"), "Vanne V3");
    await user.selectOptions(within(locks).getByLabelText("Énergie"), "HYDRAULIC");
    await user.click(within(locks).getByRole("button", { name: "Ajouter l'étape" }));
    await waitFor(() => expect(stepsPosted).toHaveLength(1));
    expect(stepsPosted[0]).toMatchObject({
      phase: "LOCK",
      isolation_point: "Vanne V3",
      energy_type: "HYDRAULIC",
    });
    await user.click(within(locks).getByRole("button", { name: "Fait : Sectionneur Q1" }));
    await waitFor(() => expect(completed).toEqual(["l1"]));
  });

  it("la déconsignation attend la fin de la consignation", async () => {
    await openSafety();
    const unlocks = await screen.findByRole("region", { name: "Déconsignation" });
    expect(within(unlocks).getByRole("button", { name: "Fait : Sectionneur Q1" })).toBeDisabled();
  });

  it("le technicien ne délivre pas de permis", async () => {
    server.use(
      http.get("*/api/v1/me/", () =>
        HttpResponse.json({
          ...meFixture,
          roles: [{ code: "technician", name: "Technicien", site_id: SITE_SFX }],
          permissions: { [SITE_SFX]: WORK_TECHNICIAN_PERMISSIONS },
        }),
      ),
    );
    await openSafety();
    expect(await screen.findByText("PF-001")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Délivrer" })).toBeNull();
  });

  it("le responsable voit « Délivrer »", async () => {
    await openSafety();
    expect(await screen.findByRole("button", { name: "Délivrer" })).toBeInTheDocument();
  });
});
