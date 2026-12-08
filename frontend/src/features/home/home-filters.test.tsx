import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, SITE_SFX, SITE_SOU } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const PRESSES = "0193a1b2-0000-7000-8000-000000000c01";
const OVENS = "0193a1b2-0000-7000-8000-000000000c02";
const PR400 = "0193a1b2-0000-7000-8000-000000000c11";
const FO02 = "0193a1b2-0000-7000-8000-000000000c12";
const ALL_FIELDS = ["site", "family", "machine", "period"];
const EMPTY = {
  sites: [] as string[],
  families: [] as string[],
  machines: [] as string[],
  period: "",
  from: null as string | null,
  to: null as string | null,
};

const options = {
  fields: ALL_FIELDS,
  sites: [
    { id: SITE_SFX, label: "Usine de Sfax" },
    { id: SITE_SOU, label: "Usine de Sousse" },
  ],
  families: [
    { id: OVENS, label: "Fours" },
    { id: PRESSES, label: "Presses" },
  ],
  machines: [
    { id: FO02, label: "FO-02 — Four 2", site: SITE_SOU, family: OVENS },
    { id: PR400, label: "PR-400 — Presse 400 t", site: SITE_SFX, family: PRESSES },
  ],
  periods: [
    { code: "this_month", label: "mois en cours" },
    { code: "last_month", label: "mois précédent" },
    { code: "last_3_months", label: "3 derniers mois" },
    { code: "last_12_months", label: "12 derniers mois" },
    { code: "this_year", label: "année en cours" },
    { code: "custom", label: "dates choisies" },
  ],
};

let queries: URLSearchParams[] = [];

function kpis(query: URLSearchParams) {
  const parts = [
    ...query.getAll("site").map((id) => options.sites.find((row) => row.id === id)?.label),
    ...query.getAll("family").map((id) => options.families.find((row) => row.id === id)?.label),
    query.get("period") === "last_3_months" ? "3 derniers mois" : undefined,
  ].filter(Boolean);
  return {
    code: "site_kpis",
    title: parts.length ? `Indicateurs — ${parts.join(" · ")}` : "Indicateurs du site",
    total: 3,
    items: [],
    values: [{ key: "mtbf", label: "MTBF", value: 148, unit: "h" }],
  };
}

describe("accueil : filtre de chaque carte", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    queries = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/dashboard/", () =>
        HttpResponse.json({
          widgets: [
            {
              code: "site_kpis",
              title: "Indicateurs du site",
              visible: true,
              fields: ALL_FIELDS,
              filters: EMPTY,
            },
            { code: "my_work_orders", title: "Mes OT", visible: true, fields: [], filters: EMPTY },
          ],
          views: [],
          active_view: null,
        }),
      ),
      http.get("*/api/v1/dashboard/widgets/:code/filter-options/", () =>
        HttpResponse.json(options),
      ),
      http.get("*/api/v1/dashboard/widgets/:code/", ({ request, params }) => {
        const query = new URL(request.url).searchParams;
        if (params.code === "site_kpis") {
          queries.push(query);
          return HttpResponse.json(kpis(query));
        }
        return HttpResponse.json({
          code: params.code,
          title: "Mes OT",
          total: 0,
          items: [],
          values: [],
        });
      }),
    );
  });

  async function openFilter() {
    const rendered = renderWithRouter("/");
    const region = await screen.findByRole("region", { name: "Indicateurs du site" });
    await rendered.user.click(within(region).getByRole("button", { name: "Filtre" }));
    const dialog = await screen.findByRole("dialog");
    return { ...rendered, dialog };
  }

  it("ouvre la petite fenêtre avec les onglets de la carte", async () => {
    const { dialog } = await openFilter();
    for (const name of ["Site", "Famille", "Machine", "Période"]) {
      expect(within(dialog).getByRole("tab", { name })).toBeInTheDocument();
    }
    expect(within(dialog).getByRole("button", { name: "Confirmer" })).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Effacer" })).toBeInTheDocument();
  });

  it("ne recalcule qu'après « Confirmer », puis le titre suit le filtre", async () => {
    const { user, dialog } = await openFilter();
    const before = queries.length;
    await user.click(within(dialog).getByRole("tab", { name: "Famille" }));
    await user.click(await within(dialog).findByRole("checkbox", { name: "Presses" }));
    await user.click(within(dialog).getByRole("tab", { name: "Période" }));
    await user.click(within(dialog).getByRole("radio", { name: "3 derniers mois" }));
    expect(within(dialog).getByText(/Choisi : Presses · 3 derniers mois/)).toBeInTheDocument();
    expect(queries).toHaveLength(before);
    await user.click(within(dialog).getByRole("button", { name: "Confirmer" }));
    await waitFor(() => expect(queries.at(-1)?.get("family")).toBe(PRESSES));
    expect(queries.at(-1)?.get("period")).toBe("last_3_months");
    const region = await screen.findByRole("region", {
      name: "Indicateurs — Presses · 3 derniers mois",
    });
    expect(within(region).getByRole("button", { name: "Filtre (2)" })).toBeInTheDocument();
  });

  it("« Rechercher » réduit la liste et « (Tout sélectionner) » coche tout", async () => {
    const { user, dialog } = await openFilter();
    await user.click(within(dialog).getByRole("tab", { name: "Famille" }));
    await user.type(await within(dialog).findByRole("searchbox", { name: "Rechercher" }), "Fou");
    expect(within(dialog).queryByRole("checkbox", { name: "Presses" })).toBeNull();
    await user.clear(within(dialog).getByRole("searchbox", { name: "Rechercher" }));
    await user.click(within(dialog).getByRole("checkbox", { name: "(Tout sélectionner)" }));
    expect(within(dialog).getByRole("checkbox", { name: "Presses" })).toBeChecked();
    expect(within(dialog).getByRole("checkbox", { name: "Fours" })).toBeChecked();
  });

  it("la liste des machines suit le site coché", async () => {
    const { user, dialog } = await openFilter();
    await user.click(await within(dialog).findByRole("checkbox", { name: "Usine de Sfax" }));
    await user.click(within(dialog).getByRole("tab", { name: "Machine" }));
    expect(
      await within(dialog).findByRole("checkbox", { name: "PR-400 — Presse 400 t" }),
    ).toBeInTheDocument();
    expect(within(dialog).queryByRole("checkbox", { name: "FO-02 — Four 2" })).toBeNull();
  });

  it("décocher un site retire ses machines choisies (audit, défaut 65)", async () => {
    const { user, dialog } = await openFilter();
    await user.click(await within(dialog).findByRole("checkbox", { name: "Usine de Sfax" }));
    await user.click(within(dialog).getByRole("tab", { name: "Machine" }));
    await user.click(
      await within(dialog).findByRole("checkbox", { name: "PR-400 — Presse 400 t" }),
    );
    await user.click(within(dialog).getByRole("tab", { name: "Site" }));
    await user.click(within(dialog).getByRole("checkbox", { name: "Usine de Sfax" }));
    await user.click(within(dialog).getByRole("checkbox", { name: "Usine de Sousse" }));
    await user.click(within(dialog).getByRole("button", { name: "Confirmer" }));
    await waitFor(() => expect(queries.at(-1)?.getAll("site")).toEqual([SITE_SOU]));
    expect(queries.at(-1)?.getAll("machine")).toEqual([]);
  });

  it("« Effacer » revient au titre de la carte", async () => {
    const { user, dialog } = await openFilter();
    await user.click(await within(dialog).findByRole("checkbox", { name: "Usine de Sfax" }));
    await user.click(within(dialog).getByRole("button", { name: "Confirmer" }));
    const region = await screen.findByRole("region", { name: "Indicateurs — Usine de Sfax" });
    await user.click(within(region).getByRole("button", { name: "Filtre (1)" }));
    await user.click(
      within(await screen.findByRole("dialog")).getByRole("button", { name: "Effacer" }),
    );
    expect(await screen.findByRole("region", { name: "Indicateurs du site" })).toBeInTheDocument();
    expect(queries.at(-1)?.getAll("site")).toEqual([]);
  });

  it("« Mes OT » n'a pas de bouton « Filtre »", async () => {
    renderWithRouter("/");
    const mine = await screen.findByRole("region", { name: "Mes OT" });
    expect(within(mine).queryByRole("button", { name: /Filtre/ })).toBeNull();
  });

  it("« Voir tout » emporte le site et la période vers les indicateurs", async () => {
    const { user, dialog } = await openFilter();
    await user.click(await within(dialog).findByRole("checkbox", { name: "Usine de Sfax" }));
    await user.click(within(dialog).getByRole("tab", { name: "Période" }));
    await user.click(within(dialog).getByRole("radio", { name: "3 derniers mois" }));
    await user.click(within(dialog).getByRole("button", { name: "Confirmer" }));
    const region = await screen.findByRole("region", {
      name: "Indicateurs — Usine de Sfax · 3 derniers mois",
    });
    const link = within(region).getByRole("link", { name: /Voir tout/ });
    const target = new URL(link.getAttribute("href") ?? "", "http://localhost");
    expect(target.pathname).toBe("/indicators");
    expect(target.searchParams.get("site")).toBe(SITE_SFX);
    expect(target.searchParams.get("period")).toBe("last3m");
  });
});
