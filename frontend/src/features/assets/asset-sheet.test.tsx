import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { Asset } from "./api";
import { COMPONENT_ID, machine, MACHINE_ID, pressFamily } from "./fixtures";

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

describe("fiche machine", () => {
  let current: Asset;
  let detailRequests: number;

  beforeEach(() => {
    tokenStore.set("token");
    current = machine();
    detailRequests = 0;
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/", () => {
        detailRequests += 1;
        return HttpResponse.json(current);
      }),
      http.get("*/api/v1/assets/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/assets/:id/criticality-assessments/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/units/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/criticality-grid/", () => HttpResponse.json(grid)),
    );
  });

  it("affiche l'en-tête de la machine", async () => {
    renderWithRouter(`/assets/${MACHINE_ID}`);
    expect(
      await screen.findByRole("heading", { name: "PR-400 · Presse 400 t" }),
    ).toBeInTheDocument();
    expect(screen.getByText("En service")).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Emplacement" })).toHaveTextContent(
      "Bâtiment A › Rez-de-chaussée › Atelier emboutissage › Ligne E1",
    );
    expect(screen.getByText("Arrêt : 850,000 TND/h")).toBeInTheDocument();
  });

  it("enregistre l'onglet Général avec la version et les attributs", async () => {
    const calls: unknown[] = [];
    server.use(
      http.patch("*/api/v1/assets/:id/", async ({ request }) => {
        calls.push(await request.json());
        return HttpResponse.json({ ...current, version: 4 });
      }),
    );
    const { user } = renderWithRouter(`/assets/${MACHINE_ID}`);
    const name = await screen.findByLabelText("Désignation");
    await user.clear(name);
    await user.type(name, "Presse Schuler 400 t");
    const force = await screen.findByLabelText("Force (t)");
    await user.clear(force);
    await user.type(force, "450");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toMatchObject({
      version: 3,
      name: "Presse Schuler 400 t",
      attributes: { force_t: 450 },
    });
  });

  it("recharge la fiche après un conflit de version", async () => {
    server.use(
      http.patch("*/api/v1/assets/:id/", () =>
        HttpResponse.json(
          {
            type: "conflict",
            code: "stale_version",
            detail: "Cette fiche a été modifiée entre-temps par quelqu'un d'autre.",
            errors: {},
          },
          { status: 409 },
        ),
      ),
    );
    const { user } = renderWithRouter(`/assets/${MACHINE_ID}`);
    await screen.findByLabelText("Désignation");
    const before = detailRequests;
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(
      await screen.findByText(
        "Cette fiche a été modifiée entre-temps par quelqu'un d'autre. Elle a été rechargée.",
      ),
    ).toBeInTheDocument();
    await waitFor(() => expect(detailRequests).toBeGreaterThan(before));
  });

  it("une réforme exige un motif", async () => {
    const calls: unknown[] = [];
    server.use(
      http.post("*/api/v1/assets/:id/change-status/", async ({ request }) => {
        calls.push(await request.json());
        return HttpResponse.json({ ...current, status: "DECOMMISSIONED" });
      }),
    );
    const { user } = renderWithRouter(`/assets/${MACHINE_ID}`);
    await user.click(await screen.findByRole("button", { name: "Changer le statut" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByRole("option", { name: "En service" })).not.toBeInTheDocument();
    await user.selectOptions(within(dialog).getByLabelText("Nouveau statut"), "DECOMMISSIONED");
    expect(within(dialog).getByText(/Définitif/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    expect(await within(dialog).findByText("Indiquez le motif de la réforme.")).toBeInTheDocument();
    expect(calls).toHaveLength(0);
    await user.type(within(dialog).getByLabelText("Motif"), "Remplacée par PR-630");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() =>
      expect(calls).toEqual([{ status: "DECOMMISSIONED", reason: "Remplacée par PR-630" }]),
    );
  });

  it("montre la criticité calculée avant de l'enregistrer", async () => {
    const calls: unknown[] = [];
    server.use(
      http.post("*/api/v1/assets/:id/criticality-assessments/", async ({ request }) => {
        calls.push(await request.json());
        return HttpResponse.json({}, { status: 201 });
      }),
    );
    const { user } = renderWithRouter(`/assets/${MACHINE_ID}`);
    await user.click(await screen.findByRole("button", { name: "Évaluer la criticité" }));
    const dialog = await screen.findByRole("dialog");
    const notes = { Sécurité: "4", Production: "4", Qualité: "2", Environnement: "1", Coût: "2" };
    for (const [label, value] of Object.entries(notes)) {
      await user.selectOptions(within(dialog).getByLabelText(label), value);
    }
    expect(within(dialog).getByText("3,10 — A")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() =>
      expect(calls).toEqual([
        {
          scores: { safety: 4, production: 4, quality: 2, environment: 1, cost: 2 },
          comment: "",
        },
      ]),
    );
  });

  it("un technicien voit une fiche en lecture seule", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter(`/assets/${MACHINE_ID}`);
    expect(await screen.findByLabelText("Désignation")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Changer le statut" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Enregistrer" })).not.toBeInTheDocument();
  });

  it("la fiche d'un composant renvoie à sa machine", async () => {
    current = machine({
      id: COMPONENT_ID,
      node_type: "COMPONENT",
      parent: MACHINE_ID,
      location: null,
      code: "PR-400-M1",
      name: "Moteur principal",
      asset_class: null,
      asset_class_name: null,
      attributes: {},
      criticality: "",
      machine: { id: MACHINE_ID, code: "PR-400", name: "Presse 400 t" },
      ancestors: [{ id: MACHINE_ID, code: "PR-400", name: "Presse 400 t", node_type: "MACHINE" }],
    });
    renderWithRouter(`/assets/${COMPONENT_ID}`);
    expect(await screen.findByRole("link", { name: "PR-400 · Presse 400 t" })).toHaveAttribute(
      "href",
      `/assets/${MACHINE_ID}`,
    );
    expect(screen.queryByRole("tab", { name: "Fournisseurs & SAV" })).not.toBeInTheDocument();
  });
});
