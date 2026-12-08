import { Link } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { StatTiles } from "@/components/page/StatTiles";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { formatTimestamp } from "@/features/audit/format";
import { formatAmount } from "@/features/kpis/format";
import { useItemMovementSummary, useMovements, type MovementType } from "@/features/stock/api";
import { movementTypeEnumValues } from "@/lib/api/schema";
import { useMe } from "@/lib/auth/session";
import { cn } from "@/lib/utils";

const PERIODS = [
  { id: "30", days: 30 },
  { id: "90", days: 90 },
  { id: "365", days: 365 },
  { id: "all", days: null },
] as const;
const COLORS = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)"];

function since(days: number | null): string | undefined {
  if (days === null) return undefined;
  const date = new Date();
  date.setDate(date.getDate() - days);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

const POSITIVE = new Set(["RECEIPT", "RETURN", "TRANSFER_IN"]);

/** Onglet « Mouvements » d'une pièce (bloc 5.2, E65) : totaux de la période, courbe du solde par
 * magasin, journal filtrable. */
export function MovementsTab({ itemId, unit }: { itemId: string; unit?: string | null }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const [period, setPeriod] = useState<(typeof PERIODS)[number]["id"]>("90");
  const [movementType, setMovementType] = useState<MovementType | "">("");
  const [warehouse, setWarehouse] = useState("");
  const [page, setPage] = useState(1);
  const dateFrom = since(PERIODS.find((row) => row.id === period)?.days ?? null);
  const { data: summary } = useItemMovementSummary(itemId, dateFrom);
  const { data: journal, isPending } = useMovements({
    item: itemId,
    page,
    pageSize: 20,
    movementType,
    warehouse,
    dateFrom,
  });
  const qty = (value: string | number) =>
    formatAmount(String(value), language).replace(/,000$/, "");
  const series = summary?.series ?? [];

  // Points de toutes les séries sur un même axe du temps (une colonne par magasin).
  const chart = useMemo(() => {
    const rows = new Map<number, Record<string, number>>();
    for (const line of series)
      for (const point of line.points) {
        const at = new Date(point.at).getTime();
        const row = rows.get(at) ?? { at };
        row[line.warehouse_code] = Number(point.qty_after);
        rows.set(at, row);
      }
    return [...rows.values()].sort((a, b) => a.at - b.at);
  }, [series]);

  return (
    <div className="grid gap-4">
      <div
        className="flex flex-wrap items-center gap-2"
        role="group"
        aria-label={t("stock.movementsTab.period")}
      >
        {PERIODS.map((row) => (
          <Button
            key={row.id}
            size="sm"
            variant={period === row.id ? "default" : "outline"}
            aria-pressed={period === row.id}
            onClick={() => {
              setPeriod(row.id);
              setPage(1);
            }}
          >
            {t(`stock.movementsTab.periods.${row.id}`)}
          </Button>
        ))}
      </div>
      <StatTiles
        tiles={[
          {
            id: "entries",
            label: t("stock.movementsTab.totals.entries"),
            value: summary ? `+${qty(summary.totals.entries)}` : "…",
            tone: "green",
            hint: unit ?? undefined,
          },
          {
            id: "exits",
            label: t("stock.movementsTab.totals.exits"),
            value: summary ? `−${qty(summary.totals.exits)}` : "…",
            tone: "red",
            hint: unit ?? undefined,
          },
          {
            id: "adjustments",
            label: t("stock.movementsTab.totals.adjustments"),
            value: summary ? qty(summary.totals.adjustments) : "…",
            hint: unit ?? undefined,
          },
        ]}
      />
      <section
        className="grid gap-2 rounded-lg border p-3"
        aria-label={t("stock.movementsTab.balanceChart")}
      >
        <h2 className="font-medium">{t("stock.movementsTab.balanceChart")}</h2>
        {chart.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("stock.movementsTab.noMovement")}</p>
        ) : (
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chart} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
                <XAxis
                  dataKey="at"
                  type="number"
                  scale="time"
                  domain={["dataMin", "dataMax"]}
                  tickFormatter={(value: number) =>
                    new Date(value).toLocaleDateString(language, { day: "2-digit", month: "short" })
                  }
                  fontSize={12}
                />
                <YAxis fontSize={12} width={48} />
                <Tooltip
                  labelFormatter={(value) =>
                    formatTimestamp(new Date(Number(value)).toISOString(), language, timeZone)
                  }
                />
                <Legend />
                {series.map((line, index) => (
                  <Line
                    key={line.warehouse}
                    type="stepAfter"
                    dataKey={line.warehouse_code}
                    stroke={COLORS[index % COLORS.length]}
                    dot={false}
                    connectNulls
                    isAnimationActive={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>
      <section className="grid gap-2">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 className="text-lg font-semibold">{t("stock.movementsTab.journal")}</h2>
          <div className="flex flex-wrap items-end gap-3">
            <div className="grid gap-1">
              <Label htmlFor="item-movements-type">{t("stock.type")}</Label>
              <NativeSelect
                id="item-movements-type"
                value={movementType}
                onChange={(event) => {
                  setMovementType(event.target.value as MovementType | "");
                  setPage(1);
                }}
              >
                <NativeSelectOption value="">{t("stock.allTypes")}</NativeSelectOption>
                {movementTypeEnumValues.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`stock.types.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </div>
            {series.length > 1 && (
              <div className="grid gap-1">
                <Label htmlFor="item-movements-warehouse">{t("stock.warehouse")}</Label>
                <NativeSelect
                  id="item-movements-warehouse"
                  value={warehouse}
                  onChange={(event) => {
                    setWarehouse(event.target.value);
                    setPage(1);
                  }}
                >
                  <NativeSelectOption value="">{t("stock.allWarehouses")}</NativeSelectOption>
                  {series.map((line) => (
                    <NativeSelectOption key={line.warehouse} value={line.warehouse}>
                      {line.warehouse_code}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </div>
            )}
          </div>
        </div>
        {isPending ? (
          <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
        ) : (journal?.results ?? []).length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("stock.movementsTab.noMovement")}</p>
        ) : (
          <div className="overflow-x-auto rounded-lg border">
            <table className="w-full text-sm" aria-label={t("stock.movementsTab.journal")}>
              <thead className="bg-muted/40">
                <tr className="text-left text-muted-foreground">
                  <th className="px-3 py-2 font-medium">{t("stock.date")}</th>
                  <th className="px-3 py-2 font-medium">{t("stock.type")}</th>
                  <th className="px-3 py-2 font-medium">{t("stock.warehouse")}</th>
                  <th className="px-3 py-2 text-right font-medium">{t("stock.quantity")}</th>
                  <th className="px-3 py-2 text-right font-medium">
                    {t("stock.movementsTab.balanceAfter")}
                  </th>
                  <th className="px-3 py-2 font-medium">{t("stock.movementsTab.link")}</th>
                  <th className="px-3 py-2 font-medium">{t("stock.movementsTab.performedBy")}</th>
                </tr>
              </thead>
              <tbody>
                {(journal?.results ?? []).map((row) => {
                  const value = Number(row.quantity);
                  return (
                    <tr key={row.id} className="border-t">
                      <td className="px-3 py-2 whitespace-nowrap">
                        {formatTimestamp(row.performed_at, language, timeZone)}
                      </td>
                      <td className="px-3 py-2">
                        <Badge
                          variant="outline"
                          className={cn(
                            POSITIVE.has(row.movement_type) &&
                              "border-emerald-300 text-emerald-800 dark:border-emerald-800 dark:text-emerald-300",
                          )}
                        >
                          {t(`stock.types.${row.movement_type}`)}
                        </Badge>
                      </td>
                      <td className="px-3 py-2 font-mono">{row.warehouse_code}</td>
                      <td
                        className={cn(
                          "px-3 py-2 text-right font-medium tabular-nums",
                          value > 0
                            ? "text-emerald-700 dark:text-emerald-400"
                            : "text-red-700 dark:text-red-400",
                        )}
                      >
                        {value > 0 ? "+" : "−"}
                        {qty(Math.abs(value))}
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums">{qty(row.qty_after)}</td>
                      <td className="px-3 py-2">
                        {row.work_order && row.work_order_code ? (
                          <Link
                            to="/work-orders/$workOrderId"
                            params={{ workOrderId: row.work_order }}
                            className="font-mono underline-offset-4 hover:underline"
                          >
                            {row.work_order_code}
                          </Link>
                        ) : (
                          (row.cost_center_code ?? row.reason_label ?? row.comment ?? "")
                        )}
                      </td>
                      <td className="px-3 py-2 text-muted-foreground">{row.performed_by_name}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        {journal && (journal.next || journal.previous) && (
          <div className="flex items-center justify-end gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={!journal.previous}
              onClick={() => setPage((value) => value - 1)}
            >
              {t("common.previous")}
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={!journal.next}
              onClick={() => setPage((value) => value + 1)}
            >
              {t("common.next")}
            </Button>
          </div>
        )}
      </section>
    </div>
  );
}
