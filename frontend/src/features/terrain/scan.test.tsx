import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { MACHINE } from "./fixtures";
import { cleanupTerrain, renderTerrain } from "./test-utils";

describe("Application terrain : scanner (lot 26.3)", () => {
  afterEach(cleanupTerrain);

  it("le QR d'une machine montre sa fiche du téléphone et « Nouvelle DI »", async () => {
    const { user } = await renderTerrain("/terrain/scan");
    const manual = await screen.findByLabelText("Code de la machine");
    await user.type(manual, `https://gmao.example/assets/${MACHINE}{Enter}`);
    const card = await screen.findByRole("region", { name: "PR-250" });
    expect(
      within(card).getByText("Bât. B › Emboutissage", { selector: "p.text-sm" }),
    ).toBeInTheDocument();
    expect(within(card).getAllByText("PR-250 — Presse 250 t").length).toBeGreaterThan(0);
    expect(within(card).getByText("OT-2026-00151")).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: "Nouvelle DI" })).toHaveAttribute(
      "href",
      `/terrain/request?asset=${MACHINE}`,
    );
  });

  it("un code inconnu le dit", async () => {
    const { user } = await renderTerrain("/terrain/scan");
    await user.type(await screen.findByLabelText("Code de la machine"), "XYZ-999{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Code inconnu sur ce téléphone.");
  });
});
