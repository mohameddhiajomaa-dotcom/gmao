import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, READER_PERMISSIONS, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { Me } from "@/lib/auth/session";
import { bearings, FAG_ID, item, mechanical, ROU, SKF_ID, units } from "./fixtures";

const SKF_COMPANY = "0193a1b2-0000-7000-8000-000000000641";

const sheet = item({
  review_status: "TO_REVIEW",
  review_reason: "PM-80 réformée le 08/11/2026 : seul équipement à utiliser cet article.",
});
const oem = {
  id: "0193a1b2-0000-7000-8000-000000000651",
  reference_type: "OEM" as const,
  company: SKF_COMPANY,
  company_name: "SKF",
  reference: "6205-2RSH",
  normalized: "62052RSH",
};
const equivalence = {
  id: "0193a1b2-0000-7000-8000-000000000661",
  equivalent_item: FAG_ID,
  equivalent_id: FAG_ID,
  equivalent_code: "MEC-ROU-00002",
  equivalent_name: "Roulement FAG 6205-2RSR",
  interchangeability: "TOTAL" as const,
  two_way: true,
  conditions: "",
  can_replace_this: true,
  this_replaces: true,
  validated_by_name: "Nadia Ben Ali",
};

const buyerFixture: Me = {
  ...technicianFixture,
  email: "acheteur@demo.gmao",
  roles: [{ code: "buyer", name: "Acheteur", site_id: null }],
  permissions: {
    "*": [
      ...READER_PERMISSIONS,
      "inventory.add_itemreference",
      "inventory.change_itemreference",
      "inventory.delete_itemreference",
    ],
  },
};

function capture(method: "post" | "patch", path: string, reply: object) {
  const calls: unknown[] = [];
  server.use(
    http[method](`*/api/v1/${path}`, async ({ request }) => {
      calls.push(await request.json());
      return HttpResponse.json(reply, { status: method === "post" ? 201 : 200 });
    }),
  );
  return calls;
}

describe("fiche article", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/items/:id/", () => HttpResponse.json(sheet)),
      http.get("*/api/v1/items/:id/references/", () => HttpResponse.json([oem])),
      http.get("*/api/v1/items/:id/equivalences/", () => HttpResponse.json([equivalence])),
      http.get("*/api/v1/items/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/items/", () =>
        HttpResponse.json(
          page([
            item({
              id: "0193a1b2-0000-7000-8000-000000000624",
              code: "MEC-JOI-00001",
              name: "Joint à lèvre 25x52x7",
            }),
          ]),
        ),
      ),
      http.get("*/api/v1/items/by-reference/", () => HttpResponse.json([])),
      http.get("*/api/v1/item-categories/", () => HttpResponse.json(page([mechanical, bearings]))),
      http.get("*/api/v1/item-categories/:id/", ({ params }) =>
        HttpResponse.json(params.id === ROU ? bearings : mechanical),
      ),
      http.get("*/api/v1/units/", () => HttpResponse.json(page(units))),
      http.get("*/api/v1/companies/", () =>
        HttpResponse.json(page([{ id: SKF_COMPANY, code: "TI-00009", name: "SKF" }])),
      ),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/comments/", () => HttpResponse.json(page([]))),
    );
  });

  it("affiche l'en-tête : code, désignation, criticité, type et motif de révision", async () => {
    renderWithRouter(`/items/${SKF_ID}`);
    const heading = await screen.findByRole("heading", { level: 1 });
    expect(heading).toHaveTextContent("MEC-ROU-00001 · Roulement à billes 6205-2RS 25x52x15");
    const header = within(heading.parentElement!);
    expect(header.getByText("Vitale")).toBeInTheDocument();
    expect(header.getByText("Stratégique")).toBeInTheDocument();
    expect(screen.getByText(/seul équipement à utiliser cet article/)).toBeInTheDocument();
  });

  it("enregistre l'onglet Général", async () => {
    const calls = capture("patch", "items/:id/", sheet);
    const { user } = renderWithRouter(`/items/${SKF_ID}`);
    const storage = await screen.findByLabelText("Conditions de stockage");
    await user.type(storage, "Au sec, dans son emballage");
    await user.selectOptions(screen.getByLabelText("Criticité"), "IMPORTANT");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toMatchObject({
      storage_conditions: "Au sec, dans son emballage",
      criticality: "IMPORTANT",
      name: sheet.name,
    });
  });

  it("ajoute une référence OEM avec son fabricant", async () => {
    const calls = capture("post", "items/:id/references/", oem);
    const { user } = renderWithRouter(`/items/${SKF_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Références et équivalences" }));
    expect(await screen.findByText("6205-2RSH")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Ajouter une référence" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("Type de référence"), "OEM");
    await user.selectOptions(within(dialog).getByLabelText("Tiers"), SKF_COMPANY);
    await user.type(within(dialog).getByLabelText("Référence"), "6205-2Z");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toEqual({ reference_type: "OEM", company: SKF_COMPANY, reference: "6205-2Z" });
  });

  it("exige les conditions d'une équivalence partielle", async () => {
    const calls = capture("post", "items/:id/equivalences/", equivalence);
    const { user } = renderWithRouter(`/items/${SKF_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Références et équivalences" }));
    expect(await screen.findByRole("link", { name: /MEC-ROU-00002/ })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Ajouter une équivalence" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Article équivalent"), "joint");
    await user.click(await within(dialog).findByRole("option", { name: /MEC-JOI-00001/ }));
    await user.selectOptions(within(dialog).getByLabelText("Interchangeabilité"), "PARTIAL");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    expect(
      await within(dialog).findByText("Précisez les limites de l'équivalence partielle."),
    ).toBeInTheDocument();
    expect(calls).toHaveLength(0);
    await user.type(within(dialog).getByLabelText("Conditions"), "Vitesse < 3 000 tr/min");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toMatchObject({
      equivalent_item: "0193a1b2-0000-7000-8000-000000000624",
      interchangeability: "PARTIAL",
      conditions: "Vitesse < 3 000 tr/min",
    });
  });

  it("laisse l'acheteur ajouter une référence sans modifier l'article", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(buyerFixture)));
    const { user } = renderWithRouter(`/items/${SKF_ID}`);
    expect(await screen.findByLabelText("Conditions de stockage")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Enregistrer" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Références et équivalences" }));
    expect(
      await screen.findByRole("button", { name: "Ajouter une référence" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Ajouter une équivalence" }),
    ).not.toBeInTheDocument();
  });

  it("montre une fiche en lecture seule au technicien", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    const { user } = renderWithRouter(`/items/${SKF_ID}`);
    expect(await screen.findByLabelText("Conditions de stockage")).toBeDisabled();
    await user.click(screen.getByRole("tab", { name: "Références et équivalences" }));
    await screen.findByText("6205-2RSH");
    expect(screen.queryByRole("button", { name: "Ajouter une référence" })).not.toBeInTheDocument();
  });
});
