import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { COMPRESSOR, matrixFixture, PRESS } from "./fixtures";

describe("page Santé des machines (lot 28.2)", () => {
  let sites: (string | null)[];

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    sites = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/health/matrix/", ({ request }) => {
        sites.push(new URL(request.url).searchParams.get("site"));
        return HttpResponse.json(matrixFixture);
      }),
    );
  });

  it("montre la matrice 3 × 3 avec les nombres et met en avant les cases prioritaires", async () => {
    renderWithRouter("/health");
    expect(await screen.findByRole("heading", { name: "Santé des machines" })).toBeInTheDocument();
    const matrix = await screen.findByRole("table", { name: "Matrice Santé × Criticité" });
    const cells = within(matrix).getAllByRole("button");
    expect(cells).toHaveLength(9);
    const critical = within(matrix).getByRole("button", { name: "Criticité A · À traiter : 2" });
    expect(critical).toHaveAttribute("data-priority", "true");
    expect(
      within(matrix).getByRole("button", { name: "Criticité B · À traiter : 0" }),
    ).toHaveAttribute("data-priority", "true");
    expect(
      within(matrix).getByRole("button", { name: "Criticité C · Bon état : 1" }),
    ).toHaveAttribute("data-priority", "false");
    expect(sites).toEqual([null]);
  });

  it("liste les machines de la case choisie, triées par score, avec un lien vers l'onglet Santé", async () => {
    const user = userEvent.setup();
    renderWithRouter("/health");
    const matrix = await screen.findByRole("table", { name: "Matrice Santé × Criticité" });
    expect(screen.getByText("Choisis une case pour voir ses machines.")).toBeInTheDocument();

    await user.click(within(matrix).getByRole("button", { name: "Criticité A · À traiter : 2" }));
    const list = screen.getByRole("region", { name: "Criticité A · À traiter" });
    const rows = within(list).getAllByRole("row").slice(1);
    expect(rows.map((row) => within(row).getAllByRole("cell")[0].textContent)).toEqual([
      "PR-400",
      "CP-01",
    ]);
    expect(within(list).getByRole("link", { name: "PR-400" })).toHaveAttribute(
      "href",
      `/assets/${PRESS}?tab=health`,
    );
    expect(within(list).getByRole("link", { name: "CP-01" })).toHaveAttribute(
      "href",
      `/assets/${COMPRESSOR}?tab=health`,
    );
    expect(rows[0]).toHaveTextContent("55 → 32");

    // Une criticité vide compte en C, comme dans les nombres de la matrice.
    await user.click(within(matrix).getByRole("button", { name: "Criticité C · Bon état : 1" }));
    expect(
      within(screen.getByRole("region", { name: "Criticité C · Bon état" })).getByRole("link", {
        name: "CV-03",
      }),
    ).toBeInTheDocument();
  });

  it("suit le site choisi dans la barre du haut", async () => {
    setCurrentSite(SITE_SFX);
    renderWithRouter("/health");
    await screen.findByRole("table", { name: "Matrice Santé × Criticité" });
    expect(sites).toContain(SITE_SFX);
  });
});
