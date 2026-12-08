import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { OrgChartNode } from "./api";
import { CHIEF_ID, EXTERNAL_ID, TECH_ID } from "./fixtures";

const HEAD_ID = "0193a1b2-0000-7000-8000-000000000d09";
const DEPT_ID = "0193a1b2-0000-7000-8000-000000000d51";

function node(overrides: Partial<OrgChartNode>): OrgChartNode {
  return {
    id: "",
    full_name: "",
    job_title_name: "",
    team_name: "",
    site_code: "SFX",
    status: "ACTIVE",
    is_external: false,
    reports: [],
    ...overrides,
  };
}

const tree: OrgChartNode[] = [
  node({
    id: HEAD_ID,
    full_name: "Mouna Karray",
    job_title_name: "Responsable maintenance",
    reports: [
      node({
        id: CHIEF_ID,
        full_name: "Sami Gharbi",
        job_title_name: "Chef d'équipe",
        team_name: "Équipe mécanique",
        reports: [
          node({
            id: TECH_ID,
            full_name: "Amine Ben Ali",
            job_title_name: "Technicien de maintenance",
            team_name: "Équipe mécanique",
          }),
          node({
            id: EXTERNAL_ID,
            full_name: "Walid Sassi",
            job_title_name: "Technicien hydraulique",
            is_external: true,
            status: "INACTIVE",
          }),
        ],
      }),
    ],
  }),
];

describe("organigramme", () => {
  let queries: URLSearchParams[];

  beforeEach(() => {
    tokenStore.set("token");
    setCurrentSite(SITE_SFX);
    queries = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/org-chart/", ({ request }) => {
        queries.push(new URL(request.url).searchParams);
        return HttpResponse.json(tree);
      }),
      http.get("*/api/v1/departments/", () =>
        HttpResponse.json(page([{ id: DEPT_ID, code: "MAINT", name: "Maintenance" }])),
      ),
    );
  });

  it("affiche les trois niveaux, externe signalé et inactif marqué", async () => {
    renderWithRouter("/org-chart");
    expect(await screen.findByRole("link", { name: "Mouna Karray" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Sami Gharbi" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Amine Ben Ali" })).toBeInTheDocument();
    const external = screen.getByRole("link", { name: "Walid Sassi" }).closest("li")!;
    expect(within(external).getByText("Sous-traitant")).toBeInTheDocument();
    expect(within(external).getByText("Inactif")).toBeInTheDocument();
    expect(screen.getByText(/4 personnes/)).toBeInTheDocument();
    expect(queries[0].get("site")).toBe(SITE_SFX);
  });

  it("envoie le filtre de service et l'affichage des inactifs", async () => {
    const { user } = renderWithRouter("/org-chart");
    await screen.findByRole("link", { name: "Mouna Karray" });
    await user.selectOptions(screen.getByLabelText("Service"), DEPT_ID);
    await user.click(screen.getByLabelText("Afficher les inactifs"));
    await waitFor(() => {
      const last = queries[queries.length - 1];
      expect(last.get("department")).toBe(DEPT_ID);
      expect(last.get("include_inactive")).toBe("true");
    });
  });

  it("Personnel, Organigramme et Équipes sont des pages du module Personnel", async () => {
    renderWithRouter("/org-chart");
    const menu = await screen.findByRole("navigation", { name: "Navigation" });
    expect(within(menu).getByRole("button", { name: /^Personnel/ })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    expect(within(menu).getByRole("link", { name: "Organigramme" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(menu).getByRole("link", { name: "Personnel" })).toHaveAttribute(
      "href",
      "/employees",
    );
    expect(within(menu).getByRole("link", { name: "Équipes" })).toHaveAttribute("href", "/teams");
  });

  it("chaque carte mène à la fiche", async () => {
    renderWithRouter("/org-chart");
    expect(await screen.findByRole("link", { name: "Amine Ben Ali" })).toHaveAttribute(
      "href",
      `/employees/${TECH_ID}`,
    );
  });

  it("replier un niveau masque ses subordonnés", async () => {
    const { user } = renderWithRouter("/org-chart");
    await screen.findByRole("link", { name: "Amine Ben Ali" });
    const toggle = screen.getByRole("button", { name: "Replier Sami Gharbi" });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    await user.click(toggle);
    expect(screen.queryByRole("link", { name: "Amine Ben Ali" })).toBeNull();
    expect(screen.getByRole("link", { name: "Sami Gharbi" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Déplier Sami Gharbi" }));
    expect(screen.getByRole("link", { name: "Amine Ben Ali" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Tout replier" }));
    expect(screen.queryByRole("link", { name: "Sami Gharbi" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Tout déplier" }));
    expect(screen.getByRole("link", { name: "Amine Ben Ali" })).toBeInTheDocument();
  });
});
