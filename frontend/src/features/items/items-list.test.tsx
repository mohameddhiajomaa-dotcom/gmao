import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { useState } from "react";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { bearings, FAG_ID, item, MEC, mechanical, PCE, ROU, units } from "./fixtures";
import { ItemPicker, type ItemOption } from "./ItemPicker";

const skf = item();
const grease = item({
  id: "0193a1b2-0000-7000-8000-000000000623",
  code: "CSO-GRA-00001",
  name: "Graisse lithium EP2",
  criticality: "STANDARD",
  is_strategic: false,
  is_repairable: false,
  is_consumable: true,
  review_status: "TO_REVIEW",
  review_reason: "PM-80 réformée",
});

describe("catalogue des pièces", () => {
  let listQueries: URLSearchParams[];

  beforeEach(() => {
    tokenStore.set("token");
    listQueries = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/items/", ({ request }) => {
        listQueries.push(new URL(request.url).searchParams);
        return HttpResponse.json(page([skf, grease]));
      }),
      http.get("*/api/v1/items/:id/", () => HttpResponse.json(skf)),
      http.get("*/api/v1/item-categories/", () => HttpResponse.json(page([mechanical, bearings]))),
      http.get("*/api/v1/item-categories/:id/", ({ params }) =>
        HttpResponse.json(params.id === ROU ? bearings : mechanical),
      ),
      http.get("*/api/v1/units/", () => HttpResponse.json(page(units))),
    );
  });

  it("liste les articles avec leur criticité, leur type et le signal « à revoir »", async () => {
    renderWithRouter("/items");
    const row = (await screen.findByRole("link", { name: skf.name })).closest("tr")!;
    expect(within(row).getByText("Vitale")).toBeInTheDocument();
    expect(within(row).getByText("Stratégique")).toBeInTheDocument();
    expect(within(row).getByText("Réparable")).toBeInTheDocument();
    const other = screen.getByRole("link", { name: grease.name }).closest("tr")!;
    expect(within(other).getByText("Consommable")).toBeInTheDocument();
    expect(within(other).getByText("À revoir")).toBeInTheDocument();
  });

  it("une seule barre de filtres : filtres rapides « À revoir » et « Stratégiques » (bloc 5.1)", async () => {
    const { user } = renderWithRouter("/items");
    await screen.findByRole("link", { name: skf.name });
    expect(screen.queryByRole("combobox", { name: "Criticité" })).toBeNull();
    expect(screen.queryByLabelText("À revoir seulement")).toBeNull();
    await user.click(screen.getByRole("button", { name: /^À revoir/ }));
    await waitFor(() =>
      expect(JSON.parse(listQueries.at(-1)!.get("where") ?? "{}")).toEqual({
        op: "and",
        rules: [{ field: "review_status", operator: "in", value: ["TO_REVIEW"] }],
      }),
    );
    await user.click(screen.getByRole("button", { name: "Stratégiques" }));
    await waitFor(() =>
      expect(listQueries.at(-1)!.get("where")).toContain('"field":"is_strategic"'),
    );
  });

  it("crée un article : la désignation proposée suit les caractéristiques", async () => {
    const previews: unknown[] = [];
    const created: unknown[] = [];
    server.use(
      http.post("*/api/v1/item-categories/:id/designation-preview/", async ({ request }) => {
        const body = (await request.json()) as { attributes: Record<string, string> };
        previews.push(body);
        const { ref = "", d = "", D = "", B = "" } = body.attributes;
        const text = `Roulement à billes ${ref} ${d}x${D}x${B}`.replace(/\s+/g, " ").trim();
        return HttpResponse.json({ designation: text });
      }),
      http.post("*/api/v1/items/", async ({ request }) => {
        created.push(await request.json());
        return HttpResponse.json(skf, { status: 201 });
      }),
    );
    const { user, router } = renderWithRouter("/items");
    await user.click(await screen.findByRole("button", { name: "Nouvel article" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("Famille"), MEC);
    await user.selectOptions(within(dialog).getByLabelText("Sous-famille"), ROU);
    await user.type(within(dialog).getByLabelText("Référence"), "6205-2RS");
    await user.type(within(dialog).getByLabelText("d (mm)"), "25");
    await user.type(within(dialog).getByLabelText("D (mm)"), "52");
    await user.type(within(dialog).getByLabelText("B (mm)"), "15");
    await waitFor(() =>
      expect(within(dialog).getByLabelText("Désignation")).toHaveValue(
        "Roulement à billes 6205-2RS 25x52x15",
      ),
    );
    expect(
      within(dialog).getByText("Vide : code attribué automatiquement (MEC-ROU-…)."),
    ).toBeVisible();
    await user.selectOptions(within(dialog).getByLabelText("Unité de sortie"), PCE);
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toMatchObject({
      category: ROU,
      stock_unit: PCE,
      name: "Roulement à billes 6205-2RS 25x52x15",
      attributes: { ref: "6205-2RS", d: 25, D: 52, B: 15 },
      criticality: "STANDARD",
    });
    await waitFor(() => expect(router.state.location.pathname).toBe(`/items/${skf.id}`));
  });

  it("ne propose pas la création à un technicien", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter("/items");
    await screen.findByRole("link", { name: skf.name });
    expect(screen.queryByRole("button", { name: "Nouvel article" })).not.toBeInTheDocument();
  });
});

function PickerHarness() {
  const [value, setValue] = useState<ItemOption | null>(null);
  return (
    <>
      <ItemPicker id="picker" label="Article" value={value} onChange={setValue} />
      <p>{value ? `Choisi : ${value.code}` : "Aucun"}</p>
    </>
  );
}

describe("ItemPicker", () => {
  it("propose l'article trouvé par une référence", async () => {
    tokenStore.set("token");
    const fag = { id: FAG_ID, code: "MEC-ROU-00002", name: "Roulement FAG", criticality: "VITAL" };
    server.use(
      http.get("*/api/v1/items/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/items/by-reference/", ({ request }) => {
        const ref = new URL(request.url).searchParams.get("ref");
        return HttpResponse.json(
          ref === "6205-2RSR"
            ? [
                {
                  item: { ...fag, category_full_code: "MEC-ROU" },
                  matched: null,
                  references: [],
                  equivalents: [],
                },
              ]
            : [],
        );
      }),
    );
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={new QueryClient()}>
        <PickerHarness />
      </QueryClientProvider>,
    );
    await user.type(screen.getByLabelText("Article"), "6205-2RSR");
    await user.click(await screen.findByRole("option", { name: /MEC-ROU-00002/ }));
    expect(screen.getByText("Choisi : MEC-ROU-00002")).toBeInTheDocument();
  });
});
