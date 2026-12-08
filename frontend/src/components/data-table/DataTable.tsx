import { flexRender, getCoreRowModel, useReactTable, type ColumnDef } from "@tanstack/react-table";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

export type DataTablePagination = {
  page: number;
  count: number;
  hasNext: boolean;
  hasPrevious: boolean;
  onPageChange: (page: number) => void;
};

/** Sélection de lignes (actions groupées) : identifiants choisis, tenus par la page. */
export type DataTableSelection<T> = {
  selected: string[];
  onChange: (ids: string[]) => void;
  getRowId: (row: T) => string;
  /** Libellé de la ligne pour la case à cocher (« Sélectionner <libellé> »). */
  rowLabel: (row: T) => string;
};

type Props<T> = {
  columns: ColumnDef<T>[];
  data: T[] | undefined;
  isPending: boolean;
  emptyLabel: string;
  pagination?: DataTablePagination;
  selection?: DataTableSelection<T>;
  /** Nom accessible du tableau (lecteurs d'écran, tests). */
  label?: string;
};

/** Tableau paginé côté serveur, base de toutes les listes de l'application. */
export function DataTable<T>({
  columns,
  data,
  isPending,
  emptyLabel,
  pagination,
  selection,
  label,
}: Props<T>) {
  const { t } = useTranslation();
  // TanStack Table renvoie des fonctions non mémoïsables : React Compiler ignore ce composant.
  // eslint-disable-next-line react-hooks/incompatible-library
  const table = useReactTable({
    data: data ?? [],
    columns,
    getCoreRowModel: getCoreRowModel(),
    manualPagination: true,
    rowCount: pagination?.count ?? data?.length ?? 0,
  });
  const rows = table.getRowModel().rows;
  const pageIds = selection ? (data ?? []).map(selection.getRowId) : [];
  const allSelected =
    selection !== undefined &&
    pageIds.length > 0 &&
    pageIds.every((id) => selection.selected.includes(id));

  function toggle(id: string, checked: boolean) {
    if (!selection) return;
    const others = selection.selected.filter((value) => value !== id);
    selection.onChange(checked ? [...others, id] : others);
  }

  function toggleAll(checked: boolean) {
    if (!selection) return;
    const others = selection.selected.filter((value) => !pageIds.includes(value));
    selection.onChange(checked ? [...others, ...pageIds] : others);
  }

  return (
    <div className="grid min-w-0 gap-2">
      <div className="min-w-0 rounded-md border bg-card">
        <Table aria-label={label}>
          <TableHeader>
            {table.getHeaderGroups().map((group) => (
              <TableRow key={group.id}>
                {selection && (
                  <TableHead className="w-10">
                    <Checkbox
                      aria-label={t("common.selectAll")}
                      checked={allSelected}
                      onCheckedChange={(checked) => toggleAll(checked === true)}
                    />
                  </TableHead>
                )}
                {group.headers.map((header) => (
                  <TableHead key={header.id}>
                    {header.isPlaceholder
                      ? null
                      : flexRender(header.column.columnDef.header, header.getContext())}
                  </TableHead>
                ))}
              </TableRow>
            ))}
          </TableHeader>
          <TableBody>
            {rows.length === 0 ? (
              <TableRow>
                <TableCell
                  colSpan={columns.length + (selection ? 1 : 0)}
                  className="h-24 text-center text-muted-foreground"
                >
                  {isPending ? t("common.loading") : emptyLabel}
                </TableCell>
              </TableRow>
            ) : (
              rows.map((row) => (
                <TableRow key={row.id}>
                  {selection && (
                    <TableCell>
                      <Checkbox
                        aria-label={t("common.selectRow", {
                          label: selection.rowLabel(row.original),
                        })}
                        checked={selection.selected.includes(selection.getRowId(row.original))}
                        onCheckedChange={(checked) =>
                          toggle(selection.getRowId(row.original), checked === true)
                        }
                      />
                    </TableCell>
                  )}
                  {row.getVisibleCells().map((cell) => (
                    <TableCell key={cell.id}>
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </TableCell>
                  ))}
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>
      {pagination && (
        <div className="flex items-center justify-end gap-2 text-sm text-muted-foreground">
          <span>{t("common.total", { count: pagination.count })}</span>
          <Button
            size="sm"
            variant="outline"
            aria-label={t("common.previous")}
            disabled={!pagination.hasPrevious}
            onClick={() => pagination.onPageChange(pagination.page - 1)}
          >
            ‹
          </Button>
          <Button
            size="sm"
            variant="outline"
            aria-label={t("common.next")}
            disabled={!pagination.hasNext}
            onClick={() => pagination.onPageChange(pagination.page + 1)}
          >
            ›
          </Button>
        </div>
      )}
    </div>
  );
}
