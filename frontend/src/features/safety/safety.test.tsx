import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { employee, external, EXTERNAL_ID, TECH_ID } from "@/features/employees/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const ISSUE = "0193a1b2-0000-7000-8000-000000000e91";
const GLOVES = "0193a1b2-0000-7000-8000-000000000e92";

function capture(method: "post" | "put", path: string, reply: () => object, status = 200) {
  const calls: unknown[] = [];
  server.use(
    http[method](`*/api/v1/${path}`, async ({ request }) => {
      const text = await request.text();
      calls.push(text ? JSON.parse(text) : null);
      return HttpResponse.json(reply(), { status });
    }),
  );
  return calls;
}

const issue = {
  id: ISSUE,
  employee: TECH_ID,
  employee_name: "Amine Ben Ali",
  ppe_type: GLOVES,
  ppe_label: "Gants de protection",
  size: "9",
  quantity: 1,
  issued_on: "2025-11-01",
  renewal_due_on: "2026-11-01",
  returned_on: null,
  replaced_by: null,
  notes: "",
  days_left: -3,
  is_open: true,
};

describe("EPI, accueils et intervenants externes (lot 23.1)", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/employees/me/", () => new HttpResponse(null, { status: 404 })),
      http.get("*/api/v1/employees/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/employees/:id/", ({ params }) =>
        HttpResponse.json(params.id === EXTERNAL_ID ? external : employee()),
      ),
      http.get("*/api/v1/employees/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/comments/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/users/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/teams/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/ppe-issues/", () => HttpResponse.json(page([issue]))),
      http.get("*/api/v1/safety-inductions/", () =>
        HttpResponse.json(
          page([
            {
              id: "0193a1b2-0000-7000-8000-000000000e93",
              employee: TECH_ID,
              employee_name: "Amine Ben Ali",
              site: SITE_SFX,
              site_code: "SFX",
              completed_on: "2026-01-10",
              valid_until: "2027-01-10",
              conducted_by: null,
              conducted_by_name: null,
              notes: "",
              days_left: 50,
            },
          ]),
        ),
      ),
      http.get("*/api/v1/lookups/", () =>
        HttpResponse.json(
          page([
            {
              id: GLOVES,
              domain: "ppe",
              code: "GANTS",
              label_fr: "Gants de protection",
              label_en: "",
              is_active: true,
            },
          ]),
        ),
      ),
      http.get("*/api/v1/employees/:id/external-profile/", () =>
        HttpResponse.json({
          prevention_plan_ref: "PP-014",
          prevention_plan_valid_until: "2026-12-31",
          intervention_start: "2026-09-01",
          intervention_end: "2026-12-31",
          access_badge: "B-12",
          notes: "",
        }),
      ),
    );
  });

  it("montre les EPI en retard, renouvelle et remet un EPI", async () => {
    const renewed = capture("post", "ppe-issues/:id/renew/", () => issue, 201);
    const issued = capture("post", "ppe-issues/", () => issue, 201);
    const { user } = renderWithRouter(`/employees/${TECH_ID}`);
    await user.click(await screen.findByRole("tab", { name: "EPI et sécurité" }));
    const table = await screen.findByRole("table", { name: "EPI" });
    const row = within(table).getByRole("row", { name: /Gants de protection/ });
    expect(row).toHaveTextContent("En retard de 3 jours");
    await user.click(within(row).getByRole("button", { name: "Renouveler" }));
    await waitFor(() => expect(renewed).toHaveLength(1));
    expect(screen.getByRole("table", { name: "Accueils sécurité" })).toHaveTextContent("SFX");
    await user.click(screen.getByRole("button", { name: "Remettre un EPI" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(await within(dialog).findByLabelText("Type d'EPI"), GLOVES);
    await user.type(within(dialog).getByLabelText("Taille"), "10");
    await user.click(within(dialog).getByRole("button", { name: "Remettre un EPI" }));
    await waitFor(() =>
      expect(issued).toEqual([
        {
          employee: TECH_ID,
          ppe_type: GLOVES,
          size: "10",
          issued_on: null,
          renewal_due_on: null,
        },
      ]),
    );
  });

  it("montre et enregistre le profil d'un intervenant externe", async () => {
    const saved = capture("put", "employees/:id/external-profile/", () => ({}));
    const { user } = renderWithRouter(`/employees/${EXTERNAL_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Externe" }));
    const badge = await screen.findByLabelText("Badge d'accès");
    expect(badge).toHaveValue("B-12");
    expect(screen.getByText(/Règle 14/)).toBeInTheDocument();
    await user.clear(badge);
    await user.type(badge, "B-20");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(saved).toHaveLength(1));
    expect(saved[0]).toMatchObject({ access_badge: "B-20", prevention_plan_ref: "PP-014" });
  });
});
