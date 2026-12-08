import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { LaborRate } from "./api";

const MEC_ID = "0193a1b2-0000-7000-8000-000000000e01";
const ELE_ID = "0193a1b2-0000-7000-8000-000000000e02";

function rate(overrides: Partial<LaborRate>): LaborRate {
  return {
    id: "",
    trade: MEC_ID,
    trade_code: "MEC",
    trade_name: "Mécanique",
    category: "TECHNICIAN",
    hourly_cost: "18.500",
    valid_from: "2026-01-01",
    valid_to: null,
    source: "CONTRACT",
    external_ref: "",
    is_current: true,
    ...overrides,
  };
}

const rows = [
  rate({ id: "r1" }),
  rate({
    id: "r2",
    hourly_cost: "17.205",
    valid_from: "2025-01-01",
    valid_to: "2025-12-31",
    is_current: false,
  }),
  rate({
    id: "r3",
    trade: ELE_ID,
    trade_code: "ELE",
    trade_name: "Électricité",
    hourly_cost: "19.500",
  }),
];

const hrFixture = {
  ...meFixture,
  email: "rh@demo.gmao",
  permissions: { "*": ["people.view_laborrate", "people.view_trade", "people.view_employee"] },
};

describe("coûts horaires", () => {
  let posts: unknown[];

  beforeEach(() => {
    tokenStore.set("token");
    posts = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/labor-rates/", () => HttpResponse.json(page(rows))),
      http.post("*/api/v1/labor-rates/", async ({ request }) => {
        const body = await request.json();
        posts.push(body);
        return HttpResponse.json(rate({ id: "r9", ...(body as Partial<LaborRate>) }), {
          status: 201,
        });
      }),
      http.get("*/api/v1/trades/", () =>
        HttpResponse.json(
          page([
            { id: MEC_ID, code: "MEC", name: "Mécanique" },
            { id: ELE_ID, code: "ELE", name: "Électricité" },
          ]),
        ),
      ),
    );
  });

  it("affiche le tableau des taux en vigueur par métier et catégorie", async () => {
    renderWithRouter("/administration/labor-rates");
    const cell = await screen.findByRole("button", { name: "Historique Mécanique · Technicien" });
    expect(cell).toHaveTextContent("18,500");
    expect(cell).toHaveTextContent("01/01/2026");
    expect(cell).toHaveTextContent("Contrat de travail");
    expect(
      screen.getByRole("button", { name: "Historique Électricité · Technicien" }),
    ).toHaveTextContent("19,500");
    expect(screen.queryByRole("button", { name: "Historique Mécanique · Cadre" })).toBeNull();
    expect(screen.getByRole("columnheader", { name: "Agent de maîtrise" })).toBeInTheDocument();
  });

  it("crée un taux, avec l'aide sur la clôture du précédent", async () => {
    const { user } = renderWithRouter("/administration/labor-rates");
    await user.click(await screen.findByRole("button", { name: "Nouveau taux" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Le taux en vigueur sera clos la veille.")).toBeInTheDocument();
    await user.selectOptions(within(dialog).getByLabelText("Métier"), MEC_ID);
    await user.selectOptions(within(dialog).getByLabelText("Catégorie"), "SUPERVISOR");
    await user.type(within(dialog).getByLabelText("Coût horaire (TND)"), "24,000");
    await user.type(within(dialog).getByLabelText("Date d'effet"), "2026-01-01");
    await user.selectOptions(within(dialog).getByLabelText("Source"), "CONTRACT");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]).toMatchObject({
      trade: MEC_ID,
      category: "SUPERVISOR",
      hourly_cost: "24.000",
      valid_from: "2026-01-01",
      source: "CONTRACT",
    });
  });

  it("affiche l'erreur de période sous la date", async () => {
    server.use(
      http.post("*/api/v1/labor-rates/", () =>
        HttpResponse.json(
          {
            type: "validation_error",
            code: "invalid",
            detail: "Données invalides.",
            errors: { valid_from: ["Une période existe déjà à cette date."] },
          },
          { status: 400 },
        ),
      ),
    );
    const { user } = renderWithRouter("/administration/labor-rates");
    await user.click(await screen.findByRole("button", { name: "Nouveau taux" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("Métier"), MEC_ID);
    await user.selectOptions(within(dialog).getByLabelText("Catégorie"), "TECHNICIAN");
    await user.type(within(dialog).getByLabelText("Coût horaire (TND)"), "17");
    await user.type(within(dialog).getByLabelText("Date d'effet"), "2025-06-01");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    expect(
      await within(dialog).findByText("Une période existe déjà à cette date."),
    ).toBeInTheDocument();
  });

  it("montre l'historique d'une case", async () => {
    const { user } = renderWithRouter("/administration/labor-rates");
    await user.click(
      await screen.findByRole("button", { name: "Historique Mécanique · Technicien" }),
    );
    const dialog = await screen.findByRole("dialog");
    const periods = within(dialog).getAllByRole("row").slice(1);
    expect(periods).toHaveLength(2);
    expect(periods[0]).toHaveTextContent("18,500");
    expect(periods[0]).toHaveTextContent("En vigueur");
    expect(periods[1]).toHaveTextContent("17,205");
    expect(periods[1]).toHaveTextContent("31/12/2025");
    expect(within(dialog).getAllByRole("button", { name: /Modifier/ })).toHaveLength(2);
  });

  it("le RH consulte le tableau sans pouvoir le modifier", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(hrFixture)));
    const { user } = renderWithRouter("/administration/labor-rates");
    await user.click(
      await screen.findByRole("button", { name: "Historique Mécanique · Technicien" }),
    );
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByRole("button", { name: /Modifier|Supprimer/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Nouveau taux" })).toBeNull();
  });
});
