import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { useState } from "react";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { server } from "@/test/server";
import { useAssign } from "./useAssign";

const ASSIGNMENT = "0193a1b2-0000-7000-8000-000000000c01";
const AMINE = "0193a1b2-0000-7000-8000-000000000c02";

const outOfWeek = {
  due_date: "2026-11-24",
  week_start: "2026-11-23",
  week_end: "2026-11-29",
  week_number: 48,
  placed_on: "2026-12-03",
  gap_days: 9,
};
const teamChange = {
  from_team: "0193a1b2-0000-7000-8000-000000000c03",
  from_team_name: "Mécanique",
  to_team: "0193a1b2-0000-7000-8000-000000000c04",
  to_team_name: "Électricité",
  from_employee_name: "Ali Ben Salah",
  to_employee_name: "Sami Trabelsi",
};
const load = { day: "2026-12-03", before: "6.00", after: "8.00", capacity: "8.00" };
const result = {
  assignment: {
    id: ASSIGNMENT,
    work_order: "0193a1b2-0000-7000-8000-000000000c05",
    code: "OT-2026-0412",
    title: "Graissage presse P3",
    employee: AMINE,
    start: "2026-12-03T07:00:00Z",
    end: "2026-12-03T09:00:00Z",
    hours: "2.00",
    priority: 3,
    base_state: "PLANNED",
    trade_code: "MEC",
    check_result: "OK",
    to_reassign: false,
    editable: true,
  },
  warnings: [],
};

function Harness() {
  const { assign, dialog } = useAssign(true);
  const [outcome, setOutcome] = useState("");
  return (
    <>
      <button
        onClick={async () =>
          setOutcome(
            String(
              await assign({
                assignment: ASSIGNMENT,
                employee: AMINE,
                start: "2026-12-03T07:00:00Z",
                end: "2026-12-03T09:00:00Z",
                label: "OT-2026-0412 · Graissage presse P3",
              }),
            ),
          )
        }
      >
        move
      </button>
      <output>{outcome}</output>
      {dialog}
    </>
  );
}

function renderHarness() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <Harness />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

function confirmRoute(confirmation: object, bodies: unknown[]) {
  server.use(
    http.patch("*/api/v1/planning/assignments/:id/", async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      bodies.push(body);
      if (body.confirm_reason === undefined || body.confirm_reason === null)
        return HttpResponse.json(
          { detail: "Confirmation requise.", confirmation },
          { status: 409 },
        );
      return HttpResponse.json(result);
    }),
  );
}

describe("Fiche de confirmation du déplacement (bloc 6.2)", () => {
  beforeEach(() => tokenStore.set("token"));

  it("montre la semaine d'échéance, l'équipe et la charge", async () => {
    const bodies: unknown[] = [];
    confirmRoute(
      {
        out_of_week: outOfWeek,
        team_change: teamChange,
        load,
        reason_required: true,
        can_confirm: true,
      },
      bodies,
    );
    const user = renderHarness();
    await user.click(screen.getByText("move"));
    const dialog = await screen.findByRole("dialog", { name: "Confirmer le déplacement" });
    expect(dialog).toHaveTextContent("OT-2026-0412 · Graissage presse P3");
    expect(dialog).toHaveTextContent("Hors de la semaine d'échéance");
    expect(dialog).toHaveTextContent("Échéance : mar. 24/11 (sem. 48)");
    expect(dialog).toHaveTextContent("+9 jours");
    expect(dialog).toHaveTextContent("l'ancrage reste le 24/11");
    expect(dialog).toHaveTextContent("Changement d'équipe");
    expect(dialog).toHaveTextContent("Mécanique → Électricité");
    expect(dialog).toHaveTextContent("Ali Ben Salah → Sami Trabelsi");
    expect(dialog).toHaveTextContent("6 h / 8 h → 8 h / 8 h");
  });

  it("exige un motif hors semaine puis renvoie la demande confirmée", async () => {
    const bodies: Record<string, unknown>[] = [];
    confirmRoute(
      { out_of_week: outOfWeek, team_change: null, load, reason_required: true, can_confirm: true },
      bodies,
    );
    const user = renderHarness();
    await user.click(screen.getByText("move"));
    await screen.findByRole("dialog");
    const confirm = screen.getByRole("button", { name: "Confirmer" });
    expect(confirm).toBeDisabled();
    await user.type(screen.getByLabelText("Motif *"), "Machine indisponible");
    await user.click(confirm);
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("true"));
    expect(bodies.at(-1)?.confirm_reason).toBe("Machine indisponible");
    expect(bodies.at(-1)?.label).toBeUndefined();
  });

  it("changement d'équipe seul : motif facultatif", async () => {
    const bodies: Record<string, unknown>[] = [];
    confirmRoute(
      {
        out_of_week: null,
        team_change: teamChange,
        load,
        reason_required: false,
        can_confirm: true,
      },
      bodies,
    );
    const user = renderHarness();
    await user.click(screen.getByText("move"));
    await screen.findByRole("dialog");
    expect(screen.getByLabelText("Motif (facultatif)")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Confirmer" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("true"));
    expect(bodies.at(-1)?.confirm_reason).toBe("");
  });

  it("un chef d'équipe est prévenu qu'il faut le planificateur", async () => {
    const bodies: unknown[] = [];
    confirmRoute(
      {
        out_of_week: outOfWeek,
        team_change: null,
        load,
        reason_required: true,
        can_confirm: false,
      },
      bodies,
    );
    const user = renderHarness();
    await user.click(screen.getByText("move"));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("à faire confirmer par le planificateur");
    expect(screen.getByRole("button", { name: "Confirmer" })).toBeDisabled();
  });

  it("annuler : rien n'est enregistré", async () => {
    const bodies: unknown[] = [];
    confirmRoute(
      { out_of_week: outOfWeek, team_change: null, load, reason_required: true, can_confirm: true },
      bodies,
    );
    const user = renderHarness();
    await user.click(screen.getByText("move"));
    await screen.findByRole("dialog");
    await user.click(screen.getByRole("button", { name: "Annuler" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("false"));
    expect(bodies).toHaveLength(1);
  });
});
