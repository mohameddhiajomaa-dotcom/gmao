import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const TRAINING = "0193a1b2-0000-7000-8000-000000000f01";
const PARTICIPATION = "0193a1b2-0000-7000-8000-000000000f02";
const PERSON = "0193a1b2-0000-7000-8000-000000000f03";
const SKILL = "0193a1b2-0000-7000-8000-000000000f04";

const training = {
  id: TRAINING,
  site: SITE_SFX,
  site_code: "SFX",
  title: "Hydraulique industrielle",
  provider: null,
  provider_name: "CFP Sfax",
  provider_label: "CFP Sfax",
  plan_year: 2026,
  starts_on: "2026-03-02",
  ends_on: null,
  duration_hours: "14.00",
  cost: "1200.000",
  status: "DONE",
  skill: SKILL,
  skill_name: "Hydraulique",
  target_level: 3,
  certification_type: null,
  certification_type_code: null,
  notes: "",
  participant_count: 1,
};

const participation = {
  id: PARTICIPATION,
  training: TRAINING,
  training_title: "Hydraulique industrielle",
  training_starts_on: "2026-03-02",
  training_status: "DONE",
  training_duration_hours: "14.00",
  provider_label: "CFP Sfax",
  employee: PERSON,
  employee_name: "Amine Mansour",
  employee_number: "M0006",
  result: "PENDING",
  evaluation: null,
  comment: "",
  validated_by_name: null,
  validated_at: null,
  applied: "",
};

describe("formations (lot 24.1)", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/training-plan/", () =>
        HttpResponse.json({
          year: 2026,
          budget: "8000.000",
          committed: "1200.000",
          remaining: "6800.000",
          needs: [
            {
              employee: PERSON,
              employee_name: "Amine Mansour",
              employee_number: "M0006",
              skill: SKILL,
              skill_name: "Hydraulique",
              level: 1,
              target: 3,
              covered: false,
            },
          ],
          trainings: [training],
        }),
      ),
      http.get("*/api/v1/trainings/", () => HttpResponse.json(page([training]))),
      http.get("*/api/v1/trainings/:id/participants/", () => HttpResponse.json([participation])),
      http.get("*/api/v1/employees/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/skills/", () => HttpResponse.json(page([]))),
    );
  });

  it("montre les besoins issus des écarts et le budget du plan", async () => {
    renderWithRouter("/trainings");
    const needs = await screen.findByRole("table", { name: "Besoins de formation" });
    const row = within(needs).getByRole("row", { name: /Amine Mansour/ });
    expect(row).toHaveTextContent("Hydraulique");
    expect(row).toHaveTextContent("1 / 3");
    expect(row).toHaveTextContent("À planifier");
    expect(screen.getByRole("heading", { name: /Besoins : 1 \(1 à planifier\)/ })).toBeVisible();
    expect(screen.getByLabelText("Budget")).toHaveTextContent("Reste");
  });

  it("valide une participation réussie (règle 20)", async () => {
    const posted: unknown[] = [];
    server.use(
      http.post("*/api/v1/trainings/:id/participants/:pid/validate/", async ({ request }) => {
        posted.push(await request.json());
        return HttpResponse.json({
          ...participation,
          result: "PASSED",
          applied: "Hydraulique 1 → 3",
        });
      }),
    );
    const { user } = renderWithRouter("/trainings");
    await user.click(await screen.findByRole("tab", { name: "Formations" }));
    await user.click(await screen.findByRole("button", { name: "Hydraulique industrielle" }));
    const dialog = await screen.findByRole("dialog");
    const amine = await within(dialog).findByRole("row", { name: "Amine Mansour" });
    await user.click(within(amine).getByRole("button", { name: "Valider" }));
    expect(within(dialog).getByText(/Règle 20/)).toBeVisible();
    await user.selectOptions(within(dialog).getByLabelText("Évaluation de la formation"), "4");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer la validation" }));
    await waitFor(() => expect(posted).toEqual([{ result: "PASSED", evaluation: 4, comment: "" }]));
  });
});
