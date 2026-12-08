import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import "@/lib/i18n";
import { tokenStore } from "@/lib/auth/token-store";
import { page } from "@/test/fixtures";
import { server } from "@/test/server";
import { CustomWidgetCard } from "./CustomWidgetCard";
import { WidgetEditor } from "./WidgetEditor";

const ID = "0193a1b2-0000-7000-8000-00000000e001";
const breakdown = {
  total: 5,
  values: [
    { key: "a", label: "Mécanique", value: 3 },
    { key: "", label: "(vide)", value: 2 },
  ],
  series: [],
  items: [],
};
const widget = {
  id: ID,
  name: "OT par équipe",
  resource: "work_orders",
  where: { op: "and", rules: [] },
  display: "BREAKDOWN",
  group_by: "team",
  date_field: "",
  months: 12,
  measure: "COUNT",
  measure_field: "",
  is_shared: false,
  on_home: true,
  on_indicators: true,
  owner_name: "Moi",
  is_owner: true,
};

function wrap(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}>{node}</QueryClientProvider>);
}

describe("widgets sur mesure (bloc 4.1)", () => {
  let created: Record<string, unknown>[];
  let deleted: string[];

  beforeEach(() => {
    tokenStore.set("token");
    created = [];
    deleted = [];
    server.use(
      http.get("*/api/v1/saved-views/", () => HttpResponse.json(page([]))),
      http.post("*/api/v1/custom-widgets/preview/", () => HttpResponse.json(breakdown)),
      http.post("*/api/v1/custom-widgets/", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        created.push(body);
        return HttpResponse.json({ ...widget, ...body }, { status: 201 });
      }),
      http.get("*/api/v1/custom-widgets/:id/", () => HttpResponse.json(widget)),
      http.get("*/api/v1/custom-widgets/:id/data/", () => HttpResponse.json(breakdown)),
      http.delete("*/api/v1/custom-widgets/:id/", ({ params }) => {
        deleted.push(String(params.id));
        return new HttpResponse(null, { status: 204 });
      }),
    );
  });

  it("l'éditeur montre l'aperçu en direct puis enregistre la définition", async () => {
    const onClose = vi.fn();
    wrap(<WidgetEditor onClose={onClose} />);
    const user = userEvent.setup();
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Nom"), "OT par équipe");
    await user.click(within(dialog).getByRole("button", { name: /Répartition/ }));
    expect(within(dialog).getByText(/Choisissez les champs/)).toBeInTheDocument();
    await user.selectOptions(await within(dialog).findByLabelText("Regrouper par"), "team");
    const preview = within(dialog).getByRole("region", { name: "Aperçu" });
    expect(await within(preview).findByText("Mécanique")).toBeInTheDocument();
    expect(within(preview).getByText("(vide)")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toMatchObject({
      name: "OT par équipe",
      resource: "work_orders",
      display: "BREAKDOWN",
      group_by: "team",
      measure: "COUNT",
      on_home: true,
    });
    expect(onClose).toHaveBeenCalled();
  });

  it("la carte affiche les barres ; l'auteur la supprime", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    wrap(<CustomWidgetCard id={ID} title="OT par équipe" />);
    const user = userEvent.setup();
    const card = await screen.findByRole("region", { name: /OT par équipe/ });
    expect(await within(card).findByText("Mécanique")).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "Actions · OT par équipe" }));
    await user.click(await screen.findByRole("menuitem", { name: "Supprimer" }));
    await waitFor(() => expect(deleted).toEqual([ID]));
    confirm.mockRestore();
  });
});
