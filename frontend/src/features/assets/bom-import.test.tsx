import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, siteAdminFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { bearings, mechanical, PCE, ROU, units } from "@/features/items/fixtures";
import { machine, MACHINE_ID, pressFamily } from "./fixtures";

const BEARING = "0193a1b2-0000-7000-8000-000000000801";
const CANDIDATE_A = "0193a1b2-0000-7000-8000-000000000802";
const CANDIDATE_B = "0193a1b2-0000-7000-8000-000000000803";

function row(overrides: Record<string, unknown>) {
  return {
    row: 2,
    position_ref: "A-1",
    reference: "MEC-ROU-00011",
    designation: "Roulement",
    quantity: "2.000",
    status: "MATCHED",
    item: { id: BEARING, code: "MEC-ROU-00011", name: "Roulement 6205-2RS" },
    candidates: [],
    matched_by: "CODE",
    in_bom: false,
    errors: [],
    ...overrides,
  };
}

const preview = {
  rows: [
    row({}),
    row({
      row: 3,
      position_ref: "D-1",
      reference: "DUP-1",
      designation: "Douteux",
      quantity: "1.000",
      status: "AMBIGUOUS",
      item: null,
      matched_by: "REFERENCE",
      candidates: [
        { id: CANDIDATE_A, code: "MEC-JOI-00001", name: "Joint A" },
        { id: CANDIDATE_B, code: "MEC-JOI-00002", name: "Joint B" },
      ],
    }),
    row({
      row: 4,
      position_ref: "B-3",
      reference: "XYZ-999",
      designation: "Vérin spécial",
      quantity: "1.000",
      status: "UNKNOWN",
      item: null,
      matched_by: null,
    }),
    row({
      row: 5,
      position_ref: "C-2",
      reference: "MEC-JOI-00003",
      designation: "Joint",
      quantity: null,
      status: "ERROR",
      errors: ["Quantité invalide."],
    }),
  ],
  summary: { matched: 1, ambiguous: 1, unknown: 1, errors: 1 },
};

describe("import de la liste du constructeur", () => {
  let confirmed: { rows: Record<string, unknown>[] }[];

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    confirmed = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/spare-parts/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(machine())),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/item-categories/", () => HttpResponse.json(page([mechanical, bearings]))),
      http.get("*/api/v1/units/", () => HttpResponse.json(page(units))),
      http.post("*/api/v1/assets/:id/bom/import/preview/", () => HttpResponse.json(preview)),
      http.post("*/api/v1/assets/:id/bom/import/confirm/", async ({ request }) => {
        confirmed.push((await request.json()) as { rows: Record<string, unknown>[] });
        return HttpResponse.json(
          { created_items: 1, added_lines: 3, updated_lines: 0 },
          { status: 201 },
        );
      }),
    );
  });

  async function openPreview() {
    const result = renderWithRouter(`/assets/${MACHINE_ID}`);
    const { user } = result;
    await user.click(await screen.findByRole("tab", { name: "Pièces de rechange" }));
    await user.click(
      await screen.findByRole("button", { name: "Importer la liste du constructeur" }),
    );
    const dialog = await screen.findByRole("dialog");
    const file = new File(["contenu"], "liste.xlsx", {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    });
    await user.upload(within(dialog).getByLabelText("Fichier (Excel ou CSV)"), file);
    await user.click(within(dialog).getByRole("button", { name: "Analyser" }));
    await within(dialog).findByText("Vérin spécial");
    return { ...result, dialog };
  }

  it("affiche l'état de chaque ligne et bloque la validation tant qu'il reste à décider", async () => {
    const { dialog } = await openPreview();
    for (const label of ["Trouvé", "À choisir", "Inconnu", "Erreur"]) {
      expect(within(dialog).getByText(label)).toBeInTheDocument();
    }
    expect(within(dialog).getByText("Quantité invalide.")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Valider l'import" })).toBeDisabled();
  });

  it("crée l'article inconnu et prend le candidat choisi", async () => {
    const { user, dialog } = await openPreview();
    await user.selectOptions(
      within(dialog).getByLabelText("Décision pour la ligne 3"),
      `item:${CANDIDATE_A}`,
    );
    await user.selectOptions(within(dialog).getByLabelText("Décision pour la ligne 4"), "create");
    await user.selectOptions(within(dialog).getByLabelText("Sous-famille (ligne 4)"), ROU);
    await user.selectOptions(within(dialog).getByLabelText("Unité (ligne 4)"), PCE);
    expect(within(dialog).getByLabelText("Désignation (ligne 4)")).toHaveValue("Vérin spécial");
    await user.click(within(dialog).getByRole("button", { name: "Valider l'import" }));
    await waitFor(() => expect(confirmed).toHaveLength(1));
    expect(confirmed[0].rows).toEqual([
      { position_ref: "A-1", reference: "MEC-ROU-00011", quantity: "2.000", item: BEARING },
      { position_ref: "D-1", reference: "DUP-1", quantity: "1.000", item: CANDIDATE_A },
      {
        position_ref: "B-3",
        reference: "XYZ-999",
        quantity: "1.000",
        create: { category: ROU, stock_unit: PCE, name: "Vérin spécial" },
      },
    ]);
    expect(
      await within(dialog).findByText("1 article créé, 3 lignes ajoutées, 0 mise à jour."),
    ).toBeInTheDocument();
  });

  it("n'envoie pas les lignes ignorées", async () => {
    const { user, dialog } = await openPreview();
    await user.selectOptions(within(dialog).getByLabelText("Décision pour la ligne 3"), "ignore");
    await user.selectOptions(within(dialog).getByLabelText("Décision pour la ligne 4"), "ignore");
    await user.click(within(dialog).getByRole("button", { name: "Valider l'import" }));
    await waitFor(() => expect(confirmed).toHaveLength(1));
    expect(confirmed[0].rows.map((sent) => sent.position_ref)).toEqual(["A-1"]);
  });

  it("ne propose pas de créer un article sans le droit sur tous les sites", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(siteAdminFixture)));
    const { dialog } = await openPreview();
    const decision = within(dialog).getByLabelText("Décision pour la ligne 4");
    expect(within(decision).queryByRole("option", { name: "Créer l'article" })).toBeNull();
    expect(
      within(decision).getByRole("option", { name: "Choisir un article" }),
    ).toBeInTheDocument();
  });
});
