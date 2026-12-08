import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { useState } from "react";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { EmployeePicker, type EmployeeOption } from "./EmployeePicker";
import {
  CHIEF_ID,
  COMPANY_ID,
  ELE_ID,
  employee,
  external,
  MEC_ID,
  TEAM_ID,
  TECH_ID,
  TECH_TITLE_ID,
} from "./fixtures";

const chief = employee({
  id: CHIEF_ID,
  employee_number: "M0010",
  first_name: "Sami",
  last_name: "Gharbi",
  full_name: "Sami Gharbi",
});

describe("liste du personnel", () => {
  let queries: URLSearchParams[];

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(null);
    queries = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/employees/me/", () => new HttpResponse(null, { status: 404 })),
      http.get("*/api/v1/employees/:id/", () => HttpResponse.json(employee())),
      http.get("*/api/v1/employees/", ({ request }) => {
        const params = new URL(request.url).searchParams;
        queries.push(params);
        const found = params.get("search") ? [chief] : [employee(), external];
        return HttpResponse.json(page(found));
      }),
      http.get("*/api/v1/teams/", () =>
        HttpResponse.json(
          page([{ id: TEAM_ID, code: "EQ-MEC", name: "Équipe mécanique", site: SITE_SFX }]),
        ),
      ),
      http.get("*/api/v1/departments/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/job-titles/", () =>
        HttpResponse.json(
          page([
            {
              id: TECH_TITLE_ID,
              code: "TECH",
              name: "Technicien de maintenance",
              default_category: "TECHNICIAN",
            },
          ]),
        ),
      ),
      http.get("*/api/v1/trades/", () =>
        HttpResponse.json(
          page([
            { id: MEC_ID, code: "MEC", name: "Mécanique" },
            { id: ELE_ID, code: "ELE", name: "Électricité" },
          ]),
        ),
      ),
      http.get("*/api/v1/companies/", () =>
        HttpResponse.json(
          page([{ id: COMPANY_ID, code: "TI-00009", name: "Hydraulique Sfax Services" }]),
        ),
      ),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
    );
  });

  it("liste le personnel avec son statut et la société d'un sous-traitant", async () => {
    renderWithRouter("/employees");
    const row = (await screen.findByRole("link", { name: "Amine Ben Ali" })).closest("tr")!;
    expect(within(row).getByText("Actif")).toBeInTheDocument();
    expect(within(row).getByText("Équipe mécanique")).toBeInTheDocument();
    const other = screen.getByRole("link", { name: "Walid Sassi" }).closest("tr")!;
    expect(within(other).getByText("Inactif")).toBeInTheDocument();
    expect(
      within(other).getByText("Sous-traitant · Hydraulique Sfax Services"),
    ).toBeInTheDocument();
  });

  it("envoie les filtres : actifs par défaut, équipe, contrat, externes", async () => {
    const { user } = renderWithRouter("/employees");
    await screen.findByRole("link", { name: "Amine Ben Ali" });
    expect(queries[0].get("status")).toBe("ACTIVE");
    await user.selectOptions(screen.getByLabelText("Équipe"), TEAM_ID);
    await user.selectOptions(screen.getByLabelText("Contrat"), "SUBCONTRACTOR");
    await user.selectOptions(screen.getByLabelText("Internes / externes"), "true");
    await waitFor(() => {
      const last = queries.at(-1)!;
      expect(last.get("team")).toBe(TEAM_ID);
      expect(last.get("contract_type")).toBe("SUBCONTRACTOR");
      expect(last.get("external")).toBe("true");
    });
  });

  it("crée une fiche avec ses métiers et ouvre la fiche", async () => {
    const created: Record<string, unknown>[] = [];
    server.use(
      http.post("*/api/v1/employees/", async ({ request }) => {
        created.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json(employee(), { status: 201 });
      }),
    );
    const { user, router } = renderWithRouter("/employees");
    await user.click(await screen.findByRole("button", { name: "Nouvelle fiche" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("Site"), SITE_SFX);
    await user.type(within(dialog).getByLabelText("Matricule"), "M0100");
    await user.type(within(dialog).getByLabelText("Nom"), "Chaabane");
    await user.type(within(dialog).getByLabelText("Prénom"), "Ines");
    await user.selectOptions(within(dialog).getByLabelText("Fonction"), TECH_TITLE_ID);
    expect(within(dialog).queryByLabelText("Société (sous-traitant)")).toBeNull();
    await user.selectOptions(within(dialog).getByLabelText("Contrat"), "SUBCONTRACTOR");
    expect(within(dialog).getByLabelText("Société (sous-traitant)")).toBeInTheDocument();
    await user.selectOptions(within(dialog).getByLabelText("Contrat"), "PERMANENT");
    await user.click(within(dialog).getByLabelText("Mécanique"));
    await user.click(within(dialog).getByLabelText("Électricité"));
    await user.selectOptions(within(dialog).getByLabelText("Métier principal"), ELE_ID);
    await user.type(within(dialog).getByLabelText("Responsable hiérarchique"), "gharbi");
    await user.click(await within(dialog).findByRole("option", { name: /Sami Gharbi/ }));
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toMatchObject({
      site: SITE_SFX,
      employee_number: "M0100",
      last_name: "Chaabane",
      first_name: "Ines",
      job_title: TECH_TITLE_ID,
      contract_type: "PERMANENT",
      employer_company: null,
      manager: CHIEF_ID,
      trade_ids: [MEC_ID, ELE_ID],
      primary_trade: ELE_ID,
    });
    await waitFor(() => expect(router.state.location.pathname).toBe(`/employees/${TECH_ID}`));
  });

  it("ne propose pas la création à un technicien", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter("/employees");
    await screen.findByRole("link", { name: "Amine Ben Ali" });
    expect(screen.queryByRole("button", { name: "Nouvelle fiche" })).toBeNull();
  });
});

function Harness() {
  const [value, setValue] = useState<EmployeeOption | null>(null);
  return (
    <>
      <EmployeePicker id="picker" label="Personne" value={value} onChange={setValue} />
      <p>{value ? `Choisi : ${value.employee_number}` : "Aucun"}</p>
    </>
  );
}

describe("EmployeePicker", () => {
  it("propose le personnel actif trouvé", async () => {
    tokenStore.set("token");
    const asked: URLSearchParams[] = [];
    server.use(
      http.get("*/api/v1/employees/", ({ request }) => {
        asked.push(new URL(request.url).searchParams);
        return HttpResponse.json(page([chief]));
      }),
    );
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={new QueryClient()}>
        <Harness />
      </QueryClientProvider>,
    );
    await user.type(screen.getByLabelText("Personne"), "gharbi");
    await user.click(await screen.findByRole("option", { name: /Sami Gharbi/ }));
    expect(screen.getByText("Choisi : M0010")).toBeInTheDocument();
    expect(asked.at(-1)?.get("status")).toBe("ACTIVE");
  });
});
