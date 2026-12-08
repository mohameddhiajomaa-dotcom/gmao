import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { useState } from "react";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { page } from "@/test/fixtures";
import { server } from "@/test/server";
import { FilterBar } from "./FilterBar";
import { EMPTY_TREE, type ConditionTree, type FieldSource } from "./types";

const STATUS = "0193a1b2-0000-7000-8000-00000000f0b1";
const source: FieldSource = {
  fields: [
    {
      key: "status",
      label: "Statut",
      group: "OT",
      type: "ref",
      operators: ["in", "not_in", "empty", "not_empty"],
      hasOptions: true,
    },
  ],
  loadOptions: async () => [{ id: STATUS, label: "Planifié" }],
  resolveLabels: async () => [{ id: STATUS, label: "Planifié" }],
  suggest: async () => [],
};

function Harness() {
  const [tree, setTree] = useState<ConditionTree>(EMPTY_TREE);
  return (
    <>
      <FilterBar
        resource="work_orders"
        source={source}
        tree={tree}
        onChange={setTree}
        legacy={(filters) =>
          typeof filters.status === "string"
            ? {
                op: "and",
                rules: [{ field: "status", operator: "in", value: [filters.status] }],
              }
            : null
        }
        toggles={<button type="button">Ouverts</button>}
      />
      <pre data-testid="tree">{JSON.stringify(tree)}</pre>
    </>
  );
}

describe("barre de filtres : anciennes vues et bascules (bloc 5.1)", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/saved-views/", () =>
        HttpResponse.json(
          page([
            {
              id: "0193a1b2-0000-7000-8000-00000000f0c1",
              name: "Planifiés",
              filters: { status: STATUS, open: true },
              is_pinned: false,
              is_default: false,
              is_shared: false,
              is_owner: true,
              owner: { id: "u", full_name: "Moi" },
              columns: [],
              ordering: "",
            },
          ]),
        ),
      ),
    );
  });

  it("une vue d'avant le bloc (sans arbre) est convertie à l'application", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <Harness />
      </QueryClientProvider>,
    );
    const user = userEvent.setup();
    expect(screen.getByRole("button", { name: "Ouverts" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Vues/ }));
    await user.click(await screen.findByRole("menuitem", { name: /Planifiés/ }));
    expect(JSON.parse(screen.getByTestId("tree").textContent ?? "{}")).toEqual({
      op: "and",
      rules: [{ field: "status", operator: "in", value: [STATUS] }],
    });
  });
});
