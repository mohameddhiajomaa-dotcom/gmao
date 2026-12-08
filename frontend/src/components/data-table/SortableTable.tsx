import { ArrowDown, ArrowUp } from "lucide-react";
import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { cn } from "@/lib/utils";

export type SortableColumn<T> = {
  key: string;
  label: string;
  align?: "left" | "right";
  /** Valeur de tri (nombre ou texte) ; sans valeur, la ligne va en dernier. */
  value?: (row: T) => number | string | null | undefined;
  render: (row: T) => ReactNode;
  /** Barre de proportion dans la cellule (part de la plus grande valeur). */
  bar?: boolean;
  /** Pied de colonne (total…). */
  footer?: (rows: T[]) => ReactNode;
};

/** Tableau en mémoire triable par clic sur l'en-tête, avec barres et pied (bloc 4.2, E68). */
export function SortableTable<T>({
  label,
  rows,
  columns,
  rowKey,
  initialSort,
}: {
  label: string;
  rows: T[];
  columns: SortableColumn<T>[];
  rowKey: (row: T) => string;
  initialSort?: { key: string; desc: boolean };
}) {
  const { t } = useTranslation();
  const [sort, setSort] = useState(initialSort ?? null);
  const column = columns.find((item) => item.key === sort?.key);
  const sorted =
    column?.value && sort
      ? [...rows].sort((a, b) => {
          const left = column.value!(a);
          const right = column.value!(b);
          const empty = (value: unknown) => value === null || value === undefined || value === "";
          if (empty(left) && empty(right)) return 0;
          if (empty(left)) return 1;
          if (empty(right)) return -1;
          const order =
            typeof left === "number" && typeof right === "number"
              ? left - right
              : String(left).localeCompare(String(right));
          return sort.desc ? -order : order;
        })
      : rows;
  const max = (item: SortableColumn<T>) =>
    Math.max(0, ...rows.map((row) => Number(item.value?.(row) ?? 0)));
  const hasFooter = columns.some((item) => item.footer);
  return (
    <div className="overflow-x-auto rounded-lg border">
      <table aria-label={label} className="w-full text-sm">
        <thead className="bg-muted/40">
          <tr className="text-muted-foreground">
            {columns.map((item) => {
              const active = sort?.key === item.key;
              return (
                <th
                  key={item.key}
                  aria-sort={active ? (sort!.desc ? "descending" : "ascending") : "none"}
                  className={cn(
                    "px-3 py-2 font-medium",
                    item.align === "right" ? "text-right" : "text-left",
                  )}
                >
                  {item.value ? (
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 hover:text-foreground"
                      aria-label={t("table.sortBy", { label: item.label })}
                      onClick={() =>
                        setSort(
                          active
                            ? { key: item.key, desc: !sort!.desc }
                            : { key: item.key, desc: true },
                        )
                      }
                    >
                      {item.label}
                      {active &&
                        (sort!.desc ? (
                          <ArrowDown className="size-3.5" aria-hidden />
                        ) : (
                          <ArrowUp className="size-3.5" aria-hidden />
                        ))}
                    </button>
                  ) : (
                    item.label
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sorted.map((row) => (
            <tr key={rowKey(row)} className="border-t tabular-nums">
              {columns.map((item) => {
                const top = item.bar ? max(item) : 0;
                const share = top > 0 ? (Number(item.value?.(row) ?? 0) / top) * 100 : 0;
                return (
                  <td
                    key={item.key}
                    className={cn("px-3 py-2", item.align === "right" && "text-right")}
                  >
                    {item.bar ? (
                      <span className="grid justify-items-end gap-1">
                        {item.render(row)}
                        <span className="h-1.5 w-24 rounded-full bg-muted">
                          <span
                            className="block h-1.5 rounded-full bg-[var(--chart-1)]"
                            style={{ width: `${share}%` }}
                          />
                        </span>
                      </span>
                    ) : (
                      item.render(row)
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
        {hasFooter && (
          <tfoot>
            <tr className="border-t bg-muted/20 font-semibold tabular-nums">
              {columns.map((item, index) => (
                <td
                  key={item.key}
                  className={cn("px-3 py-2", item.align === "right" && "text-right")}
                >
                  {item.footer ? item.footer(rows) : index === 0 ? t("table.total") : null}
                </td>
              ))}
            </tr>
          </tfoot>
        )}
      </table>
    </div>
  );
}
