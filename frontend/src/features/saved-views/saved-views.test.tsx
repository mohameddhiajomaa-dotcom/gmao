import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const blockedView = {
  id: "0193a1b2-0000-7000-8000-000000000501",
  resource: "companies",
  name: "Fournisseurs bloqués",
  filters: { status: "BLOCKED" },
  columns: [],
  ordering: "",
  is_shared: false,
  is_default: false,
  owner: { id: meFixture.id, full_name: "Nadia Ben Salah" },
  is_owner: true,
};

describe("vues enregistrées et export", () => {
  const statuses: (string | null)[] = [];

  beforeEach(() => {
    statuses.length = 0;
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/companies/", ({ request }) => {
        statuses.push(new URL(request.url).searchParams.get("status"));
        return HttpResponse.json(page([]));
      }),
    );
  });

  it("enregistre la vue courante", async () => {
    let sent: unknown;
    server.use(
      http.post("*/api/v1/saved-views/", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(blockedView, { status: 201 });
      }),
    );
    const { user } = renderWithRouter("/companies");

    await user.selectOptions(await screen.findByLabelText("Statut"), "BLOCKED");
    await user.click(screen.getByRole("button", { name: "Enregistrer la vue" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Nom de la vue"), "Fournisseurs bloqués");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));

    await waitFor(() =>
      expect(sent).toMatchObject({
        resource: "companies",
        name: "Fournisseurs bloqués",
        filters: { status: "BLOCKED" },
      }),
    );
  });

  it("applique une vue enregistrée", async () => {
    server.use(http.get("*/api/v1/saved-views/", () => HttpResponse.json(page([blockedView]))));
    const { user } = renderWithRouter("/companies");

    await screen.findByRole("option", { name: "Fournisseurs bloqués" });
    await user.selectOptions(screen.getByLabelText("Vue"), blockedView.id);

    await waitFor(() => expect(statuses).toContain("BLOCKED"));
  });

  it("exporte la liste filtrée", async () => {
    URL.createObjectURL = vi.fn(() => "blob:export");
    URL.revokeObjectURL = vi.fn();
    const exports: URLSearchParams[] = [];
    server.use(
      http.get("*/api/v1/companies/export/", ({ request }) => {
        exports.push(new URL(request.url).searchParams);
        return new HttpResponse(new Blob(["xlsx"]), {
          headers: { "Content-Disposition": 'attachment; filename="companies-20261108.xlsx"' },
        });
      }),
    );
    const { user } = renderWithRouter("/companies");

    await user.selectOptions(await screen.findByLabelText("Statut"), "APPROVED");
    await user.click(screen.getByRole("button", { name: "Exporter" }));
    await user.click(await screen.findByRole("menuitem", { name: "Excel (.xlsx)" }));

    await waitFor(() => expect(exports).toHaveLength(1));
    expect(exports[0].get("file_format")).toBe("xlsx");
    expect(exports[0].get("status")).toBe("APPROVED");
  });
});
