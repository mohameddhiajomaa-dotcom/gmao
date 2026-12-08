import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { FAG_ID, mechanical, SKF_ID, units } from "./fixtures";

const result = {
  item: {
    id: SKF_ID,
    code: "MEC-ROU-00001",
    name: "Roulement à billes 6205-2RS 25x52x15",
    criticality: "VITAL",
    category_full_code: "MEC-ROU",
  },
  matched: {
    reference_type: "MACHINE_BUILDER",
    company_name: "Schuler Pressen GmbH",
    reference: "0815-4471",
  },
  references: [
    {
      id: "0193a1b2-0000-7000-8000-000000000671",
      reference_type: "OEM",
      company: null,
      company_name: "SKF",
      reference: "6205-2RSH",
      normalized: "62052RSH",
    },
    {
      id: "0193a1b2-0000-7000-8000-000000000672",
      reference_type: "MACHINE_BUILDER",
      company: null,
      company_name: "Schuler Pressen GmbH",
      reference: "0815-4471",
      normalized: "08154471",
    },
  ],
  equivalents: [
    {
      item: {
        id: FAG_ID,
        code: "MEC-ROU-00002",
        name: "Roulement FAG 6205-2RSR",
        criticality: "VITAL",
        category_full_code: "MEC-ROU",
      },
      interchangeability: "TOTAL",
      two_way: true,
      conditions: "",
    },
  ],
};

describe("recherche par référence", () => {
  let asked: string[];

  beforeEach(() => {
    tokenStore.set("token");
    asked = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/items/by-reference/", ({ request }) => {
        const ref = new URL(request.url).searchParams.get("ref") ?? "";
        asked.push(ref);
        return HttpResponse.json(ref === "0815-4471" ? [result] : []);
      }),
      http.get("*/api/v1/items/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/item-categories/", () => HttpResponse.json(page([mechanical]))),
      http.get("*/api/v1/units/", () => HttpResponse.json(page(units))),
    );
  });

  it("montre l'article Schuler, sa référence OEM et son équivalent standard", async () => {
    renderWithRouter("/items/by-reference?ref=0815-4471");
    const card = (await screen.findByRole("link", { name: /MEC-ROU-00001/ })).closest("article")!;
    expect(
      within(card).getByText("Trouvée : Constructeur de la machine Schuler Pressen GmbH 0815-4471"),
    ).toBeInTheDocument();
    expect(within(card).getByText("6205-2RSH")).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: /MEC-ROU-00002/ })).toBeInTheDocument();
    expect(within(card).getByText("Totale")).toBeInTheDocument();
    expect(asked).toEqual(["0815-4471"]);
  });

  it("dit quand rien ne correspond", async () => {
    renderWithRouter("/items/by-reference?ref=XYZ-0");
    expect(await screen.findByText("Aucun article ne porte cette référence.")).toBeInTheDocument();
  });

  it("part de la liste des pièces et garde la référence dans l'adresse", async () => {
    const { user, router } = renderWithRouter("/items");
    await user.type(await screen.findByLabelText("Rechercher une référence"), "0815-4471");
    await user.keyboard("{Enter}");
    expect(await screen.findByRole("link", { name: /MEC-ROU-00001/ })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/items/by-reference");
    expect(router.state.location.search).toEqual({ ref: "0815-4471" });
  });
});
