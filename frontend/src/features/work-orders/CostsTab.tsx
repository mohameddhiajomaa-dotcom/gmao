import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { formatCost } from "@/lib/format";
import type { WorkOrder } from "./api";
import { type Costs, type TimeEntry, useCosts, useTimeEntries } from "./resources-api";

const LINES = ["labor", "parts", "services", "total"] as const;

type PersonLine = { employee: string; name: string; hours: number; cost: number; basis: string[] };

/** Main-d'œuvre réelle regroupée par personne (pointages terminés). */
function byPerson(entries: TimeEntry[]): PersonLine[] {
  const lines = new Map<string, PersonLine>();
  for (const entry of entries) {
    if (entry.is_running || !entry.hours) continue;
    const line = lines.get(entry.employee) ?? {
      employee: entry.employee,
      name: entry.employee_name,
      hours: 0,
      cost: 0,
      basis: [],
    };
    line.hours += Number(entry.hours);
    line.cost += Number(entry.cost ?? 0);
    if (entry.rate_basis !== "INDIVIDUAL" && !line.basis.includes(entry.rate_basis ?? "NONE")) {
      line.basis.push(entry.rate_basis ?? "NONE");
    }
    lines.set(entry.employee, line);
  }
  return [...lines.values()].sort((a, b) => b.cost - a.cost || a.name.localeCompare(b.name));
}

/** Coûts prévus et réels (SPEC 6) ; la perte de production est affichée à part. Les montants de
 *  main-d'œuvre (salaire réel, E56) ne sont fournis par le serveur qu'aux lecteurs autorisés :
 *  les autres voient les heures et un total hors main-d'œuvre. */
export function CostsTab({ workOrder }: { workOrder: WorkOrder }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: costs, isPending } = useCosts(workOrder.id);
  const { data: entries = [] } = useTimeEntries(workOrder.id);
  if (isPending || !costs) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  const visible = costs.labor_cost_visible;
  const money = (value: string | null | undefined) => (value ? formatCost(value, language) : "—");
  const hours = (value: string | number | null | undefined) =>
    t("workOrders.costs.hoursValue", { hours: Number(value ?? 0).toLocaleString(language) });
  const withoutLabor = (block: Costs["actual"]) =>
    formatCost(String(Number(block.parts) + Number(block.services)), language);

  function cell(block: Costs["actual"], line: (typeof LINES)[number], planned: boolean) {
    if (visible) return money(block[line]);
    if (line === "labor") return hours(planned ? workOrder.planned_hours : workOrder.actual_hours);
    if (line === "total") return withoutLabor(block);
    return money(block[line]);
  }

  const people = visible ? byPerson(entries) : [];

  return (
    <div className="grid max-w-2xl gap-4">
      <table aria-label={t("workOrders.costs.table")} className="w-full text-sm">
        <thead className="text-left text-muted-foreground">
          <tr>
            <th className="py-1 font-medium">{t("workOrders.costs.line")}</th>
            <th className="py-1 text-right font-medium">{t("workOrders.costs.planned")}</th>
            <th className="py-1 text-right font-medium">{t("workOrders.costs.actual")}</th>
          </tr>
        </thead>
        <tbody>
          {LINES.map((line) => (
            <tr key={line} className={line === "total" ? "border-t font-semibold" : "border-t"}>
              <th scope="row" className="py-2 text-left font-normal">
                {line === "total" && !visible
                  ? t("workOrders.costs.totalWithoutLabor")
                  : t(`workOrders.costs.lines.${line}`)}
              </th>
              <td className="py-2 text-right font-mono">{cell(costs.planned, line, true)}</td>
              <td className="py-2 text-right font-mono">{cell(costs.actual, line, false)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {!visible && (
        <p className="text-sm text-muted-foreground">{t("workOrders.costs.laborReserved")}</p>
      )}
      {people.length > 0 && (
        <table aria-label={t("workOrders.costs.byPerson")} className="w-full text-sm">
          <caption className="pb-1 text-left font-medium">{t("workOrders.costs.byPerson")}</caption>
          <thead className="text-left text-muted-foreground">
            <tr>
              <th className="py-1 font-medium">{t("workOrders.costs.person")}</th>
              <th className="py-1 text-right font-medium">{t("workOrders.costs.hours")}</th>
              <th className="py-1 text-right font-medium">{t("workOrders.costs.amount")}</th>
            </tr>
          </thead>
          <tbody>
            {people.map((line) => (
              <tr key={line.employee} className="border-t">
                <th scope="row" className="py-2 text-left font-normal">
                  {line.name}
                  {line.basis.map((basis) => (
                    <Badge key={basis} variant="outline" className="ml-2">
                      {t(`workOrders.costs.basis.${basis}`)}
                    </Badge>
                  ))}
                </th>
                <td className="py-2 text-right">{hours(line.hours)}</td>
                <td className="py-2 text-right font-mono">
                  {formatCost(String(line.cost), language)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {costs.incomplete.length > 0 && (
        <p className="text-sm text-amber-700 dark:text-amber-400">
          {costs.incomplete.map((key) => t(`workOrders.costs.incomplete.${key}`)).join(" ")}
        </p>
      )}
      <p className="rounded-md border p-3 text-sm">
        {t("workOrders.costs.productionLoss")} :{" "}
        <span className="font-mono">
          {costs.production_loss
            ? `${money(costs.production_loss)} TND`
            : t("workOrders.costs.noLoss")}
        </span>
        {costs.downtime_hours !== null && costs.downtime_cost_per_hour && (
          <span className="text-muted-foreground">
            {" "}
            ({Number(costs.downtime_hours).toLocaleString(language)} h ×{" "}
            {money(costs.downtime_cost_per_hour)} TND/h)
          </span>
        )}
      </p>
    </div>
  );
}
