import type { ColumnDef } from "@tanstack/react-table";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { DataTable } from "./DataTable";

type Row = { id: string; name: string };
const columns: ColumnDef<Row>[] = [{ accessorKey: "name", header: "Nom" }];
const rows: Row[] = [{ id: "1", name: "Presse PR-400" }];

describe("DataTable", () => {
  it("affiche une ligne par élément", () => {
    render(<DataTable columns={columns} data={rows} isPending={false} emptyLabel="Rien." />);
    expect(screen.getByRole("cell", { name: "Presse PR-400" })).toBeInTheDocument();
  });

  it("affiche le libellé vide", () => {
    render(<DataTable columns={columns} data={[]} isPending={false} emptyLabel="Rien." />);
    expect(screen.getByText("Rien.")).toBeInTheDocument();
  });

  it("demande la page suivante", async () => {
    const onPageChange = vi.fn();
    render(
      <DataTable
        columns={columns}
        data={rows}
        isPending={false}
        emptyLabel="Rien."
        pagination={{ page: 1, count: 30, hasNext: true, hasPrevious: false, onPageChange }}
      />,
    );

    await userEvent.click(screen.getByRole("button", { name: "Page suivante" }));

    expect(onPageChange).toHaveBeenCalledWith(2);
  });

  it("sélectionne des lignes, une à une ou toute la page", async () => {
    const onChange = vi.fn();
    const two: Row[] = [...rows, { id: "2", name: "Presse PR-630" }];
    const { rerender } = render(
      <DataTable
        columns={columns}
        data={two}
        isPending={false}
        emptyLabel="Rien."
        selection={{
          selected: [],
          onChange,
          getRowId: (row) => row.id,
          rowLabel: (row) => row.name,
        }}
      />,
    );

    await userEvent.click(screen.getByRole("checkbox", { name: "Sélectionner Presse PR-630" }));
    expect(onChange).toHaveBeenLastCalledWith(["2"]);
    await userEvent.click(screen.getByRole("checkbox", { name: "Tout sélectionner" }));
    expect(onChange).toHaveBeenLastCalledWith(["1", "2"]);

    rerender(
      <DataTable
        columns={columns}
        data={two}
        isPending={false}
        emptyLabel="Rien."
        selection={{
          selected: ["1", "2"],
          onChange,
          getRowId: (row) => row.id,
          rowLabel: (row) => row.name,
        }}
      />,
    );
    await userEvent.click(screen.getByRole("checkbox", { name: "Tout sélectionner" }));
    expect(onChange).toHaveBeenLastCalledWith([]);
  });
});
