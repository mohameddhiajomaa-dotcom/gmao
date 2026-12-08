import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { workOrder, WO_ID } from "./fixtures";

const PLAN = "0193a1b2-0000-7000-8000-00000000b001";
const candidate = {
  pm_plan: PLAN,
  code: "PM-PR-400-1",
  name: "Visite mensuelle",
  target_code: "PR-400",
  schedule_mode: "FIXED",
  due_date: "2026-12-01",
  days_left: 2,
  overdue: false,
  meter_left: null,
  next_if_kept: "2027-01-01",
  next_if_reset: "2026-12-29",
};

describe("fenêtre d'opportunité sur l'OT correctif (bloc 3.2)", () => {
  let posted: Record<string, unknown>[];

  function serve(candidates: object[]) {
    posted = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-orders/:id/transitions/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/", () => HttpResponse.json(workOrder())),
      http.get("*/api/v1/work-orders/:id/opportunities/", () =>
        HttpResponse.json({ candidates, accepted: [], can_accept: true }),
      ),
      http.post("*/api/v1/work-orders/:id/opportunities/", async ({ request }) => {
        posted.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json(
          {
            candidates: [],
            accepted: [{ ...candidate, keep_anchor: true, applied_at: null }],
            can_accept: true,
          },
          { status: 201 },
        );
      }),
      http.get("*/api/v1/lookups/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/teams/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-orders/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
    );
  }

  beforeEach(() => tokenStore.set("token"));

  async function openBanner() {
    const view = renderWithRouter(`/work-orders/${WO_ID}`);
    const banner = await screen.findByRole("region", {
      name: "Intervention préventive à réaliser maintenant",
    });
    return { ...view, banner };
  }

  it("propose la préventive et garde l'ancrage par défaut", async () => {
    serve([candidate]);
    const { user, banner } = await openBanner();
    expect(banner).toHaveTextContent("PM-PR-400-1");
    expect(banner).toHaveTextContent("dans 2 j");
    await user.click(within(banner).getByRole("button", { name: "Réaliser pendant cet OT" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("radio", { name: /Garder l'ancrage/ })).toBeChecked();
    expect(dialog).toHaveTextContent("01/01/2027");
    await user.click(within(dialog).getByRole("button", { name: "Confirmer" }));
    await waitFor(() => expect(posted).toEqual([{ pm_plan: PLAN, keep_anchor: true }]));
  });

  it("recale si on le choisit", async () => {
    serve([candidate]);
    const { user, banner } = await openBanner();
    await user.click(within(banner).getByRole("button", { name: "Réaliser pendant cet OT" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("radio", { name: /Recaler/ }));
    await user.click(within(dialog).getByRole("button", { name: "Confirmer" }));
    await waitFor(() => expect(posted).toEqual([{ pm_plan: PLAN, keep_anchor: false }]));
  });

  it("n'affiche rien sans préventive à réaliser", async () => {
    serve([]);
    renderWithRouter(`/work-orders/${WO_ID}`);
    await screen.findByRole("tab", { name: "Général" });
    expect(screen.queryByText("Intervention préventive à réaliser maintenant")).toBeNull();
  });
});
