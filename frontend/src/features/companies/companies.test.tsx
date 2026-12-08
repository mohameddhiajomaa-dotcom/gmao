import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import type { Me } from "@/lib/auth/session";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { Company } from "./api";

const COMPANY_ID = "0193a1b2-0000-7000-8000-000000000201";
const NEW_ID = "0193a1b2-0000-7000-8000-000000000202";
const schuler: Company = {
  id: COMPANY_ID,
  code: "TI-00001",
  name: "Schuler Pressen GmbH",
  types: ["MACHINE_BUILDER"],
  tax_id: "",
  country: "DE",
  is_import: true,
  address: "",
  phone: "",
  email: "",
  website: "",
  status: "APPROVED",
  status_reason: "",
  payment_terms: "",
  currency: "EUR",
  incoterm: "",
  min_order_amount: null,
  shipping_fee: null,
  manufacturing_days: 90,
  transport_days: 12,
  customs_days: 7,
  total_lead_time_days: 109,
  created_at: "2026-11-08T08:00:00Z",
  updated_at: "2026-11-08T08:00:00Z",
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

describe("tiers", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([schuler]))),
      http.get("*/api/v1/companies/:id/", ({ params }) =>
        HttpResponse.json({ ...schuler, id: params.id as string }),
      ),
      http.get("*/api/v1/companies/:id/contacts/", () => HttpResponse.json(page([]))),
    );
  });

  it("liste les tiers avec leur statut et leur pays", async () => {
    renderWithRouter("/companies");
    const row = (await screen.findByRole("cell", { name: "Schuler Pressen GmbH" })).closest("tr")!;
    expect(within(row).getByText("Agréé")).toBeInTheDocument();
    expect(within(row).getByRole("cell", { name: "Allemagne" })).toBeInTheDocument();
  });

  it("crée un tiers puis ouvre sa fiche", async () => {
    const calls = capture("post", "companies/", { ...schuler, id: NEW_ID });
    const { user, router } = renderWithRouter("/companies");

    await user.click(await screen.findByRole("button", { name: "Nouveau tiers" }));
    await user.type(screen.getByLabelText("Raison sociale"), "Hydraulique Sfax Services");
    await user.click(screen.getByRole("checkbox", { name: "Réparateur" }));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(router.state.location.pathname).toBe(`/companies/${NEW_ID}`));
    expect(calls[0]).toMatchObject({
      name: "Hydraulique Sfax Services",
      types: ["REPAIRER"],
      country: "TN",
    });
  });

  it("bloque un tiers avec un motif", async () => {
    const calls = capture("post", "companies/:id/block/", { ...schuler, status: "BLOCKED" });
    const { user } = renderWithRouter(`/companies/${COMPANY_ID}`);

    await user.click(await screen.findByRole("button", { name: "Bloquer" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Motif du blocage"), "Livraisons non conformes.");
    await user.click(within(dialog).getByRole("button", { name: "Bloquer" }));

    await waitFor(() => expect(calls).toEqual([{ reason: "Livraisons non conformes." }]));
  });

  it("ajoute un contact principal", async () => {
    const calls = capture("post", "companies/:id/contacts/", {
      id: "c1",
      full_name: "Jürgen Weber",
    });
    const { user } = renderWithRouter(`/companies/${COMPANY_ID}`);

    await user.click(await screen.findByRole("tab", { name: "Contacts" }));
    await user.click(await screen.findByRole("button", { name: "Nouveau contact" }));
    await user.type(screen.getByLabelText("Nom complet"), "Jürgen Weber");
    await user.selectOptions(screen.getByLabelText("Rôle"), "AFTER_SALES");
    await user.click(screen.getByRole("checkbox", { name: "Contact principal" }));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() =>
      expect(calls[0]).toMatchObject({
        full_name: "Jürgen Weber",
        role: "AFTER_SALES",
        is_primary: true,
      }),
    );
  });

  it("affiche l'historique du tiers", async () => {
    server.use(
      http.get("*/api/v1/companies/:id/history/", () =>
        HttpResponse.json(
          page([
            {
              id: 7,
              timestamp: "2026-11-08T08:00:00Z",
              action: "CREATE",
              target_type: "core.company",
              object_pk: COMPANY_ID,
              object_repr: "TI-00001 — Schuler Pressen GmbH",
              changes: [],
              actor: null,
              remote_addr: null,
            },
          ]),
        ),
      ),
    );
    const { user } = renderWithRouter(`/companies/${COMPANY_ID}`);

    await user.click(await screen.findByRole("tab", { name: "Historique" }));

    const day = await screen.findByRole("region", { name: /8 novembre 2026/ });
    expect(within(day).getByText("Création")).toBeInTheDocument();
  });

  it("montre l'historique en frise par jour, avec des valeurs lisibles et un filtre", async () => {
    const change = (field: string, label: string, extra: Record<string, unknown>) => ({
      field,
      label,
      old: null,
      new: null,
      kind: "text",
      old_display: null,
      new_display: null,
      ...extra,
    });
    server.use(
      http.get("*/api/v1/companies/:id/history/", () =>
        HttpResponse.json(
          page([
            {
              id: 9,
              timestamp: "2026-11-16T08:42:00Z",
              action: "UPDATE",
              target_type: "core.company",
              object_pk: COMPANY_ID,
              object_repr: "TI-00001 — Schuler Pressen GmbH",
              changes: [
                change("status", "statut", {
                  old: "UNDER_EVALUATION",
                  new: "APPROVED",
                  old_display: "En évaluation",
                  new_display: "Agréé",
                }),
                change("transport_days", "délai de transport (j)", {
                  old: 5,
                  new: 12,
                  kind: "number",
                }),
              ],
              actor: { id: meFixture.id, full_name: "Nadia Ben Salah" },
              remote_addr: null,
            },
            {
              id: 7,
              timestamp: "2026-11-13T15:05:00Z",
              action: "CREATE",
              target_type: "core.company",
              object_pk: COMPANY_ID,
              object_repr: "TI-00001 — Schuler Pressen GmbH",
              changes: [],
              actor: null,
              remote_addr: null,
            },
          ]),
        ),
      ),
    );
    const { user } = renderWithRouter(`/companies/${COMPANY_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Historique" }));
    const monday = await screen.findByRole("region", { name: /lundi 16 novembre 2026/i });
    const row = within(monday).getByText("statut").closest("tr")!;
    expect(within(row).getByText("En évaluation")).toBeInTheDocument();
    expect(within(row).getByText("Agréé")).toBeInTheDocument();
    expect(within(monday).getByText("12")).toBeInTheDocument();
    expect(within(monday).getByText(/09:42 · Nadia Ben Salah/)).toBeInTheDocument();
    expect(screen.getByRole("region", { name: /vendredi 13 novembre 2026/i })).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Action"), "CREATE");
    expect(screen.queryByRole("region", { name: /lundi 16 novembre/i })).toBeNull();
    const friday = screen.getByRole("region", { name: /vendredi 13 novembre 2026/i });
    expect(within(friday).getByText("Création")).toBeInTheDocument();
  });

  it("ne propose pas la création à un magasinier", async () => {
    const storekeeper: Me = { ...meFixture, permissions: { "*": ["core.view_company"] } };
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(storekeeper)));
    renderWithRouter("/companies");
    expect(await screen.findByRole("cell", { name: "Schuler Pressen GmbH" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Nouveau tiers" })).not.toBeInTheDocument();
  });
});
