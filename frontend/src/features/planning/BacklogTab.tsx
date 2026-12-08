import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { formatDay } from "@/lib/format";
import type { BacklogRow, ToReassignRow } from "./api";
import type { CandidateTarget } from "./CandidatesDialog";

/** Onglet Backlog (bloc 6.4) : OT à planifier, filtrés, en pleine largeur ; à réaffecter. */
export function BacklogTab({
  rows,
  reassign,
  onCandidates,
}: {
  rows: BacklogRow[];
  reassign: ToReassignRow[];
  onCandidates: (target: CandidateTarget) => void;
}) {
  const { t, i18n } = useTranslation();
  const day = (value: string) => formatDay(value.slice(0, 10), i18n.language);
  const columns = [
    "code",
    "title",
    "type",
    "priority",
    "machine",
    "due",
    "hours",
    "trades",
    "team",
  ];
  return (
    <div className="grid gap-4">
      <div className="overflow-x-auto rounded-lg border bg-card">
        <table
          aria-label={t("planning.tabs.backlog", { count: rows.length })}
          className="w-full text-sm"
        >
          <thead className="bg-muted/50 text-left text-muted-foreground">
            <tr>
              {columns.map((column) => (
                <th key={column} scope="col" className="px-3 py-2 font-medium whitespace-nowrap">
                  {t(`planning.backlogTable.${column}`)}
                </th>
              ))}
              <th scope="col" />
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr>
                <td colSpan={columns.length + 1} className="px-3 py-4 text-muted-foreground">
                  {t("planning.backlogTable.empty")}
                </td>
              </tr>
            ) : (
              rows.map((row) => (
                <tr key={row.id} className="border-t align-top">
                  <td className="px-3 py-2 font-mono">{row.code}</td>
                  <td className="px-3 py-2">{row.title}</td>
                  <td className="px-3 py-2">{row.wo_type_label}</td>
                  <td className="px-3 py-2">
                    <span
                      className={`rounded px-1.5 py-0.5 text-xs font-semibold ${
                        row.priority <= 1
                          ? "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-200"
                          : "bg-muted"
                      }`}
                    >
                      P{row.priority}
                    </span>
                  </td>
                  <td className="px-3 py-2">{row.machine?.code ?? row.asset_code}</td>
                  <td className="px-3 py-2 whitespace-nowrap">
                    {row.due_week_start && row.due_week_end
                      ? t("planning.backlogTable.dueWeek", {
                          from: day(row.due_week_start),
                          to: day(row.due_week_end),
                        })
                      : row.due_date
                        ? day(row.due_date)
                        : "—"}
                  </td>
                  <td className="px-3 py-2">{Number(row.hours_to_plan)} h</td>
                  <td className="px-3 py-2">
                    {row.trades
                      .map((trade) => `${trade.code} ${Number(trade.hours)} h`)
                      .join(", ") || "—"}
                  </td>
                  <td className="px-3 py-2">{row.team_name || "—"}</td>
                  <td className="px-3 py-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        onCandidates({
                          workOrder: row.id,
                          code: row.code,
                          title: row.title,
                          hours: Number(row.hours_to_plan) || 1,
                        })
                      }
                    >
                      {t("planning.backlogTable.propose")}
                    </Button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      {reassign.length > 0 && (
        <section className="grid gap-2" aria-label={t("planning.backlogTable.reassign")}>
          <h2 className="font-medium">{t("planning.backlogTable.reassign")}</h2>
          <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {reassign.map((row) => (
              <li
                key={row.id}
                className="grid gap-1 rounded-md border border-amber-500 p-2 text-sm"
              >
                <span className="font-mono">{row.code}</span>
                <span className="text-xs text-muted-foreground">
                  {row.employee_name} · {row.reason}
                </span>
                <div>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() =>
                      onCandidates({
                        workOrder: row.work_order,
                        code: row.code,
                        title: row.title,
                        hours: Number(row.hours) || 1,
                        assignment: row.id,
                      })
                    }
                  >
                    {t("planning.reassign")}
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
