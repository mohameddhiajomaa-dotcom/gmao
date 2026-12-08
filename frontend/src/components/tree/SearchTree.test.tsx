import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import "@/lib/i18n";
import { SearchTree, type SearchTreeNode } from "./SearchTree";

const node = (id: string, parent: string | null, text: string): SearchTreeNode<null> => ({
  id,
  parent,
  label: text,
  text,
  name: text,
  data: null,
});
const nodes = [
  node("mec", null, "MEC Mécanique"),
  node("fuite", "mec", "FUI Fuite d'huile (synonymes : échappement d'huile)"),
  node("joint", "fuite", "JNT Joint usé"),
  node("ele", null, "ELE Électrique"),
];

describe("arbre avec recherche (bloc 5.3)", () => {
  it("replie et déplie un nœud", async () => {
    render(<SearchTree nodes={nodes} label="Codes" searchLabel="Chercher" />);
    expect(screen.getByRole("treeitem", { name: /FUI/ })).toBeInTheDocument();
    expect(screen.queryByRole("treeitem", { name: /JNT/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /Déplier FUI/ }));
    expect(screen.getByRole("treeitem", { name: /JNT/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Replier MEC/ }));
    expect(screen.queryByRole("treeitem", { name: /FUI/ })).toBeNull();
  });

  it("la recherche garde les ancêtres, sans tenir compte des accents", async () => {
    render(<SearchTree nodes={nodes} label="Codes" searchLabel="Chercher" initialDepth={0} />);
    await userEvent.type(screen.getByLabelText("Chercher"), "echappement");
    expect(screen.getByRole("treeitem", { name: /MEC/ })).toBeInTheDocument();
    expect(screen.getByRole("treeitem", { name: /FUI/ })).toBeInTheDocument();
    expect(screen.queryByRole("treeitem", { name: /ELE/ })).toBeNull();
    await userEvent.clear(screen.getByLabelText("Chercher"));
    await userEvent.type(screen.getByLabelText("Chercher"), "zzz");
    expect(screen.getByText("Aucun résultat.")).toBeInTheDocument();
  });

  it("tout déplier / tout replier", async () => {
    render(<SearchTree nodes={nodes} label="Codes" searchLabel="Chercher" />);
    await userEvent.click(screen.getByRole("button", { name: "Tout déplier" }));
    expect(screen.getByRole("treeitem", { name: /JNT/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Tout replier" }));
    expect(screen.queryByRole("treeitem", { name: /FUI/ })).toBeNull();
  });
});
