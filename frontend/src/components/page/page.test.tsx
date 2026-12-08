import {
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  RouterProvider,
} from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import "@/lib/i18n";
import { PageHeader } from "./PageHeader";
import { RowActions } from "./RowActions";
import { SectionNav } from "./SectionNav";
import { StatTiles } from "./StatTiles";

function renderNav(path: string) {
  const root = createRootRoute({
    component: () => (
      <SectionNav
        label="Stock"
        items={[
          { to: "/stock", label: "Stock" },
          { to: "/stock/movements", label: "Mouvements" },
          { to: "/stock/counts", label: "Inventaires", show: false },
        ]}
      />
    ),
  });
  const routes = ["/stock", "/stock/movements", "/stock/counts"].map((path) =>
    createRoute({ getParentRoute: () => root, path, component: () => null }),
  );
  const router = createRouter({
    routeTree: root.addChildren(routes),
    history: createMemoryHistory({ initialEntries: [path] }),
  });
  render(<RouterProvider router={router} />);
}

describe("gabarit de page (bloc 5.1)", () => {
  it("sous-navigation : onglet courant marqué, onglets sans droit masqués", async () => {
    renderNav("/stock/movements");
    const current = await screen.findByRole("link", { name: "Mouvements" });
    expect(current).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Stock" })).not.toHaveAttribute("aria-current");
    expect(screen.queryByRole("link", { name: "Inventaires" })).not.toBeInTheDocument();
  });

  it("tuiles cliquables : aria-pressed et clic", async () => {
    const onClick = vi.fn();
    render(
      <StatTiles
        tiles={[
          { id: "late", label: "En retard", value: 3, tone: "red", active: true, onClick },
          { id: "value", label: "Valeur", value: "12 000" },
        ]}
      />,
    );
    const late = screen.getByRole("button", { name: /En retard/ });
    expect(late).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(late);
    expect(onClick).toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: /Valeur/ })).not.toBeInTheDocument();
    expect(screen.getByText("12 000")).toBeInTheDocument();
  });

  it("menu ⋯ : ouvre et déclenche l'action", async () => {
    const onSelect = vi.fn();
    render(<RowActions label="Actions de PM-01" items={[{ label: "Suspendre", onSelect }]} />);
    await userEvent.click(screen.getByRole("button", { name: "Actions de PM-01" }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "Suspendre" }));
    expect(onSelect).toHaveBeenCalled();
  });

  it("en-tête : titre, description, actions", () => {
    render(<PageHeader title="Stock" description="Soldes" actions={<button>Sortie</button>} />);
    expect(screen.getByRole("heading", { level: 1, name: "Stock" })).toBeInTheDocument();
    expect(screen.getByText("Soldes")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sortie" })).toBeInTheDocument();
  });
});
