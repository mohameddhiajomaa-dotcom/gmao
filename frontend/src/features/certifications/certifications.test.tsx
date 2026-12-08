import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { workOrder, WO_ID } from "@/features/work-orders/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const AMINE = "0193a1b2-0000-7000-8000-000000000a01";
const BR = "0193a1b2-0000-7000-8000-000000000a02";
const MEC = "0193a1b2-0000-7000-8000-000000000a03";

const brType = {
  id: BR,
  code: "BR",
  name: "Chargé d'intervention basse tension",
  category: "ELECTRICAL",
  standard_ref: "NF C 18-510",
  validity_months: 36,
  alert_days: [60, 30],
};

describe("habilitations", () => {
  let posted: Record<string, unknown[]>;

  beforeEach(() => {
    posted = { certifications: [], requirements: [], assignments: [] };
    tokenStore.set("token");
    setCurrentSite(SITE_SFX);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/certification-types/", () => HttpResponse.json(page([brType]))),
      http.get("*/api/v1/certifications/renewals/", () =>
        HttpResponse.json([
          {
            kind: "CERTIFICATION",
            id: "c1",
            employee: AMINE,
            employee_name: "Amine Mansour",
            label: "BR",
            expires_on: "2026-11-14",
            days_left: -3,
          },
          {
            kind: "MEDICAL_FITNESS",
            id: "f1",
            employee: AMINE,
            employee_name: "Bilel Haddad",
            label: "Aptitude médicale",
            expires_on: "2026-12-05",
            days_left: 18,
          },
        ]),
      ),
    );
  });

  it("liste ce qui est à renouveler, expiré d'abord", async () => {
    renderWithRouter("/certifications");
    const table = await screen.findByRole("table", { name: "À renouveler" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("Amine Mansour");
    expect(within(rows[0]).getByText("Expirée")).toBeInTheDocument();
    expect(within(rows[1]).getByText("Dans 18 jours")).toBeInTheDocument();
  });

  it("enregistre les exigences d'un OT", async () => {
    server.use(
      http.get("*/api/v1/work-orders/:id/", () => HttpResponse.json(workOrder())),
      http.get("*/api/v1/work-orders/:id/transitions/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/assignments/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/parts/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/tools/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/services/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/replacements/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/replaceable-components/", () => HttpResponse.json([])),
      http.get("*/api/v1/skills/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-orders/:id/requirements/", () =>
        HttpResponse.json({ certification_types: [], skills: [], machine_qualification: false }),
      ),
      http.patch("*/api/v1/work-orders/:id/requirements/", async ({ request }) => {
        const body = (await request.json()) as object;
        posted.requirements.push(body);
        return HttpResponse.json(body);
      }),
    );
    const { user } = renderWithRouter(`/work-orders/${WO_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Ressources" }));
    const section = await screen.findByRole("region", { name: "Exigences de l'intervention" });
    await user.click(await within(section).findByRole("checkbox", { name: /BR/ }));
    await user.click(
      within(section).getByRole("checkbox", { name: "Formation sur la machine requise" }),
    );
    await user.click(within(section).getByRole("button", { name: "Enregistrer les exigences" }));
    await waitFor(() =>
      expect(posted.requirements).toEqual([
        { certification_types: [BR], skills: [], machine_qualification: true },
      ]),
    );
  });

  it("propose de forcer une affectation refusée, avec un motif", async () => {
    server.use(
      http.get("*/api/v1/work-orders/:id/", () => HttpResponse.json(workOrder())),
      http.get("*/api/v1/work-orders/:id/transitions/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/assignments/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/parts/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/tools/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/services/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/replacements/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/replaceable-components/", () => HttpResponse.json([])),
      http.get("*/api/v1/skills/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-orders/:id/requirements/", () =>
        HttpResponse.json({ certification_types: [BR], skills: [], machine_qualification: false }),
      ),
      http.get("*/api/v1/trades/", () =>
        HttpResponse.json(page([{ id: MEC, code: "MEC", name: "Mécanique" }])),
      ),
      http.get("*/api/v1/employees/", () =>
        HttpResponse.json(
          page([{ id: AMINE, full_name: "Amine Mansour", site: SITE_SFX, status: "ACTIVE" }]),
        ),
      ),
      http.post("*/api/v1/work-orders/:id/assignments/", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        posted.assignments.push(body);
        if (!body.override_reason) {
          return HttpResponse.json(
            {
              type: "validation_error",
              code: "invalid",
              detail: "Données invalides.",
              errors: {
                employee: ["Amine Mansour : habilitation BR absente ou expirée au 17/11/2026"],
              },
            },
            { status: 400 },
          );
        }
        return HttpResponse.json(
          { id: "as1", ...body, trade_name: "Mécanique", warnings: [], check_result: "OVERRIDDEN" },
          { status: 201 },
        );
      }),
    );
    const { user } = renderWithRouter(`/work-orders/${WO_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Ressources" }));
    const labour = await screen.findByRole("region", { name: "Main d'œuvre prévue" });
    await user.selectOptions(within(labour).getByLabelText("Métier"), MEC);
    await user.selectOptions(await within(labour).findByLabelText("Intervenant"), AMINE);
    await user.type(within(labour).getByLabelText("Heures prévues"), "4");
    await user.click(within(labour).getByRole("button", { name: "Ajouter" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/habilitation BR absente/)).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText("Motif du forçage"), "Seul électricien présent");
    await user.click(within(dialog).getByRole("button", { name: "Forcer l'affectation" }));
    await waitFor(() => expect(posted.assignments).toHaveLength(2));
    expect(posted.assignments[1]).toMatchObject({
      employee: AMINE,
      override_reason: "Seul électricien présent",
    });
  });
});
