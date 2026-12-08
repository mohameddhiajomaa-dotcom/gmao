import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { AssetClass, AssetClassAttribute } from "./api";

const PRESS = "0193a1b2-0000-7000-8000-000000000401";
const HYDRAULIC = "0193a1b2-0000-7000-8000-000000000402";

const force: AssetClassAttribute = {
  id: "0193a1b2-0000-7000-8000-000000000411",
  code: "force_t",
  label: "Force (t)",
  data_type: "NUMBER",
  unit: null,
  choices: [],
  required: true,
  rank: 1,
};

function family(overrides: Partial<AssetClass>): AssetClass {
  return {
    id: PRESS,
    kind: "MACHINE_FAMILY",
    parent: null,
    code: "PRS",
    name: "Presse",
    description: "",
    default_life_value: null,
    default_life_unit: "",
    attributes: [],
    inherited_attributes: [],
    ...overrides,
  };
}

const press = family({ attributes: [force] });
const hydraulic = family({
  id: HYDRAULIC,
  parent: PRESS,
  code: "PRS-H",
  name: "Presse hydraulique",
  inherited_attributes: [force],
});

const grid = {
  criteria: [
    { code: "safety", label: "Sécurité", weight: 3 },
    { code: "production", label: "Production", weight: 3 },
    { code: "quality", label: "Qualité", weight: 2 },
    { code: "environment", label: "Environnement", weight: 1 },
    { code: "cost", label: "Coût", weight: 1 },
  ],
  threshold_a: "3.00",
  threshold_b: "2.00",
  updated_at: "2026-11-08T08:00:00Z",
};

function capture(method: "post" | "put", path: string, reply: object) {
  const calls: unknown[] = [];
  server.use(
    http[method](`*/api/v1/${path}`, async ({ request }) => {
      calls.push(await request.json());
      return HttpResponse.json(reply, { status: method === "post" ? 201 : 200 });
    }),
  );
  return calls;
}

describe("familles et types", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/asset-classes/", ({ request }) => {
        const kind = new URL(request.url).searchParams.get("kind");
        return HttpResponse.json(page(kind === "MACHINE_FAMILY" ? [press, hydraulic] : []));
      }),
      http.get("*/api/v1/asset-classes/:id/", ({ params }) =>
        HttpResponse.json(params.id === HYDRAULIC ? hydraulic : press),
      ),
      http.get("*/api/v1/asset-classes/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/units/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/criticality-grid/", () => HttpResponse.json(grid)),
    );
  });

  it("crée une famille puis un de ses attributs", async () => {
    const created = family({
      id: "0193a1b2-0000-7000-8000-000000000403",
      code: "ROB",
      name: "Robot de soudure",
    });
    const familyCalls = capture("post", "asset-classes/", created);
    const attributeCalls = capture("post", "asset-classes/:id/attributes/", force);
    server.use(http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(created)));
    const { user } = renderWithRouter("/administration/asset-classes");

    await user.click(await screen.findByRole("button", { name: "Nouvelle famille" }));
    let dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "ROB");
    await user.type(within(dialog).getByLabelText("Nom"), "Robot de soudure");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(familyCalls).toHaveLength(1));
    expect(familyCalls[0]).toMatchObject({
      kind: "MACHINE_FAMILY",
      code: "ROB",
      name: "Robot de soudure",
    });

    await user.click(await screen.findByRole("button", { name: "Ajouter un attribut" }));
    dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "axes");
    await user.type(within(dialog).getByLabelText("Libellé"), "Nombre d'axes");
    await user.selectOptions(within(dialog).getByLabelText("Type de donnée"), "NUMBER");
    await user.click(within(dialog).getByLabelText("Obligatoire"));
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(attributeCalls).toHaveLength(1));
    expect(attributeCalls[0]).toMatchObject({
      code: "axes",
      label: "Nombre d'axes",
      data_type: "NUMBER",
      required: true,
    });
  });

  it("une liste de choix exige au moins un choix", async () => {
    const calls = capture("post", "asset-classes/:id/attributes/", force);
    const { user } = renderWithRouter("/administration/asset-classes");
    await user.click(await screen.findByRole("button", { name: "PRS · Presse" }));
    await user.click(await screen.findByRole("button", { name: "Ajouter un attribut" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "drive");
    await user.type(within(dialog).getByLabelText("Libellé"), "Entraînement");
    await user.selectOptions(within(dialog).getByLabelText("Type de donnée"), "CHOICE");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    expect(await within(dialog).findByText("Indiquez au moins un choix.")).toBeInTheDocument();
    expect(calls).toHaveLength(0);
  });

  it("affiche les attributs hérités en lecture seule", async () => {
    const { user } = renderWithRouter("/administration/asset-classes");
    await user.click(await screen.findByRole("button", { name: "PRS-H · Presse hydraulique" }));
    const inherited = await screen.findByRole("region", { name: "Hérités des familles parentes" });
    expect(within(inherited).getByText("Force (t)")).toBeInTheDocument();
    expect(within(inherited).queryByRole("button")).not.toBeInTheDocument();
  });
});

describe("grille de criticité", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/criticality-grid/", () => HttpResponse.json(grid)),
    );
  });

  it("enregistre les poids et les seuils", async () => {
    const calls = capture("put", "criticality-grid/", grid);
    const { user } = renderWithRouter("/administration/criticality-grid");
    const safety = await screen.findByLabelText("Sécurité");
    await user.clear(safety);
    await user.type(safety, "4");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toEqual({
      weights: { safety: 4, production: 3, quality: 2, environment: 1, cost: 1 },
      threshold_a: "3.00",
      threshold_b: "2.00",
    });
  });

  it("refuse un seuil B supérieur au seuil A", async () => {
    const calls = capture("put", "criticality-grid/", grid);
    const { user } = renderWithRouter("/administration/criticality-grid");
    const thresholdB = await screen.findByLabelText("Seuil B");
    await user.clear(thresholdB);
    await user.type(thresholdB, "3.50");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(
      await screen.findByText("Le seuil A doit dépasser le seuil B, entre 1 et 4."),
    ).toBeInTheDocument();
    expect(calls).toHaveLength(0);
  });
});
