import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { useState } from "react";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { page } from "@/test/fixtures";
import { server } from "@/test/server";
import { FilterBar } from "./FilterBar";
import { EMPTY_TREE, type ConditionTree, type FieldSource } from "./types";
import { encodeTree, useUrlFilter } from "./url";

const TEAM_MEC = "0193a1b2-0000-7000-8000-00000000f001";
const TEAM_ELE = "0193a1b2-0000-7000-8000-00000000f002";
const PRESS = "0193a1b2-0000-7000-8000-00000000f003";

const source: FieldSource = {
  fields: [
    {
      key: "team",
      label: "Équipe",
      group: "OT",
      type: "ref",
      operators: ["in", "not_in", "empty", "not_empty"],
      hasOptions: true,
    },
    {
      key: "priority",
      label: "Priorité",
      group: "OT",
      type: "choice",
      operators: ["in", "not_in", "empty", "not_empty"],
      choices: [1, 2, 3].map((n) => ({ value: String(n), label: `P${n}` })),
    },
    {
      key: "overdue",
      label: "En retard",
      group: "OT",
      type: "bool",
      operators: ["is_true", "is_false"],
    },
    {
      key: "hours",
      label: "Heures estimées",
      group: "OT",
      type: "number",
      operators: ["eq", "ne", "lt", "lte", "gt", "gte", "between", "empty", "not_empty"],
    },
    {
      key: "due",
      label: "Échéance",
      group: "OT",
      type: "datetime",
      operators: [
        "on",
        "before",
        "after",
        "between",
        "past",
        "next_days",
        "last_days",
        "empty",
        "not_empty",
      ],
    },
    {
      key: "asset",
      label: "Machine",
      group: "Machine",
      type: "tree",
      operators: ["in_tree", "not_in_tree"],
      hasOptions: true,
    },
  ],
  loadOptions: async (field) =>
    field === "team"
      ? [
          { id: TEAM_MEC, label: "Mécanique" },
          { id: TEAM_ELE, label: "Électricité" },
        ]
      : [{ id: PRESS, label: "P3 — Presse 250 t" }],
  resolveLabels: async () => [],
  suggest: async (text) =>
    text.toLowerCase().startsWith("p3")
      ? [{ field: "asset", field_label: "Machine", value: PRESS, label: "P3 — Presse 250 t" }]
      : [],
};

let views: Record<string, unknown>[];
let posted: Record<string, unknown>[];

function Harness({ initial = EMPTY_TREE }: { initial?: ConditionTree }) {
  const [tree, setTree] = useState<ConditionTree>(initial);
  return (
    <>
      <FilterBar
        resource="work_orders"
        source={source}
        tree={tree}
        onChange={setTree}
        quickFields={["team", "priority"]}
        presets={[
          {
            id: "p1",
            label: "Urgences P1",
            tree: { op: "and", rules: [{ field: "priority", operator: "in", value: ["1"] }] },
          },
        ]}
        preview={() => 9}
        count="27 OT"
      />
      <pre data-testid="tree">{JSON.stringify(tree)}</pre>
    </>
  );
}

function UrlHarness() {
  const { tree } = useUrlFilter();
  return <pre data-testid="url-tree">{JSON.stringify(tree)}</pre>;
}

function renderIt(node = <Harness />) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(<QueryClientProvider client={client}>{node}</QueryClientProvider>);
  return userEvent.setup();
}

const treeShown = () => JSON.parse(screen.getByTestId("tree").textContent ?? "{}");

describe("barre de filtres et filtre personnalisé (bloc 6.3)", () => {
  beforeEach(() => {
    tokenStore.set("token");
    views = [];
    posted = [];
    server.use(
      http.get("*/api/v1/saved-views/", () => HttpResponse.json(page(views))),
      http.post("*/api/v1/saved-views/", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        posted.push(body);
        const view = {
          id: "0193a1b2-0000-7000-8000-00000000f0aa",
          ...body,
          columns: [],
          ordering: "",
          owner: { id: "u", full_name: "Moi" },
          is_owner: true,
        };
        views = [view];
        return HttpResponse.json(view, { status: 201 });
      }),
    );
  });

  it("construit ET + groupe OU et l'applique", async () => {
    const user = renderIt();
    await user.click(screen.getByRole("button", { name: "+ Filtre personnalisé" }));
    const dialog = await screen.findByRole("dialog", { name: "Filtre personnalisé" });
    await user.selectOptions(within(dialog).getAllByLabelText("Champ")[0], "team");
    await user.click(await within(dialog).findByLabelText("Mécanique"));
    await user.click(within(dialog).getAllByRole("button", { name: "+ groupe (OU)" })[0]);
    const fields = within(dialog).getAllByLabelText("Champ");
    await user.selectOptions(fields[1], "priority");
    await user.click(within(dialog).getByLabelText("P1"));
    // Le bouton du groupe imbriqué vient avant celui du premier niveau.
    await user.click(within(dialog).getAllByRole("button", { name: "+ condition" })[0]);
    await user.selectOptions(within(dialog).getAllByLabelText("Champ")[2], "overdue");
    expect(await within(dialog).findByText("Aperçu en direct : 9 résultats")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Appliquer sans enregistrer" }));
    expect(treeShown()).toEqual({
      op: "and",
      rules: [
        { field: "team", operator: "in", value: [TEAM_MEC] },
        {
          op: "or",
          rules: [
            { field: "priority", operator: "in", value: ["1"] },
            { field: "overdue", operator: "is_true", value: "" },
          ],
        },
      ],
    });
    expect(screen.getAllByText("Équipe : Mécanique").length).toBeGreaterThan(0);
    expect(screen.getByText("Filtre personnalisé (2 conditions)")).toBeInTheDocument();
  });

  it("propose les conditions selon le type du champ", async () => {
    const user = renderIt();
    await user.click(screen.getByRole("button", { name: "+ Filtre personnalisé" }));
    const dialog = await screen.findByRole("dialog");
    const field = within(dialog).getByLabelText("Champ");
    await user.selectOptions(field, "hours");
    const operator = within(dialog).getByLabelText("Condition");
    expect(within(operator).getByRole("option", { name: "≥" })).toBeInTheDocument();
    await user.selectOptions(field, "due");
    expect(
      within(within(dialog).getByLabelText("Condition")).getByRole("option", {
        name: "dans les N prochains jours",
      }),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByRole("button", { name: "Appliquer sans enregistrer" }),
    ).toBeDisabled();
  });

  it("recherche intelligente : « p3 » ajoute la machine", async () => {
    const user = renderIt();
    await user.type(screen.getByRole("combobox"), "p3");
    await user.click(await screen.findByRole("option", { name: /P3 — Presse 250 t/ }));
    expect(treeShown().rules).toEqual([{ field: "asset", operator: "in_tree", value: [PRESS] }]);
    expect(screen.getByText("Machine : P3 — Presse 250 t")).toBeInTheDocument();
  });

  it("pastille : cocher puis confirmer ; filtres rapides ; tout effacer", async () => {
    const user = renderIt();
    await user.click(screen.getByRole("button", { name: /^Équipe/ }));
    await user.click(await screen.findByLabelText("Électricité"));
    expect(screen.getByText("Choisi : Électricité")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Confirmer" }));
    expect(treeShown().rules).toEqual([{ field: "team", operator: "in", value: [TEAM_ELE] }]);
    await user.click(screen.getByRole("button", { name: "Urgences P1" }));
    expect(screen.getByRole("button", { name: "Urgences P1" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByRole("status")).toHaveTextContent("27 OT");
    await user.click(screen.getByRole("button", { name: "Tout effacer" }));
    expect(treeShown()).toEqual({ op: "and", rules: [] });
  });

  it("enregistre une vue épinglée qui apparaît dans « Mes filtres »", async () => {
    const user = renderIt(
      <Harness
        initial={{ op: "and", rules: [{ field: "priority", operator: "in", value: ["2"] }] }}
      />,
    );
    await user.click(screen.getByRole("button", { name: "+ Filtre personnalisé" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Nom"), "Presses en retard");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer et appliquer" }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toMatchObject({
      resource: "work_orders",
      name: "Presses en retard",
      is_pinned: true,
      filters: {
        where: { op: "and", rules: [{ field: "priority", operator: "in", value: ["2"] }] },
      },
    });
    expect(await screen.findByRole("button", { name: "★ Presses en retard" })).toBeInTheDocument();
  });

  it("une valeur supprimée d'une vue s'affiche « (supprimé) »", async () => {
    renderIt(
      <Harness
        initial={{
          op: "and",
          rules: [
            { field: "team", operator: "in", value: ["0193a1b2-0000-7000-8000-00000000f0ff"] },
          ],
        }}
      />,
    );
    expect(
      await screen.findByText("Équipe : (supprimé)", { selector: "span" }),
    ).toBeInTheDocument();
  });

  it("relit le filtre de l'adresse (?f=)", () => {
    const tree: ConditionTree = {
      op: "and",
      rules: [{ field: "team", operator: "in", value: ["Équipe é"] }],
    };
    window.history.replaceState(null, "", `/?f=${encodeTree(tree)}`);
    renderIt(<UrlHarness />);
    expect(JSON.parse(screen.getByTestId("url-tree").textContent ?? "{}")).toEqual(tree);
    window.history.replaceState(null, "", "/");
  });
});
