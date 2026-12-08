import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { Asset } from "./api";
import { machine, MACHINE_ID, pressFamily } from "./fixtures";

const OTHER_ID = "0193a1b2-0000-7000-8000-000000000599";
const centers = [
  { id: "cc-prod", site: "s", code: "CC-PROD", name: "Production", is_active: true },
  { id: "cc-util", site: "s", code: "CC-UTIL", name: "Utilités", is_active: true },
];

describe("fiche machine — bloc 3.3", () => {
  let current: Asset;
  let searches: URLSearchParams[];

  beforeEach(() => {
    tokenStore.set("token");
    current = machine({
      cost_center: "cc-prod",
      cost_center_code: "CC-PROD",
      cost_center_name: "Production",
    });
    searches = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/", ({ request }) => {
        const query = new URL(request.url).searchParams;
        searches.push(query);
        return HttpResponse.json(
          page([machine({ id: OTHER_ID, code: "PR-630", name: "Presse 630 t" })]),
        );
      }),
      http.get("*/api/v1/assets/:id/", ({ params }) =>
        HttpResponse.json(
          params.id === OTHER_ID
            ? machine({ id: OTHER_ID, code: "PR-630", name: "Presse 630 t" })
            : current,
        ),
      ),
      http.get("*/api/v1/assets/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/cost-centers/", () => HttpResponse.json(page(centers))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
    );
  });

  it("affiche le chemin de l'emplacement en noms cliquables", async () => {
    renderWithRouter(`/assets/${MACHINE_ID}`);
    const path = await screen.findByRole("navigation", { name: "Emplacement" });
    expect(path).toHaveTextContent(
      "Bâtiment A › Rez-de-chaussée › Atelier emboutissage › Ligne E1",
    );
    const line = within(path).getByRole("link", { name: "Ligne E1" });
    expect(line).toHaveAttribute("title", "A-E1");
  });

  it("choisit le centre de coût parmi ceux du site", async () => {
    const calls: Record<string, unknown>[] = [];
    server.use(
      http.patch("*/api/v1/assets/:id/", async ({ request }) => {
        calls.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json({ ...current, version: 4 });
      }),
    );
    const { user } = renderWithRouter(`/assets/${MACHINE_ID}`);
    const select = await screen.findByLabelText("Centre de coût");
    await waitFor(() => expect(select).toHaveValue("cc-prod"));
    await user.selectOptions(select, "cc-util");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toMatchObject({ cost_center: "cc-util" });
  });

  it("passe à une autre machine par la recherche rapide", async () => {
    const { user, router } = renderWithRouter(`/assets/${MACHINE_ID}`);
    const search = await screen.findByRole("combobox", { name: "Aller à une machine" });
    await user.type(search, "PR-6");
    await user.click(await screen.findByRole("option", { name: /PR-630/ }));
    await waitFor(() => expect(router.state.location.pathname).toBe(`/assets/${OTHER_ID}`));
    expect(searches.at(-1)?.get("node_type")).toBe("MACHINE");
    expect(
      await screen.findByRole("heading", { name: "PR-630 · Presse 630 t" }),
    ).toBeInTheDocument();
  });
});
