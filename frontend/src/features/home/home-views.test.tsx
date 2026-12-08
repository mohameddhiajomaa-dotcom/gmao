import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const V1 = "0193a1b2-0000-7000-8000-000000000d01";
const V2 = "0193a1b2-0000-7000-8000-000000000d02";
const PRESSES = "0193a1b2-0000-7000-8000-000000000c01";
const ALL_FIELDS = ["site", "family", "machine", "period"];
const EMPTY = {
  sites: [] as string[],
  families: [] as string[],
  machines: [] as string[],
  period: "",
  from: null as string | null,
  to: null as string | null,
};

type Widget = {
  code: string;
  title: string;
  visible: boolean;
  fields: string[];
  filters: typeof EMPTY;
};

const defaults: Widget[] = [
  {
    code: "site_kpis",
    title: "Indicateurs du site",
    visible: true,
    fields: ALL_FIELDS,
    filters: EMPTY,
  },
  { code: "my_work_orders", title: "Mes OT", visible: true, fields: [], filters: EMPTY },
];
const presses: Widget[] = [
  {
    ...defaults[0],
    filters: { ...EMPTY, sites: [SITE_SFX], period: "last_3_months" },
  },
  defaults[1],
];

let state: { widgets: Widget[]; views: { id: string; name: string }[]; active_view: string | null };
let queries: URLSearchParams[];
let calls: { method: string; path: string; body: unknown }[];

function record(method: string, path: string, body: unknown) {
  calls.push({ method, path, body });
}

describe("accueil : vues nommées", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    state = { widgets: defaults, views: [{ id: V1, name: "Presses Sfax" }], active_view: null };
    queries = [];
    calls = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/dashboard/", () => HttpResponse.json(state)),
      http.put("*/api/v1/dashboard/active-view/", async ({ request }) => {
        const body = (await request.json()) as { view: string | null };
        record("PUT", "active-view", body);
        state = { ...state, active_view: body.view, widgets: body.view ? presses : defaults };
        return HttpResponse.json(state);
      }),
      http.post("*/api/v1/dashboard/views/", async ({ request }) => {
        const body = (await request.json()) as { name: string; widgets: Widget[] };
        record("POST", "views", body);
        state = {
          widgets: state.widgets,
          views: [...state.views, { id: V2, name: body.name }],
          active_view: V2,
        };
        return HttpResponse.json({ id: V2, name: body.name }, { status: 201 });
      }),
      http.put("*/api/v1/dashboard/views/:id/", async ({ request, params }) => {
        const body = await request.json();
        record("PUT", `views/${String(params.id)}`, body);
        return HttpResponse.json({ id: params.id, name: "Presses Sfax" });
      }),
      http.delete("*/api/v1/dashboard/views/:id/", ({ params }) => {
        record("DELETE", `views/${String(params.id)}`, null);
        state = { widgets: defaults, views: [], active_view: null };
        return new HttpResponse(null, { status: 204 });
      }),
      http.get("*/api/v1/dashboard/widgets/:code/filter-options/", () =>
        HttpResponse.json({
          fields: ALL_FIELDS,
          sites: [{ id: SITE_SFX, label: "Usine de Sfax" }],
          families: [{ id: PRESSES, label: "Presses" }],
          machines: [],
          periods: [{ code: "last_3_months", label: "3 derniers mois" }],
        }),
      ),
      http.get("*/api/v1/dashboard/widgets/:code/", ({ request, params }) => {
        const query = new URL(request.url).searchParams;
        if (params.code === "site_kpis") queries.push(query);
        return HttpResponse.json({
          code: params.code,
          title: params.code === "site_kpis" ? "Indicateurs" : "Mes OT",
          total: 0,
          items: [],
          values: [],
        });
      }),
    );
  });

  afterEach(() => vi.restoreAllMocks());

  async function confirmPresses(user: ReturnType<typeof renderWithRouter>["user"]) {
    const region = await screen.findByRole("region", { name: "Indicateurs" });
    await user.click(within(region).getByRole("button", { name: /Filtre/ }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("tab", { name: "Famille" }));
    await user.click(await within(dialog).findByRole("checkbox", { name: "Presses" }));
    await user.click(within(dialog).getByRole("button", { name: "Confirmer" }));
  }

  it("liste « Vue par défaut » et les vues enregistrées", async () => {
    renderWithRouter("/");
    const select = await screen.findByRole("combobox", { name: "Vue" });
    const names = within(select)
      .getAllByRole("option")
      .map((option) => option.textContent);
    expect(names).toEqual(["Vue de mon rôle", "Presses Sfax"]);
  });

  it("choisir une vue la rouvre avec les filtres de ses cartes", async () => {
    const { user } = renderWithRouter("/");
    await user.selectOptions(await screen.findByRole("combobox", { name: "Vue" }), V1);
    await waitFor(() =>
      expect(calls).toContainEqual({ method: "PUT", path: "active-view", body: { view: V1 } }),
    );
    await waitFor(() =>
      expect(
        queries.some(
          (query) => query.get("site") === SITE_SFX && query.get("period") === "last_3_months",
        ),
      ).toBe(true),
    );
  });

  it("un filtre confirmé marque la vue modifiée ; « Enregistrer la vue » envoie les filtres", async () => {
    state = { ...state, active_view: V1, widgets: presses };
    const { user } = renderWithRouter("/");
    await confirmPresses(user);
    expect(await screen.findByText("Vue modifiée — non enregistrée")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Enregistrer la vue" }));
    await waitFor(() => expect(calls.some((call) => call.path === `views/${V1}`)).toBe(true));
    const saved = calls.find((call) => call.path === `views/${V1}`)!.body as { widgets: Widget[] };
    expect(saved.widgets[0]).toMatchObject({
      code: "site_kpis",
      visible: true,
      filters: { sites: [SITE_SFX], families: [PRESSES], period: "last_3_months" },
    });
    await waitFor(() => expect(screen.queryByText("Vue modifiée — non enregistrée")).toBeNull());
  });

  it("confirmer un filtre identique ne marque pas la vue modifiée (audit, défaut 67)", async () => {
    state = { ...state, active_view: V1, widgets: presses };
    const { user } = renderWithRouter("/");
    const region = await screen.findByRole("region", { name: /Indicateurs/ });
    await user.click(within(region).getByRole("button", { name: /Filtre/ }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Confirmer" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.queryByText("Vue modifiée — non enregistrée")).toBeNull();
  });

  it("« Annuler les changements » revient à la vue enregistrée", async () => {
    state = { ...state, active_view: V1, widgets: presses };
    const { user } = renderWithRouter("/");
    await confirmPresses(user);
    await user.click(await screen.findByRole("button", { name: "Annuler les changements" }));
    expect(screen.queryByText("Vue modifiée — non enregistrée")).toBeNull();
    await waitFor(() => expect(queries.at(-1)?.getAll("family")).toEqual([]));
  });

  it("dans la « Vue par défaut », on enregistre sous un nouveau nom", async () => {
    const { user } = renderWithRouter("/");
    await screen.findByRole("region", { name: "Indicateurs" });
    expect(screen.queryByRole("button", { name: "Enregistrer la vue" })).toBeNull();
    await confirmPresses(user);
    await user.click(screen.getByRole("button", { name: "Enregistrer sous…" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Nom de la vue"), "Sousse 12 mois");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls.some((call) => call.path === "views")).toBe(true));
    const body = calls.find((call) => call.path === "views")!.body as {
      name: string;
      widgets: Widget[];
    };
    expect(body.name).toBe("Sousse 12 mois");
    expect(body.widgets.map((row) => row.code)).toEqual(["site_kpis", "my_work_orders"]);
    expect(body.widgets[0].filters.families).toEqual([PRESSES]);
  });

  it("changer de vue avec des changements demande confirmation", async () => {
    state = { ...state, active_view: V1, widgets: presses };
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    const { user } = renderWithRouter("/");
    await confirmPresses(user);
    const select = screen.getByRole("combobox", { name: "Vue" });
    await user.selectOptions(select, "");
    expect(confirm).toHaveBeenCalled();
    expect(calls.some((call) => call.path === "active-view")).toBe(false);
    expect(select).toHaveValue(V1);
    confirm.mockReturnValue(true);
    await user.selectOptions(select, "");
    await waitFor(() =>
      expect(calls).toContainEqual({ method: "PUT", path: "active-view", body: { view: null } }),
    );
  });

  it("dans une vue nommée, réordonner marque la vue modifiée sans toucher la vue par défaut", async () => {
    state = { ...state, active_view: V1, widgets: presses };
    let layoutSaved = 0;
    server.use(
      http.put("*/api/v1/dashboard/layout/", () => {
        layoutSaved += 1;
        return HttpResponse.json(state);
      }),
    );
    const { user } = renderWithRouter("/");
    await screen.findByRole("region", { name: "Mes OT" });
    await user.click(screen.getByRole("button", { name: "Personnaliser" }));
    await user.click(screen.getByRole("button", { name: "Monter Mes OT" }));
    expect(await screen.findByText("Vue modifiée — non enregistrée")).toBeInTheDocument();
    expect(layoutSaved).toBe(0);
  });

  it("supprimer puis rétablir la vue de mon rôle (bloc 4.2)", async () => {
    server.use(
      http.put("*/api/v1/dashboard/role-view/", async ({ request }) => {
        const body = (await request.json()) as { hidden: boolean };
        record("PUT", "role-view", body);
        state = {
          ...state,
          role_view_hidden: body.hidden,
          active_view: body.hidden ? V1 : state.active_view,
        } as typeof state;
        return HttpResponse.json(state);
      }),
    );
    const { user } = renderWithRouter("/");
    await user.click(await screen.findByRole("button", { name: "Supprimer la vue de mon rôle" }));
    await waitFor(() =>
      expect(calls).toContainEqual({ method: "PUT", path: "role-view", body: { hidden: true } }),
    );
    const select = screen.getByRole("combobox", { name: "Vue" });
    await waitFor(() =>
      expect(within(select).queryByRole("option", { name: "Vue de mon rôle" })).toBeNull(),
    );
    await user.click(screen.getByRole("button", { name: "Rétablir la vue de mon rôle" }));
    await waitFor(() =>
      expect(calls).toContainEqual({ method: "PUT", path: "role-view", body: { hidden: false } }),
    );
  });

  it("« Annuler » après suppression recrée la vue ; étoile = vue d'arrivée (bloc 4.2)", async () => {
    state = { ...state, active_view: V1, widgets: presses };
    const { user } = renderWithRouter("/");
    await user.click(await screen.findByRole("button", { name: /Ouvrir à l'arrivée/ }));
    await waitFor(() =>
      expect(calls).toContainEqual({ method: "PUT", path: `views/${V1}`, body: { is_home: true } }),
    );
    await user.click(screen.getByRole("button", { name: "Supprimer la vue" }));
    await user.click(await screen.findByRole("button", { name: "Annuler" }));
    await waitFor(() =>
      expect(calls.some((call) => call.method === "POST" && call.path === "views")).toBe(true),
    );
    const posted = calls.find((call) => call.method === "POST")!.body as { name: string };
    expect(posted.name).toBe("Presses Sfax");
  });

  it("« Supprimer la vue » revient à la « Vue par défaut »", async () => {
    state = { ...state, active_view: V1, widgets: presses };
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const { user } = renderWithRouter("/");
    await user.click(await screen.findByRole("button", { name: "Supprimer la vue" }));
    await waitFor(() => expect(calls.some((call) => call.method === "DELETE")).toBe(true));
    await waitFor(() => expect(screen.getByRole("combobox", { name: "Vue" })).toHaveValue(""));
  });
});
