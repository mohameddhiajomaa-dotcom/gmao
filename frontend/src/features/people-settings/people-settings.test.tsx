import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const DT = "0193a1b2-0000-7000-8000-000000000b01";
const MAINT = "0193a1b2-0000-7000-8000-000000000b02";

function department(id: string, code: string, name: string, parent: string | null) {
  return {
    id,
    site: null,
    site_code: null,
    parent,
    code,
    name,
    head: null,
    head_name: parent ? null : "Karim Trabelsi",
    employee_count: parent ? 12 : 1,
  };
}

const departments = [
  department(DT, "DT", "Direction technique", null),
  department(MAINT, "MAINT", "Service maintenance", DT),
];

function capture(path: string, reply: object) {
  const calls: unknown[] = [];
  server.use(
    http.post(`*/api/v1/${path}`, async ({ request }) => {
      calls.push(await request.json());
      return HttpResponse.json(reply, { status: 201 });
    }),
  );
  return calls;
}

describe("organisation du personnel", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/departments/", () => HttpResponse.json(page(departments))),
      http.get("*/api/v1/job-titles/", () =>
        HttpResponse.json(
          page([{ id: "j1", code: "TECH", name: "Technicien", default_category: "TECHNICIAN" }]),
        ),
      ),
      http.get("*/api/v1/trades/", () =>
        HttpResponse.json(page([{ id: "t1", code: "MEC", name: "Mécanique" }])),
      ),
      http.get("*/api/v1/employees/", () => HttpResponse.json(page([]))),
    );
  });

  it("affiche les services en arbre avec leur effectif", async () => {
    renderWithRouter("/administration/people-settings");
    const row = (await screen.findByText("MAINT · Service maintenance")).closest("li")!;
    expect(within(row).getByText(/12 personnes/)).toBeInTheDocument();
    expect(screen.getByText("DT · Direction technique")).toBeInTheDocument();
  });

  it("crée un sous-service sous le service maintenance", async () => {
    const calls = capture("departments/", department("n", "MAINT-SFX", "Maintenance Sfax", MAINT));
    const { user } = renderWithRouter("/administration/people-settings");
    await user.click(await screen.findByRole("button", { name: "Nouveau service" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "MAINT-SFX");
    await user.type(within(dialog).getByLabelText("Nom"), "Maintenance Sfax");
    await user.selectOptions(within(dialog).getByLabelText("Service parent"), MAINT);
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toMatchObject({ code: "MAINT-SFX", name: "Maintenance Sfax", parent: MAINT });
  });

  it("crée une fonction avec sa catégorie et un métier", async () => {
    const titles = capture("job-titles/", {
      id: "j2",
      code: "CHEF",
      name: "Chef d'équipe",
      default_category: "SUPERVISOR",
    });
    const trades = capture("trades/", { id: "t2", code: "UTI", name: "Utilités" });
    const { user } = renderWithRouter("/administration/people-settings");
    await user.click(await screen.findByRole("tab", { name: "Fonctions" }));
    await user.click(await screen.findByRole("button", { name: "Nouvelle fonction" }));
    let dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "CHEF");
    await user.type(within(dialog).getByLabelText("Nom"), "Chef d'équipe");
    await user.selectOptions(within(dialog).getByLabelText("Catégorie par défaut"), "SUPERVISOR");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(titles).toHaveLength(1));
    expect(titles[0]).toEqual({
      code: "CHEF",
      name: "Chef d'équipe",
      default_category: "SUPERVISOR",
    });

    await user.click(screen.getByRole("tab", { name: "Métiers" }));
    await user.click(await screen.findByRole("button", { name: "Nouveau métier" }));
    dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "UTI");
    await user.type(within(dialog).getByLabelText("Nom"), "Utilités");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(trades).toEqual([{ code: "UTI", name: "Utilités" }]));
  });

  it("affiche le refus de l'API à la suppression d'un service", async () => {
    server.use(
      http.delete("*/api/v1/departments/:id/", () =>
        HttpResponse.json(
          {
            type: "business_rule",
            code: "has_children",
            detail: "Supprimez d'abord les sous-services.",
            errors: {},
          },
          { status: 400 },
        ),
      ),
    );
    const { user } = renderWithRouter("/administration/people-settings");
    await user.click(await screen.findByRole("button", { name: "Supprimer Direction technique" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Supprimer" }));
    expect(await screen.findByText("Supprimez d'abord les sous-services.")).toBeInTheDocument();
  });

  it("n'apparaît pas dans le menu d'un technicien", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));
    renderWithRouter("/");
    await screen.findByRole("navigation");
    expect(screen.queryByRole("link", { name: "Organisation du personnel" })).toBeNull();
  });
});
