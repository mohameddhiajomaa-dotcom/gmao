import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { item } from "@/features/items/fixtures";
import type { ItemCategory, ItemCategoryAttribute } from "./api";

const MEC = "0193a1b2-0000-7000-8000-000000000501";
const ROU = "0193a1b2-0000-7000-8000-000000000502";

const ref: ItemCategoryAttribute = {
  id: "0193a1b2-0000-7000-8000-000000000511",
  code: "ref",
  label: "Référence",
  data_type: "TEXT",
  unit: null,
  choices: [],
  required: false,
  rank: 1,
  in_designation: true,
};

function category(overrides: Partial<ItemCategory>): ItemCategory {
  return {
    id: MEC,
    parent: null,
    code: "MEC",
    full_code: "MEC",
    name: "Mécanique",
    technical_family: "MECHANICAL",
    designation_template: "",
    attributes: [],
    inherited_attributes: [],
    items_count: 0,
    ...overrides,
  };
}

const mechanical = category({});
const bearings = category({
  id: ROU,
  parent: MEC,
  code: "ROU",
  full_code: "MEC-ROU",
  name: "Roulements",
  designation_template: "Roulement à billes {ref}",
  attributes: [ref],
});

function capture(path: string, reply: object) {
  const calls: unknown[] = [];
  server.use(
    http.post(`*/api/v1/${path}`, async ({ request }) => {
      calls.push(await request.json());
      return HttpResponse.json(reply, { status: 201 });
    }),
  );
  return calls;
}

describe("familles d'articles", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/item-categories/", () => HttpResponse.json(page([mechanical, bearings]))),
      http.get("*/api/v1/item-categories/:id/", ({ params }) =>
        HttpResponse.json(params.id === ROU ? bearings : mechanical),
      ),
      http.get("*/api/v1/item-categories/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/units/", () => HttpResponse.json(page([]))),
    );
  });

  it("recherche dans l'arbre, compteurs et onglet Articles (bloc 5.3)", async () => {
    server.use(
      http.get("*/api/v1/item-categories/", () =>
        HttpResponse.json(
          page([
            { ...mechanical, items_count: 3 },
            { ...bearings, items_count: 3 },
          ]),
        ),
      ),
      http.get("*/api/v1/item-categories/:id/", () =>
        HttpResponse.json({ ...bearings, items_count: 3 }),
      ),
      http.get("*/api/v1/items/", () =>
        HttpResponse.json({ ...page([{ ...item(), name: "Roulement 6205-2RS" }]), count: 3 }),
      ),
    );
    const { user } = renderWithRouter("/administration/item-categories");
    await user.type(await screen.findByLabelText("Chercher une famille"), "zzz");
    expect(screen.getByText("Aucun résultat.")).toBeInTheDocument();
    await user.clear(screen.getByLabelText("Chercher une famille"));
    await user.click(await screen.findByRole("button", { name: "MEC-ROU · Roulements" }));
    await user.click(await screen.findByRole("tab", { name: "Articles (3)" }));
    expect(await screen.findByRole("link", { name: "Roulement 6205-2RS" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Voir les 3 articles dans la liste" })).toHaveAttribute(
      "href",
      expect.stringContaining("/items?f="),
    );
  });

  it("affiche les familles en arbre avec leur code complet", async () => {
    renderWithRouter("/administration/item-categories");
    expect(await screen.findByRole("button", { name: "MEC · Mécanique" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "MEC-ROU · Roulements" })).toBeInTheDocument();
  });

  it("crée une famille avec sa famille technique, puis une sous-famille", async () => {
    const familyCalls = capture("item-categories/", mechanical);
    const { user } = renderWithRouter("/administration/item-categories");

    await user.click(await screen.findByRole("button", { name: "Nouvelle famille" }));
    let dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "MEC");
    await user.type(within(dialog).getByLabelText("Nom"), "Mécanique");
    await user.selectOptions(within(dialog).getByLabelText("Famille technique"), "MECHANICAL");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(familyCalls).toHaveLength(1));
    expect(familyCalls[0]).toMatchObject({
      parent: null,
      code: "MEC",
      name: "Mécanique",
      technical_family: "MECHANICAL",
    });

    await user.click(await screen.findByRole("button", { name: "Ajouter une sous-famille" }));
    dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByLabelText("Famille technique")).not.toBeInTheDocument();
    await user.type(within(dialog).getByLabelText("Code"), "ROU");
    await user.type(within(dialog).getByLabelText("Nom"), "Roulements");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(familyCalls).toHaveLength(2));
    expect(familyCalls[1]).toMatchObject({ parent: MEC, code: "ROU", name: "Roulements" });
  });

  it("ajoute une caractéristique qui entre dans la désignation", async () => {
    const calls = capture("item-categories/:id/attributes/", ref);
    const { user } = renderWithRouter("/administration/item-categories");
    await user.click(await screen.findByRole("button", { name: "MEC-ROU · Roulements" }));

    await user.click(await screen.findByRole("tab", { name: /Caractéristiques/ }));
    await user.click(await screen.findByRole("button", { name: "Ajouter un attribut" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "d");
    await user.type(within(dialog).getByLabelText("Libellé"), "Diamètre intérieur (mm)");
    await user.selectOptions(within(dialog).getByLabelText("Type de donnée"), "NUMBER");
    await user.click(within(dialog).getByLabelText("Dans la désignation"));
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toMatchObject({
      code: "d",
      label: "Diamètre intérieur (mm)",
      data_type: "NUMBER",
      in_designation: true,
    });
  });

  it("montre l'aperçu de la désignation calculé par l'API", async () => {
    const calls = capture("item-categories/:id/designation-preview/", {
      designation: "Roulement à billes 6205-2RS",
    });
    const { user } = renderWithRouter("/administration/item-categories");
    await user.click(await screen.findByRole("button", { name: "MEC-ROU · Roulements" }));

    expect(await screen.findByText("Roulement à billes {ref}")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Référence"), "6205-2RS");
    await user.click(screen.getByRole("button", { name: "Voir l'aperçu" }));
    expect(await screen.findByText("Roulement à billes 6205-2RS")).toBeInTheDocument();
    expect(calls[0]).toEqual({ attributes: { ref: "6205-2RS" } });
  });

  it("n'apparaît pas dans le menu d'un technicien", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter("/");
    await screen.findByRole("navigation");
    expect(screen.queryByRole("link", { name: "Familles d'articles" })).not.toBeInTheDocument();
  });
});
