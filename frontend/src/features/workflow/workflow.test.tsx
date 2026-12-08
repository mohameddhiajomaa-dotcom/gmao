import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { STATUS_IDS, statuses } from "@/features/work-orders/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const transitions = [
  {
    id: "t1",
    from_status: STATUS_IDS.APPROVED,
    to_status: STATUS_IDS.IN_PROGRESS,
    required_permission: "work.execute_workorder",
    comment_required: false,
    wo_type_categories: [],
  },
];

describe("workflow des OT", () => {
  let statusPatches: unknown[];
  let transitionPatches: unknown[];

  beforeEach(() => {
    tokenStore.set("token");
    statusPatches = [];
    transitionPatches = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-order-statuses/", () => HttpResponse.json(page(statuses))),
      http.get("*/api/v1/work-order-transitions/", () => HttpResponse.json(page(transitions))),
      http.patch("*/api/v1/work-order-statuses/:id/", async ({ request }) => {
        const body = await request.json();
        statusPatches.push(body);
        return HttpResponse.json({ ...statuses[1], ...(body as object) });
      }),
      http.patch("*/api/v1/work-order-transitions/:id/", async ({ request }) => {
        const body = await request.json();
        transitionPatches.push(body);
        return HttpResponse.json({ ...transitions[0], ...(body as object) });
      }),
    );
  });

  it("renomme un statut", async () => {
    const { user } = renderWithRouter("/administration/workflow");
    const label = await screen.findByLabelText("Libellé de Approuvé");
    await user.clear(label);
    await user.type(label, "Validé");
    const row = label.closest("tr") as HTMLElement;
    await user.click(within(row).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(statusPatches).toHaveLength(1));
    expect(statusPatches[0]).toMatchObject({ label_fr: "Validé" });
  });

  it("rend un commentaire obligatoire sur une transition", async () => {
    const { user } = renderWithRouter("/administration/workflow");
    await user.click(await screen.findByLabelText("Commentaire obligatoire : Approuvé → En cours"));
    await waitFor(() => expect(transitionPatches).toEqual([{ comment_required: true }]));
  });

  it("en lecture seule sans le droit de modifier", async () => {
    server.use(
      http.get("*/api/v1/me/", () =>
        HttpResponse.json({
          ...meFixture,
          roles: [{ code: "management", name: "Direction", site_id: null }],
          permissions: {
            "*": ["work.view_workorderstatus", "work.view_workordertransition"],
          },
        }),
      ),
    );
    renderWithRouter("/administration/workflow");
    expect((await screen.findAllByText("Approuvé"))[0]).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Enregistrer" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Workflow des OT" })).toBeNull();
  });
});
