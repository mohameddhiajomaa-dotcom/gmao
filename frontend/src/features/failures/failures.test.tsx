import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const WO = "0193a1b2-0000-7000-8000-000000000f61";
const MEC = "0193a1b2-0000-7000-8000-000000000f62";
const FUI = "0193a1b2-0000-7000-8000-000000000f63";
const JOINT = "0193a1b2-0000-7000-8000-000000000f64";
const REMPL = "0193a1b2-0000-7000-8000-000000000f65";

const tree = [
  {
    id: MEC,
    code: "MEC",
    label: "Mécanique",
    level: "CLASS",
    synonyms: [],
    children: [
      {
        id: FUI,
        code: "MEC-FUI",
        label: "Fuite (graisse, huile)",
        level: "PROBLEM",
        synonyms: ["Perte d'huile"],
        children: [
          {
            id: JOINT,
            code: "MEC-FUI-C1",
            label: "Joint détérioré",
            level: "CAUSE",
            synonyms: [],
            children: [
              {
                id: REMPL,
                code: "MEC-FUI-C1-R1",
                label: "Remplacement du joint",
                level: "REMEDY",
                synonyms: [],
                children: [],
              },
            ],
          },
        ],
      },
    ],
  },
];

const row = {
  id: WO,
  code: "OT-2026-00142",
  title: "Fuite vérin coussin",
  site_code: "SFX",
  asset: "0193a1b2-0000-7000-8000-000000000f66",
  target_code: "PR-400",
  failure_class: MEC,
  failure_class_label: "Mécanique",
  failure_observed: "Dégagement d'huile au vérin",
  symptom_label: "Fuite",
  base_state: "CLOSED",
  actual_end: "2026-11-10T10:00:00Z",
};

describe("défaillances à classer (bloc 1)", () => {
  let posted: unknown[];

  beforeEach(() => {
    posted = [];
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/failures/to-classify/", () => HttpResponse.json(page([row]))),
      http.get("*/api/v1/failure-codes/tree/", () => HttpResponse.json(tree)),
      http.post("*/api/v1/work-orders/:id/classify-failure/", async ({ request }) => {
        posted.push(await request.json());
        return HttpResponse.json({ id: WO });
      }),
    );
  });

  it("liste les défaillances à classer et en classe une", async () => {
    const { user } = renderWithRouter("/failures/to-classify");
    const table = await screen.findByRole("table", { name: "Défaillances à classer" });
    const line = within(table).getByRole("row", { name: /OT-2026-00142/ });
    expect(line).toHaveTextContent("Dégagement d'huile au vérin");
    expect(line).toHaveTextContent("PR-400");
    await user.click(within(line).getByRole("button", { name: "Classer · OT-2026-00142" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(await within(dialog).findByLabelText("Mode de défaillance"), FUI);
    await user.selectOptions(within(dialog).getByLabelText("Cause"), JOINT);
    await user.selectOptions(within(dialog).getByLabelText("Remède"), REMPL);
    expect(within(dialog).getByLabelText("Ajouter le constat comme synonyme")).toBeChecked();
    await user.click(within(dialog).getByRole("button", { name: "Classer" }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toEqual({
      failure_problem: FUI,
      failure_cause: JOINT,
      failure_remedy: REMPL,
      add_synonym: true,
    });
  });

  it("le technicien n'a pas accès à la file", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    const { router } = renderWithRouter("/failures/to-classify");
    await waitFor(() => expect(router.state.location.pathname).toBe("/"));
  });
});
