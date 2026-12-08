import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const JOB_ID = "0193a1b2-0000-7000-8000-000000000601";
const suppliers = {
  resource: "suppliers",
  label: "Fournisseurs et tiers",
  columns: [
    { key: "code", header: "Code", required: false, help: "Vide : numéro automatique." },
    { key: "name", header: "Raison sociale", required: true, help: "" },
  ],
};
const job = (status: string, extra: object = {}) => ({
  id: JOB_ID,
  resource: "suppliers",
  original_name: "tiers.csv",
  status,
  rows_total: 0,
  rows_ok: 0,
  errors: [],
  created_at: "2026-11-08T08:00:00Z",
  finished_at: null,
  ...extra,
});

describe("imports", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/imports/resources/", () => HttpResponse.json([suppliers])),
      http.get("*/api/v1/imports/", () => HttpResponse.json(page([]))),
    );
  });

  it("affiche les colonnes attendues", async () => {
    renderWithRouter("/administration/imports");
    expect(await screen.findByText("Raison sociale (obligatoire)")).toBeInTheDocument();
  });

  it("importe un fichier et affiche le rapport", async () => {
    server.use(
      // Avant « :id/ », qui intercepterait aussi « resources/ ».
      http.get("*/api/v1/imports/resources/", () => HttpResponse.json([suppliers])),
      http.post("*/api/v1/imports/", () => HttpResponse.json(job("PENDING"), { status: 201 })),
      http.get("*/api/v1/imports/:id/", () =>
        HttpResponse.json(
          job("DONE", {
            rows_total: 3,
            rows_ok: 1,
            errors: [
              { row: 3, column: "Raison sociale", message: "Ce champ est obligatoire." },
              { row: 4, column: "Types", message: "Type inconnu : Vendeur." },
            ],
          }),
        ),
      ),
    );
    const { user } = renderWithRouter("/administration/imports");

    await user.upload(
      await screen.findByLabelText("Fichier"),
      new File(["Raison sociale;Types\n"], "tiers.csv", { type: "text/csv" }),
    );
    await user.click(screen.getByRole("button", { name: "Importer" }));

    expect(await screen.findByText("1 lignes importées sur 3")).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Type inconnu : Vendeur." })).toBeInTheDocument();
  });

  it("indique l'absence d'import autorisé", async () => {
    server.use(http.get("*/api/v1/imports/resources/", () => HttpResponse.json([])));
    renderWithRouter("/administration/imports");
    expect(await screen.findByText("Aucun import autorisé.")).toBeInTheDocument();
  });

  it("propose les imports à qui peut importer des emplacements ou des machines", async () => {
    server.use(
      http.get("*/api/v1/me/", () =>
        HttpResponse.json({
          ...meFixture,
          permissions: { "*": ["locations.add_location", "assets.add_asset"] },
        }),
      ),
    );
    renderWithRouter("/");
    expect(await screen.findByRole("link", { name: "Imports" })).toHaveAttribute(
      "href",
      "/administration/imports",
    );
  });
});
