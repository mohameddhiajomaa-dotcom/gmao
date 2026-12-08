import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { workOrder, WO_ID } from "@/features/work-orders/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

type State = { code: string; title: string; visible: boolean };

const item = {
  id: WO_ID,
  kind: "work_order",
  code: "OT-2026-00142",
  title: "Fuite d'huile vérin coussin",
  detail: "PR-400 · Presse 400 t",
  state: "IN_PROGRESS",
  state_label: "En cours",
  color: "#f59e0b",
  date: "2026-01-05T08:00:00Z",
  overdue: true,
};

function data(code: string, overrides: Record<string, unknown> = {}) {
  return { code, total: 0, items: [], values: [], ...overrides };
}

describe("accueil", () => {
  let layout: State[];
  let saved: unknown[];
  let resets: number;

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    layout = [
      { code: "my_work_orders", title: "Mes OT", visible: true },
      { code: "my_time", title: "Mon temps", visible: true },
      { code: "overdue_work_orders", title: "OT en retard", visible: false },
    ];
    saved = [];
    resets = 0;
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/dashboard/", () => HttpResponse.json({ widgets: layout })),
      http.put("*/api/v1/dashboard/layout/", async ({ request }) => {
        const body = (await request.json()) as { widgets: { code: string; visible: boolean }[] };
        saved.push(body);
        const titles = Object.fromEntries(layout.map((row) => [row.code, row.title]));
        layout = body.widgets.map((row) => ({ ...row, title: titles[row.code] }));
        return HttpResponse.json({ widgets: layout });
      }),
      http.delete("*/api/v1/dashboard/layout/", () => {
        resets += 1;
        return new HttpResponse(null, { status: 204 });
      }),
      http.get("*/api/v1/dashboard/widgets/:code/", ({ params }) => {
        if (params.code === "my_work_orders") {
          return HttpResponse.json(data("my_work_orders", { total: 1, items: [item] }));
        }
        if (params.code === "my_time") {
          return HttpResponse.json(
            data("my_time", {
              values: [
                {
                  key: "week_hours",
                  label: "Heures pointées cette semaine",
                  value: 12.5,
                  unit: "h",
                },
              ],
            }),
          );
        }
        return HttpResponse.json(
          data(String(params.code), { total: 12, items: [{ ...item, code: "OT-2026-00150" }] }),
        );
      }),
    );
  });

  it("salue l'utilisateur et rappelle ses sites et ses rôles", async () => {
    renderWithRouter("/");
    expect(await screen.findByRole("heading", { name: "Bonjour Nadia" })).toBeInTheDocument();
    expect(screen.getByText("Administrateur — tous les sites")).toBeInTheDocument();
  });

  it("explique quoi faire quand aucun site n'est attribué", async () => {
    server.use(
      http.get("*/api/v1/me/", () =>
        HttpResponse.json({ ...meFixture, sites: [], roles: [], permissions: {} }),
      ),
    );
    renderWithRouter("/");
    expect(
      await screen.findByText(
        "Aucun site ne vous est encore attribué. Contactez votre administrateur.",
      ),
    ).toBeInTheDocument();
  });

  it("montre les widgets du rôle avec leurs lignes et leurs chiffres", async () => {
    renderWithRouter("/");
    const mine = await screen.findByRole("region", { name: "Mes OT" });
    const link = await within(mine).findByRole("link", { name: /OT-2026-00142/ });
    expect(link).toHaveAttribute("href", `/work-orders/${WO_ID}`);
    expect(within(mine).getByText("En retard")).toBeInTheDocument();
    const time = screen.getByRole("region", { name: "Mon temps" });
    expect(await within(time).findByText("12,5 h")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "OT en retard" })).not.toBeInTheDocument();
  });

  it("masque un widget et l'enregistre", async () => {
    const { user } = renderWithRouter("/");
    await screen.findByRole("region", { name: "Mon temps" });
    await user.click(screen.getByRole("button", { name: "Personnaliser" }));
    await user.click(screen.getByRole("button", { name: "Masquer Mon temps" }));
    await waitFor(() => expect(saved).toHaveLength(1));
    expect(saved[0]).toEqual({
      widgets: [
        { code: "my_work_orders", visible: true },
        { code: "my_time", visible: false },
        { code: "overdue_work_orders", visible: false },
      ],
    });
    expect(await screen.findByRole("button", { name: "Afficher Mon temps" })).toBeInTheDocument();
  });

  it("signale un tableau de bord indisponible (audit, défaut 62)", async () => {
    server.use(http.get("*/api/v1/dashboard/", () => HttpResponse.json({}, { status: 500 })));
    renderWithRouter("/");
    expect(await screen.findByRole("alert")).toHaveTextContent("Accueil indisponible");
    expect(screen.queryByText(/Aucun widget/)).toBeNull();
  });

  it("signale un enregistrement de disposition refusé (audit, défaut 63)", async () => {
    server.use(
      http.put("*/api/v1/dashboard/layout/", () =>
        HttpResponse.json(
          { type: "about:blank", code: "error", detail: "Refusé", errors: {} },
          { status: 400 },
        ),
      ),
    );
    const { user } = renderWithRouter("/");
    await screen.findByRole("region", { name: "Mon temps" });
    await user.click(screen.getByRole("button", { name: "Personnaliser" }));
    await user.click(screen.getByRole("button", { name: "Masquer Mon temps" }));
    expect(await screen.findByText("Refusé")).toBeInTheDocument();
  });

  it("change l'ordre des widgets", async () => {
    const { user } = renderWithRouter("/");
    await screen.findByRole("region", { name: "Mon temps" });
    await user.click(screen.getByRole("button", { name: "Personnaliser" }));
    await user.click(screen.getByRole("button", { name: "Monter Mon temps" }));
    await waitFor(() => expect(saved).toHaveLength(1));
    const order = (saved[0] as { widgets: { code: string }[] }).widgets.map((row) => row.code);
    expect(order.slice(0, 2)).toEqual(["my_time", "my_work_orders"]);
  });

  it("rétablit le modèle du rôle", async () => {
    const { user } = renderWithRouter("/");
    await screen.findByRole("region", { name: "Mon temps" });
    await user.click(screen.getByRole("button", { name: "Personnaliser" }));
    await user.click(screen.getByRole("button", { name: "Rétablir" }));
    await waitFor(() => expect(resets).toBe(1));
  });

  it("explique l'absence de widget", async () => {
    layout = [];
    renderWithRouter("/");
    expect(
      await screen.findByText(/Aucun widget pour votre rôle pour l'instant/),
    ).toBeInTheDocument();
  });

  it("garde les autres widgets quand l'un est en erreur", async () => {
    server.use(
      http.get(
        "*/api/v1/dashboard/widgets/my_time/",
        () => new HttpResponse(null, { status: 500 }),
      ),
    );
    renderWithRouter("/");
    const time = await screen.findByRole("region", { name: "Mon temps" });
    expect(await within(time).findByText("Indisponible")).toBeInTheDocument();
    expect(within(time).getByRole("button", { name: "Réessayer" })).toBeInTheDocument();
    const mine = screen.getByRole("region", { name: "Mes OT" });
    expect(await within(mine).findByRole("link", { name: /OT-2026-00142/ })).toBeInTheDocument();
  });

  it("« Voir tout » du backlog mène au Planning pour qui planifie (audit, défaut 140)", async () => {
    layout = [{ code: "backlog", title: "Backlog", visible: true }];
    renderWithRouter("/");
    const region = await screen.findByRole("region", { name: "Backlog" });
    expect(await within(region).findByRole("link", { name: "Voir tout (12)" })).toHaveAttribute(
      "href",
      "/planning",
    );
  });

  it("« Voir tout » des OT en retard ouvre la liste filtrée", async () => {
    layout = [{ code: "overdue_work_orders", title: "OT en retard", visible: true }];
    const queries: URLSearchParams[] = [];
    server.use(
      http.get("*/api/v1/work-orders/", ({ request }) => {
        queries.push(new URL(request.url).searchParams);
        return HttpResponse.json(page([workOrder()]));
      }),
      http.get("*/api/v1/work-order-statuses/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/lookups/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/teams/", () => HttpResponse.json(page([]))),
    );
    const { router, user } = renderWithRouter("/");
    const region = await screen.findByRole("region", { name: "OT en retard" });
    await user.click(await within(region).findByRole("link", { name: "Voir tout (12)" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/work-orders"));
    await waitFor(() => expect(queries.at(-1)?.get("overdue")).toBe("true"));
  });
});
