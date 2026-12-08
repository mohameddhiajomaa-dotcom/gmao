import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { healthFixture } from "@/features/health/fixtures";
import { MACHINE_ID, STATUS_IDS, workOrder, WO_ID, woTypes } from "./fixtures";

const transitions = [
  {
    to_status: STATUS_IDS.IN_PROGRESS,
    code: "IN_PROGRESS",
    label: "En cours",
    base_state: "IN_PROGRESS",
    color: "#0ea5e9",
    comment_required: false,
    missing: ["Consignation à faire : sectionneur Q1"],
  },
  {
    to_status: STATUS_IDS.CANCELLED,
    code: "CANCELLED",
    label: "Annulé",
    base_state: "CANCELLED",
    color: "#6b7280",
    comment_required: true,
    missing: [],
  },
];

const task = {
  id: "task-1",
  sequence: 1,
  description: "Pression du circuit",
  result_type: "MEASURE",
  unit: null,
  unit_code: "bar",
  expected_min: "180.0000",
  expected_max: "220.0000",
  result: "",
  measured_value: null,
  comment: "",
  done_by_name: null,
  done_at: null,
  is_out_of_range: false,
};

describe("fiche d'un OT", () => {
  let transitionsPosted: unknown[];
  let patches: unknown[];
  let taskPatches: unknown[];

  beforeEach(() => {
    tokenStore.set("token");
    transitionsPosted = [];
    patches = [];
    taskPatches = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-orders/:id/transitions/", () => HttpResponse.json(transitions)),
      http.post("*/api/v1/work-orders/:id/transition/", async ({ request }) => {
        transitionsPosted.push(await request.json());
        return HttpResponse.json(workOrder({ base_state: "CANCELLED" }));
      }),
      http.get("*/api/v1/work-orders/:id/status-history/", () =>
        HttpResponse.json([
          {
            id: 1,
            from_status_label: null,
            to_status_label: "Brouillon",
            to_base_state: "DRAFT",
            color: "#9ca3af",
            changed_by_name: "Nadia Ben Salah",
            changed_at: "2026-11-09T07:00:00Z",
            comment: "",
          },
          {
            id: 2,
            from_status_label: "Brouillon",
            to_status_label: "Approuvé",
            to_base_state: "APPROVED",
            color: "#3b82f6",
            changed_by_name: "Karim Trabelsi",
            changed_at: "2026-11-09T07:40:00Z",
            comment: "Joint commandé",
          },
        ]),
      ),
      http.get("*/api/v1/work-orders/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-orders/:id/schedule-changes/", () => HttpResponse.json([])),
      http.get("*/api/v1/work-orders/:id/tasks/", () => HttpResponse.json([task])),
      http.patch("*/api/v1/work-orders/:id/tasks/:taskId/", async ({ request }) => {
        const body = await request.json();
        taskPatches.push(body);
        return HttpResponse.json({
          ...task,
          result: "NOK",
          measured_value: "235.0000",
          is_out_of_range: true,
          done_by_name: "Nadia Ben Salah",
          done_at: "2026-11-09T09:00:00Z",
        });
      }),
      http.patch("*/api/v1/work-orders/:id/", async ({ request }) => {
        patches.push(await request.json());
        return HttpResponse.json(
          {
            type: "conflict",
            code: "stale_version",
            detail: "Cette fiche a été modifiée entre-temps.",
            errors: {},
          },
          { status: 409 },
        );
      }),
      http.get("*/api/v1/work-orders/:id/", () => HttpResponse.json(workOrder())),
      http.get("*/api/v1/work-orders/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/lookups/", () => HttpResponse.json(page(woTypes))),
      http.get("*/api/v1/teams/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/employees/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/comments/", () => HttpResponse.json(page([]))),
    );
  });

  it("montre la frise des états et une transition bloquée avec ses conditions", async () => {
    renderWithRouter(`/work-orders/${WO_ID}`);
    const steps = await screen.findByRole("list", { name: "États de l'OT" });
    expect(within(steps).getByText("Approuvé")).toHaveAttribute("aria-current", "step");
    const start = await screen.findByRole("button", { name: "Démarrer" });
    expect(start).toBeDisabled();
    expect(screen.getByText(/Consignation à faire : sectionneur Q1/)).toBeInTheDocument();
  });

  it("montre la santé de la machine à côté de la machine (refonte 1)", async () => {
    server.use(
      http.get("*/api/v1/assets/:id/health/", () =>
        HttpResponse.json(healthFixture({ score: 39, band: "CRITICAL" })),
      ),
    );
    renderWithRouter(`/work-orders/${WO_ID}`);
    const chip = await screen.findByRole("link", { name: /Santé de la machine/ });
    expect(chip).toHaveAttribute("href", `/assets/${MACHINE_ID}?tab=health`);
    expect(chip.querySelector("[data-band]")).toHaveAttribute("data-band", "CRITICAL");
    expect(chip).toHaveTextContent("39");
  });

  it("affiche le centre de coût repris de la machine (bloc 3.3)", async () => {
    server.use(
      http.get("*/api/v1/work-orders/:id/", () =>
        HttpResponse.json(workOrder({ cost_center: "cc", cost_center_code: "CC-PROD" })),
      ),
    );
    renderWithRouter(`/work-orders/${WO_ID}`);
    expect(await screen.findByText(/Centre de coût CC-PROD/)).toBeInTheDocument();
  });

  it("annule l'OT avec un commentaire", async () => {
    const { user } = renderWithRouter(`/work-orders/${WO_ID}`);
    await user.click(await screen.findByRole("button", { name: "Annuler l'OT" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Confirmer" }));
    expect(await within(dialog).findByText("Un commentaire est obligatoire.")).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText("Commentaire"), "Doublon de OT-2026-00141");
    await user.click(within(dialog).getByRole("button", { name: "Confirmer" }));
    await waitFor(() =>
      expect(transitionsPosted).toEqual([
        { to_status: STATUS_IDS.CANCELLED, comment: "Doublon de OT-2026-00141" },
      ]),
    );
  });

  it("l'onglet Général envoie la version et signale une modification concurrente", async () => {
    const { user } = renderWithRouter(`/work-orders/${WO_ID}`);
    const title = await screen.findByLabelText("Titre");
    await user.clear(title);
    await user.type(title, "Fuite d'huile vérin coussin (bis)");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(patches).toHaveLength(1));
    expect(patches[0]).toMatchObject({ version: 3, title: "Fuite d'huile vérin coussin (bis)" });
    expect(await screen.findByText(/modifié entre-temps/)).toBeInTheDocument();
  });

  it("saisit une mesure hors tolérance : NOK", async () => {
    server.use(
      http.get("*/api/v1/work-orders/:id/", () =>
        HttpResponse.json(workOrder({ base_state: "IN_PROGRESS", tasks_total: 1 })),
      ),
    );
    const { user } = renderWithRouter(`/work-orders/${WO_ID}`);
    await user.click(await screen.findByRole("tab", { name: /Tâches/ }));
    const value = await screen.findByLabelText("Valeur mesurée : Pression du circuit");
    await user.type(value, "235");
    await user.click(screen.getByRole("button", { name: "Enregistrer la mesure" }));
    await waitFor(() => expect(taskPatches).toEqual([{ measured_value: "235" }]));
    expect(await screen.findByText("NOK")).toBeInTheDocument();
  });

  it("un technicien non affecté voit la checklist sans saisie", async () => {
    server.use(
      http.get("*/api/v1/work-orders/:id/", () =>
        HttpResponse.json(
          workOrder({
            base_state: "IN_PROGRESS",
            can_change: false,
            can_execute: false,
            can_assign: false,
          }),
        ),
      ),
      http.get("*/api/v1/work-orders/:id/transitions/", () => HttpResponse.json([])),
    );
    const { user } = renderWithRouter(`/work-orders/${WO_ID}`);
    await user.click(await screen.findByRole("tab", { name: /Tâches/ }));
    expect(await screen.findByText("Pression du circuit")).toBeInTheDocument();
    expect(screen.queryByLabelText("Valeur mesurée : Pression du circuit")).toBeNull();
    expect(screen.queryByRole("button", { name: "Ajouter la tâche" })).toBeNull();
  });

  it("l'historique liste les changements de statut et leur commentaire", async () => {
    const { user } = renderWithRouter(`/work-orders/${WO_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Historique" }));
    expect(await screen.findByText("Joint commandé")).toBeInTheDocument();
    expect(screen.getByText(/Brouillon → Approuvé/)).toBeInTheDocument();
  });

  it("l'historique liste les déplacements du planning confirmés (bloc 6.2)", async () => {
    server.use(
      http.get("*/api/v1/work-orders/:id/schedule-changes/", () =>
        HttpResponse.json([
          {
            id: 1,
            changed_at: "2026-11-20T09:00:00Z",
            changed_by_name: "Nadia Ben Salah",
            from_employee_name: "Amine Mansour",
            to_employee_name: "Bilel Haddad",
            from_team_name: "Mécanique",
            to_team_name: "Électricité",
            from_start: "2026-11-24T07:00:00Z",
            to_start: "2026-12-03T07:00:00Z",
            due_date: "2026-11-24",
            out_of_week: true,
            team_changed: true,
            reason: "Machine indisponible",
          },
        ]),
      ),
    );
    const { user } = renderWithRouter(`/work-orders/${WO_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Historique" }));
    expect(await screen.findByText("Déplacements dans le planning")).toBeInTheDocument();
    expect(screen.getByText("Motif : Machine indisponible")).toBeInTheDocument();
    expect(screen.getByText(/Équipe Mécanique → Électricité/)).toBeInTheDocument();
    expect(screen.getByText(/Hors semaine d'échéance/)).toBeInTheDocument();
  });
});
