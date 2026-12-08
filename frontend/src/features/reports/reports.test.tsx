import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const EXPORT = "0193a1b2-0000-7000-8000-000000000f51";

describe("Rapports (lot 25.2)", () => {
  let posted: unknown[];

  beforeEach(() => {
    tokenStore.set("token");
    posted = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/reports/", () =>
        HttpResponse.json([
          {
            code: "maintenance_monthly",
            title: "Rapport de maintenance",
            description: "Indicateurs, préventif, coûts par mois.",
            formats: ["PDF", "XLSX"],
            params: ["site", "from", "to"],
          },
          {
            code: "stock_analysis",
            title: "Analyse du stock",
            description: "Valeur, rotation, service.",
            formats: ["PDF", "XLSX"],
            params: ["site"],
          },
        ]),
      ),
      http.get("*/api/v1/report-exports/", () =>
        HttpResponse.json(
          page([
            {
              id: EXPORT,
              report_code: "stock_analysis",
              title: "Analyse du stock",
              params: {},
              file_format: "PDF",
              status: "DONE",
              filename: "stock_analysis-2026-11-22.pdf",
              error: "",
              created_at: "2026-11-22T08:00:00Z",
              finished_at: "2026-11-22T08:00:05Z",
              expires_at: "2026-11-29T08:00:05Z",
            },
          ]),
        ),
      ),
      http.post("*/api/v1/reports/:code/export/", async ({ request, params }) => {
        posted.push({ code: params.code, ...((await request.json()) as object) });
        return HttpResponse.json(
          {
            id: "0193a1b2-0000-7000-8000-000000000f52",
            report_code: params.code,
            title: "Rapport de maintenance",
            params: {},
            file_format: "XLSX",
            status: "PENDING",
            filename: "",
            error: "",
            created_at: "2026-11-22T09:00:00Z",
            finished_at: null,
            expires_at: null,
          },
          { status: 201 },
        );
      }),
    );
  });

  it("demande un rapport en Excel sur un site et montre les rapports prêts", async () => {
    const { user } = renderWithRouter("/reports");
    const card = await screen.findByRole("region", { name: "Rapport de maintenance" });
    await user.selectOptions(within(card).getByLabelText("Site"), SITE_SFX);
    await user.selectOptions(within(card).getByLabelText("Format"), "XLSX");
    await user.type(within(card).getByLabelText("Du"), "2026-10-01");
    await user.click(
      within(card).getByRole("button", { name: "Exporter « Rapport de maintenance »" }),
    );
    await waitFor(() =>
      expect(posted).toEqual([
        {
          code: "maintenance_monthly",
          format: "XLSX",
          params: { site: SITE_SFX, from: "2026-10-01" },
        },
      ]),
    );
    const mine = screen.getByRole("table", { name: "Mes rapports" });
    const ready = within(mine).getByRole("row", { name: "Analyse du stock" });
    expect(ready).toHaveTextContent("Prêt");
    expect(within(ready).getByRole("button", { name: "Télécharger" })).toBeVisible();
  });
});
