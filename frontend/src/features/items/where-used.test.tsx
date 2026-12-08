import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { machine, MACHINE_ID, pressFamily } from "@/features/assets/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { bearings, item, mechanical, ROU, SKF_ID, units } from "./fixtures";

const REASON = "PM-80 réformé le 08/11/2026 : seul équipement à utiliser cet article.";

const usages = [
  {
    kind: "BOM",
    asset: "0193a1b2-0000-7000-8000-000000000901",
    asset_code: "PR-400-M1",
    asset_name: "Moteur de pompe",
    node_type: "COMPONENT",
    status: "IN_SERVICE",
    site_code: "SFX",
    machine: MACHINE_ID,
    machine_code: "PR-400",
    installed_quantity: "2.000",
    position_ref: "M1-1",
  },
  {
    kind: "SPARE",
    asset: "0193a1b2-0000-7000-8000-000000000902",
    asset_code: "PM-80-M1",
    asset_name: "Moteur",
    node_type: "COMPONENT",
    status: "DECOMMISSIONED",
    site_code: "SOU",
    machine: "0193a1b2-0000-7000-8000-000000000903",
    machine_code: "PM-80",
    installed_quantity: "1.000",
    position_ref: "",
  },
];

describe("où utilisé et articles à revoir", () => {
  let current: ReturnType<typeof item>;

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    current = item({ review_status: "TO_REVIEW", review_reason: REASON });
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/items/to-review/", () =>
        HttpResponse.json({ ...page([current]), count: 3 }),
      ),
      http.get("*/api/v1/items/:id/where-used/", () => HttpResponse.json(usages)),
      http.get("*/api/v1/items/:id/references/", () => HttpResponse.json([])),
      http.get("*/api/v1/items/:id/equivalences/", () => HttpResponse.json([])),
      http.get("*/api/v1/items/:id/", () => HttpResponse.json(current)),
      http.get("*/api/v1/items/", () => HttpResponse.json(page([current]))),
      http.get("*/api/v1/item-categories/", () => HttpResponse.json(page([mechanical, bearings]))),
      http.get("*/api/v1/item-categories/:id/", ({ params }) =>
        HttpResponse.json(params.id === ROU ? bearings : mechanical),
      ),
      http.get("*/api/v1/units/", () => HttpResponse.json(page(units))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
    );
  });

  it("liste les équipements qui utilisent l'article et le total en service", async () => {
    const { user } = renderWithRouter(`/items/${SKF_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Où utilisé" }));
    const active = (await screen.findByRole("link", { name: "PR-400-M1" })).closest("tr")!;
    expect(within(active).getByText("Nomenclature")).toBeInTheDocument();
    expect(within(active).getByText("M1-1")).toBeInTheDocument();
    const old = screen.getByRole("link", { name: "PM-80-M1" }).closest("tr")!;
    expect(within(old).getByText("Pièce de remplacement")).toBeInTheDocument();
    expect(within(old).getByText("Réformé")).toBeInTheDocument();
    expect(screen.getByText("Installé sur les équipements actifs : 2 pce")).toBeInTheDocument();
  });

  it("montre le motif de la révision et marque l'article comme revu", async () => {
    const calls: unknown[] = [];
    server.use(
      http.post("*/api/v1/items/:id/mark-reviewed/", async ({ request }) => {
        calls.push(await request.json());
        current = item({ review_status: "OK", review_reason: "Gardé pour la PR-630" });
        return HttpResponse.json(current);
      }),
    );
    const { user } = renderWithRouter(`/items/${SKF_ID}`);
    const banner = await screen.findByRole("status", { name: "Article à revoir" });
    expect(within(banner).getByText(REASON)).toBeInTheDocument();
    await user.type(within(banner).getByLabelText("Note (facultative)"), "Gardé pour la PR-630");
    await user.click(within(banner).getByRole("button", { name: "Marquer comme revu" }));
    await waitFor(() => expect(calls).toEqual([{ note: "Gardé pour la PR-630" }]));
    await waitFor(() =>
      expect(screen.queryByRole("status", { name: "Article à revoir" })).not.toBeInTheDocument(),
    );
  });

  it("montre le bandeau sans le bouton à un technicien", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter(`/items/${SKF_ID}`);
    const banner = await screen.findByRole("status", { name: "Article à revoir" });
    expect(within(banner).queryByRole("button", { name: "Marquer comme revu" })).toBeNull();
  });

  it("propose le raccourci « À revoir » dans la liste des pièces", async () => {
    const { user } = renderWithRouter("/items");
    await user.click(await screen.findByRole("button", { name: "À revoir (3)" }));
    expect(screen.getByRole("button", { name: "À revoir (3)" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("prévient, à la réforme, que des pièces seront marquées à revoir", async () => {
    server.use(
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(machine())),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
    );
    const { user } = renderWithRouter(`/assets/${MACHINE_ID}`);
    await user.click(await screen.findByRole("button", { name: "Changer le statut" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("Nouveau statut"), "DECOMMISSIONED");
    expect(
      within(dialog).getByText(
        "Les pièces utilisées uniquement par cette machine seront marquées « à revoir ».",
      ),
    ).toBeInTheDocument();
  });
});
