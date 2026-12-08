import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const MEC = "0193a1b2-0000-7000-8000-000000000c01";
const CHIEF = "0193a1b2-0000-7000-8000-000000000c02";

const team = {
  id: "0193a1b2-0000-7000-8000-000000000c11",
  site: SITE_SFX,
  site_code: "SFX",
  code: "EQ-MEC",
  name: "Équipe mécanique",
  specialty: MEC,
  specialty_name: "Mécanique",
  leader: CHIEF,
  leader_name: "Sami Gharbi",
  member_count: 6,
};

describe("équipes", () => {
  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(SITE_SFX);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/teams/", () => HttpResponse.json(page([team]))),
      http.get("*/api/v1/trades/", () =>
        HttpResponse.json(page([{ id: MEC, code: "MEC", name: "Mécanique" }])),
      ),
      http.get("*/api/v1/employees/", () =>
        HttpResponse.json(
          page([
            {
              id: CHIEF,
              employee_number: "M0010",
              full_name: "Sami Gharbi",
              site: SITE_SFX,
              status: "ACTIVE",
            },
          ]),
        ),
      ),
    );
  });

  it("liste les équipes du site avec leur chef et leur effectif", async () => {
    renderWithRouter("/teams");
    const row = (await screen.findByText("Équipe mécanique")).closest("tr")!;
    expect(within(row).getByText("Sami Gharbi")).toBeInTheDocument();
    expect(within(row).getByText("Mécanique")).toBeInTheDocument();
    expect(within(row).getByText("6")).toBeInTheDocument();
  });

  it("crée une équipe avec sa spécialité et son chef", async () => {
    const calls: unknown[] = [];
    server.use(
      http.post("*/api/v1/teams/", async ({ request }) => {
        calls.push(await request.json());
        return HttpResponse.json(team, { status: 201 });
      }),
    );
    const { user } = renderWithRouter("/teams");
    await user.click(await screen.findByRole("button", { name: "Nouvelle équipe" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "EQ-ELA");
    await user.type(within(dialog).getByLabelText("Nom"), "Électricité-automatisme");
    await user.selectOptions(within(dialog).getByLabelText("Spécialité"), MEC);
    await user.selectOptions(within(dialog).getByLabelText("Chef d'équipe"), CHIEF);
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toEqual({
      site: SITE_SFX,
      code: "EQ-ELA",
      name: "Électricité-automatisme",
      specialty: MEC,
      leader: CHIEF,
    });
  });

  it("ne propose pas la création à qui lit seulement les équipes", async () => {
    const reader = {
      ...technicianFixture,
      permissions: {
        [SITE_SFX]: [...(technicianFixture.permissions[SITE_SFX] ?? []), "people.view_team"],
      },
    };
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(reader)));
    renderWithRouter("/teams");
    await screen.findByRole("heading", { name: "Équipes" });
    expect(screen.queryByRole("button", { name: "Nouvelle équipe" })).toBeNull();
  });
});
