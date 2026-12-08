import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const CLIENT = "0193a1b2-0000-7000-8000-000000000f31";
const row = {
  id: CLIENT,
  name: "ERP Sage",
  key_prefix: "a1b2c3d4",
  scopes: ["erp.labor_rates"],
  last_used_at: null,
  is_active: true,
  revoked_at: null,
  created_at: "2026-11-22T09:00:00Z",
  created_by_name: "Nadia Ben Salah",
};

describe("clés d'API (lot 24.3)", () => {
  let created: unknown[];
  let revoked: number;

  beforeEach(() => {
    tokenStore.set("token");
    created = [];
    revoked = 0;
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/integration-clients/", () => HttpResponse.json(page([row]))),
      http.post("*/api/v1/integration-clients/", async ({ request }) => {
        created.push(await request.json());
        return HttpResponse.json(
          { ...row, name: "ERP 2", key: "gmao_ffff0000_secret-une-fois" },
          { status: 201 },
        );
      }),
      http.post("*/api/v1/integration-clients/:id/revoke/", () => {
        revoked += 1;
        return HttpResponse.json({ ...row, is_active: false });
      }),
    );
  });

  it("montre la nouvelle clé une seule fois et révoque une clé", async () => {
    const { user } = renderWithRouter("/administration/integrations");
    const table = await screen.findByRole("table", { name: "Clés d'API" });
    const sage = within(table).getByRole("row", { name: "ERP Sage" });
    expect(sage).toHaveTextContent("gmao_a1b2c3d4_…");
    expect(sage).toHaveTextContent("Coûts horaires (ERP)");
    await user.type(screen.getByLabelText("Nom"), "ERP 2");
    await user.click(screen.getByRole("button", { name: "Créer la clé" }));
    await waitFor(() => expect(created).toEqual([{ name: "ERP 2", scopes: ["erp.labor_rates"] }]));
    expect(await screen.findByLabelText("Nouvelle clé")).toHaveTextContent(
      "gmao_ffff0000_secret-une-fois",
    );
    await user.click(screen.getByRole("button", { name: "C'est copié" }));
    expect(screen.queryByText("gmao_ffff0000_secret-une-fois")).toBeNull();
    await user.click(within(sage).getByRole("button", { name: "Révoquer" }));
    await waitFor(() => expect(revoked).toBe(1));
  });
});
