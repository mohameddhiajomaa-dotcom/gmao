import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { WORK_TECHNICIAN_PERMISSIONS } from "@/features/work-requests/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { MACHINE_ID, statuses, workOrder, woTypes } from "./fixtures";

describe("ordres de travail", () => {
  let queries: URLSearchParams[];
  let created: Record<string, unknown>[];

  beforeEach(() => {
    tokenStore.set("token");
    queries = [];
    created = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-orders/", ({ request }) => {
        queries.push(new URL(request.url).searchParams);
        return HttpResponse.json(
          page([
            workOrder({
              due_date: "2026-01-05T08:00:00Z",
              asset_code: "PR-400-HYD",
              asset_name: "Groupe hydraulique",
              machine: { id: MACHINE_ID, code: "PR-400", name: "Presse 400 t" },
            }),
            workOrder({
              id: "wo-3",
              code: "OT-2026-00150",
              asset: null,
              asset_code: null,
              asset_name: null,
              machine: null,
              location_name: "Atelier presses",
            }),
            workOrder({
              id: "wo-2",
              code: "OT-2026-00143",
              title: "Capteur de présence",
              priority: 4,
              status: {
                id: "s",
                code: "DRAFT",
                label: "Brouillon",
                base_state: "DRAFT",
                color: "#9ca3af",
              },
              base_state: "DRAFT",
            }),
          ]),
        );
      }),
      http.get("*/api/v1/work-order-statuses/", () => HttpResponse.json(page(statuses))),
      http.get("*/api/v1/lookups/", () => HttpResponse.json(page(woTypes))),
      http.get("*/api/v1/teams/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/employees/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/assets/", () =>
        HttpResponse.json(
          page([{ id: MACHINE_ID, code: "PR-400", name: "Presse 400 t", machine: null }]),
        ),
      ),
      http.post("*/api/v1/work-orders/", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        created.push(body);
        return HttpResponse.json(workOrder({ id: "new", code: "OT-2026-00144" }), {
          status: 201,
        });
      }),
      http.get("*/api/v1/work-orders/:id/", () => HttpResponse.json(workOrder())),
    );
  });

  it("liste les OT avec leur statut, leur priorité et l'échéance dépassée", async () => {
    renderWithRouter("/work-orders");
    await screen.findByRole("link", { name: "OT-2026-00142" });
    const rows = screen.getAllByRole("row").slice(1);
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveTextContent("OT-2026-00142");
    expect(within(rows[0]).getByText("Approuvé")).toBeInTheDocument();
    expect(within(rows[0]).getByText("P2")).toBeInTheDocument();
    expect(within(rows[0]).getByText(/En retard/)).toBeInTheDocument();
    expect(within(rows[2]).queryByText(/En retard/)).toBeNull();
  });

  it("colonne Machine : machine racine, composant, ou emplacement (bloc 5.1)", async () => {
    renderWithRouter("/work-orders");
    await screen.findByRole("link", { name: "OT-2026-00142" });
    const rows = screen.getAllByRole("row").slice(1);
    expect(within(rows[0]).getByText("PR-400")).toBeInTheDocument();
    expect(within(rows[0]).getByText("Presse 400 t")).toBeInTheDocument();
    expect(within(rows[0]).getByText(/Groupe hydraulique/)).toBeInTheDocument();
    expect(within(rows[1]).getByText("Atelier presses")).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Machine" })).toBeInTheDocument();
  });

  it("une seule barre de filtres : plus de listes déroulantes, bascule « En retard »", async () => {
    const { user } = renderWithRouter("/work-orders");
    await screen.findAllByRole("row");
    expect(screen.queryByLabelText("Statut")).toBeNull();
    expect(screen.queryByRole("combobox", { name: "Équipe" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "En retard" }));
    await waitFor(() => expect(queries.at(-1)?.get("overdue")).toBe("true"));
    expect(screen.getByRole("button", { name: "En retard" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("filtre « Mes OT »", async () => {
    const { user } = renderWithRouter("/work-orders");
    await screen.findAllByRole("row");
    await user.click(screen.getByRole("button", { name: "Mes OT" }));
    await waitFor(() => expect(queries.at(-1)?.get("mine")).toBe("true"));
  });

  it("crée un OT", async () => {
    const { user, router } = renderWithRouter("/work-orders");
    await user.click(await screen.findByRole("button", { name: "Nouvel OT" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByRole("combobox", { name: "Machine" }), "PR");
    await user.click(await within(dialog).findByRole("option", { name: /PR-400/ }));
    await user.type(within(dialog).getByLabelText("Titre"), "Remplacer la courroie");
    await user.selectOptions(within(dialog).getByLabelText("Priorité"), "2");
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toMatchObject({
      asset: MACHINE_ID,
      title: "Remplacer la courroie",
      wo_type: woTypes[0].id,
      priority: 2,
    });
    await waitFor(() => expect(router.state.location.pathname).toBe("/work-orders/new"));
  });

  it("le technicien ne crée pas d'OT", async () => {
    server.use(
      http.get("*/api/v1/me/", () =>
        HttpResponse.json({
          ...meFixture,
          roles: [{ code: "technician", name: "Technicien", site_id: SITE_SFX }],
          permissions: { [SITE_SFX]: WORK_TECHNICIAN_PERMISSIONS },
        }),
      ),
    );
    renderWithRouter("/work-orders");
    await screen.findAllByRole("row");
    expect(screen.queryByRole("button", { name: "Nouvel OT" })).toBeNull();
  });
});

describe("anciennes vues des OT (bloc 5.1)", () => {
  it("convertit statut, type, priorité, équipe et retard en règles", async () => {
    const { legacyWorkOrderTree } = await import("./legacy-views");
    expect(
      legacyWorkOrderTree({ status: "s1", woType: "t1", priority: "2", team: "e1", overdue: true }),
    ).toEqual({
      op: "and",
      rules: [
        { field: "status", operator: "in", value: ["s1"] },
        { field: "wo_type", operator: "in", value: ["t1"] },
        { field: "priority", operator: "in", value: ["2"] },
        { field: "team", operator: "in", value: ["e1"] },
        { field: "overdue", operator: "is_true", value: null },
      ],
    });
    expect(legacyWorkOrderTree({ open: true })).toBeNull();
  });
});
