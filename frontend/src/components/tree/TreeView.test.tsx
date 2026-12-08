import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { TreeView, type TreeNodeData } from "./TreeView";

const root: TreeNodeData = {
  id: "r1",
  kind: "root",
  label: "Racine",
  text: "Racine",
  expandable: true,
};

function renderTree(children: TreeNodeData[], onSelect = vi.fn()) {
  const load = vi.fn(async () => children);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <TreeView
        label="Arbre"
        roots={[root]}
        childrenQuery={(node) => ({ queryKey: ["children", node.id], queryFn: load })}
        onSelect={onSelect}
        emptyLabel="Vide"
      />
    </QueryClientProvider>,
  );
  return { load, onSelect, user: userEvent.setup() };
}

describe("TreeView", () => {
  it("charge les enfants à l'ouverture d'un nœud et sélectionne au clic", async () => {
    const child: TreeNodeData = {
      id: "c1",
      kind: "leaf",
      label: "Enfant",
      text: "Enfant",
      expandable: false,
    };
    const { load, onSelect, user } = renderTree([child]);
    expect(screen.getByRole("tree", { name: "Arbre" })).toBeInTheDocument();
    expect(load).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Déplier Racine" }));

    expect(screen.getByRole("treeitem", { name: "Racine" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    await user.click(await screen.findByText("Enfant"));
    expect(onSelect).toHaveBeenCalledWith(expect.objectContaining({ id: "c1" }));
    await user.click(screen.getByRole("button", { name: "Replier Racine" }));
    expect(screen.queryByText("Enfant")).not.toBeInTheDocument();
  });

  it("indique un nœud ouvert sans enfant", async () => {
    const { user } = renderTree([]);
    await user.click(screen.getByRole("button", { name: "Déplier Racine" }));
    expect(await screen.findByText("Vide")).toBeInTheDocument();
  });
});
