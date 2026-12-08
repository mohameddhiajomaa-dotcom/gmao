import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import type { Me } from "@/lib/auth/session";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX, SITE_SOU } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const domains = [
  {
    code: "wo_type",
    label: "Types d'OT",
    categories: [{ code: "CORRECTIVE", label: "Correctif" }],
  },
  { code: "priority", label: "Priorités", categories: [{ code: "P1", label: "Priorité 1" }] },
];
const urgent = {
  id: "0193a1b2-0000-7000-8000-0000000000f1",
  domain: "priority",
  code: "P1",
  label_fr: "Urgente",
  label_en: "Urgent",
  system_category: "P1",
  rank: 10,
  color: "#dc2626",
  is_active: true,
  created_at: "2026-11-08T08:00:00Z",
  updated_at: "2026-11-08T08:00:00Z",
};

function capturePost(path: string) {
  const calls: unknown[] = [];
  server.use(
    http.post(`*/api/v1/${path}`, async ({ request }) => {
      const body = (await request.json()) as object;
      calls.push(body);
      return HttpResponse.json({ ...urgent, ...body }, { status: 201 });
    }),
  );
  return calls;
}

describe("référentiels", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/lookups/domains/", () => HttpResponse.json(domains)),
      http.get("*/api/v1/lookups/", ({ request }) => {
        const domain = new URL(request.url).searchParams.get("domain");
        return HttpResponse.json(page(domain === "priority" ? [urgent] : []));
      }),
      http.get("*/api/v1/units/", () => HttpResponse.json(page([]))),
    );
  });

  afterEach(() => setCurrentSite(null));

  it("affiche les valeurs de la liste choisie", async () => {
    const { user } = renderWithRouter("/administration/lookups");
    await user.selectOptions(await screen.findByLabelText("Liste"), "priority");
    expect(await screen.findByRole("cell", { name: "Urgente" })).toBeInTheDocument();
  });

  it("crée une valeur dans la liste affichée", async () => {
    const calls = capturePost("lookups/");
    const { user } = renderWithRouter("/administration/lookups");

    await user.selectOptions(await screen.findByLabelText("Liste"), "priority");
    await user.click(screen.getByRole("button", { name: "Nouvelle valeur" }));
    await user.type(screen.getByLabelText("Code"), "P6");
    await user.type(screen.getByLabelText("Libellé (français)"), "Très basse");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() =>
      expect(calls[0]).toMatchObject({ domain: "priority", code: "P6", label_fr: "Très basse" }),
    );
  });

  it("crée une unité", async () => {
    const calls = capturePost("units/");
    const { user } = renderWithRouter("/administration/units");

    await user.click(await screen.findByRole("button", { name: "Nouvelle unité" }));
    await user.type(screen.getByLabelText("Code"), "t");
    await user.type(screen.getByLabelText("Libellé"), "Tonne");
    await user.selectOptions(screen.getByLabelText("Nature"), "MASS");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() =>
      expect(calls[0]).toMatchObject({ code: "t", label: "Tonne", quantity_kind: "MASS" }),
    );
  });

  it("filtre les centres de coût sur le site choisi dans la barre du haut", async () => {
    const sites: (string | null)[] = [];
    server.use(
      http.get("*/api/v1/cost-centers/", ({ request }) => {
        sites.push(new URL(request.url).searchParams.get("site"));
        return HttpResponse.json(page([]));
      }),
    );
    setCurrentSite(SITE_SFX);

    renderWithRouter("/administration/cost-centers");

    await waitFor(() => expect(sites).toContain(SITE_SFX));
  });

  it("ne propose que les sites où l'utilisateur peut créer un centre de coût", async () => {
    const manager: Me = {
      ...meFixture,
      permissions: {
        [SITE_SFX]: ["core.view_costcenter", "core.add_costcenter"],
        [SITE_SOU]: ["core.view_costcenter"],
      },
    };
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(manager)),
      http.get("*/api/v1/cost-centers/", () => HttpResponse.json(page([]))),
    );
    const { user } = renderWithRouter("/administration/cost-centers");

    await user.click(await screen.findByRole("button", { name: "Nouveau centre de coût" }));
    const dialog = await screen.findByRole("dialog");
    const options = within(within(dialog).getByLabelText("Site")).getAllByRole("option");

    expect(options.map((option) => option.textContent)).toEqual(["SFX — Usine de Sfax"]);
  });
});
