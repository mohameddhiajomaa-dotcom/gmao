import { useState } from "react";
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
import { Input } from "@/components/ui/input";
import { usePermission } from "@/lib/auth/permissions";
import { formatCost } from "@/lib/format";
import { formatRate } from "./format";
import { useSupplierEvaluation, useSupplierQuality, type Period } from "./quality-api";

function isoDay(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function defaultPeriod(): Period {
  const end = new Date();
  const start = new Date(end);
  start.setFullYear(end.getFullYear() - 1);
  return { from: isoDay(start), to: isoDay(end) };
}

function Tile({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="grid gap-1 rounded-md border p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="text-xl font-semibold tabular-nums">{value}</p>
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  );
}

/** Onglet « Évaluation » d'un fournisseur (SPEC 11.7) : indicateurs, évolution, rang global. */
export function SupplierEvaluationTab({ companyId }: { companyId: string }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const [period, setPeriod] = useState<Period>(defaultPeriod);
  const { data } = useSupplierQuality(companyId, period);
  const canRank = usePermission("purchasing.view_supplierscoring");
  const { data: ranking } = useSupplierEvaluation(period, canRank);
  const position = ranking?.find((row) => row.supplier === companyId);
  const rate = (value: number | null | undefined) => formatRate(value, language);
  const days = (value: number | null | undefined) =>
    value == null
      ? "—"
      : t("purchasing.evaluation.days", {
          value: new Intl.NumberFormat(language, { maximumFractionDigits: 1 }).format(value),
        });
  const chart = (data?.monthly ?? []).map((row) => ({
    month: row.month,
    onTime: row.on_time_rate == null ? null : Math.round(row.on_time_rate * 1000) / 10,
    conformity: row.conformity_rate == null ? null : Math.round(row.conformity_rate * 1000) / 10,
  }));

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-end gap-3 text-sm">
        <label className="grid gap-1">
          {t("purchasing.evaluation.from")}
          <Input
            type="date"
            className="w-44"
            value={period.from ?? ""}
            onChange={(event) => setPeriod({ ...period, from: event.target.value })}
          />
        </label>
        <label className="grid gap-1">
          {t("purchasing.evaluation.to")}
          <Input
            type="date"
            className="w-44"
            value={period.to ?? ""}
            onChange={(event) => setPeriod({ ...period, to: event.target.value })}
          />
        </label>
        {position && (
          <p className="ml-auto text-sm">
            {t("purchasing.evaluation.rank", {
              rank: position.rank,
              total: ranking?.length ?? 0,
              score: new Intl.NumberFormat(language, { maximumFractionDigits: 1 }).format(
                position.total * 100,
              ),
            })}
          </p>
        )}
      </div>
      {!data ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Tile
              label={t("purchasing.evaluation.onTime")}
              value={rate(data.on_time_rate)}
              hint={t("purchasing.evaluation.receivedLines", { count: data.received_lines })}
            />
            <Tile
              label={t("purchasing.evaluation.conformity")}
              value={rate(data.conformity_rate)}
            />
            <Tile label={t("purchasing.evaluation.avgDelay")} value={days(data.avg_delay_days)} />
            <Tile
              label={t("purchasing.evaluation.leadDeviation")}
              value={days(data.lead_time_deviation_days)}
              hint={t("purchasing.evaluation.leadCompliance", {
                rate: rate(data.lead_time_compliance_rate),
              })}
            />
            <Tile
              label={t("purchasing.evaluation.priceCompliance")}
              value={rate(data.price_compliance_rate)}
            />
            <Tile
              label={t("purchasing.evaluation.confirmation")}
              value={rate(data.confirmation_rate)}
            />
            <Tile
              label={t("purchasing.evaluation.reschedules")}
              value={
                data.avg_reschedules == null
                  ? "—"
                  : new Intl.NumberFormat(language, { maximumFractionDigits: 2 }).format(
                      data.avg_reschedules,
                    )
              }
            />
            <Tile
              label={t("purchasing.evaluation.openOrders", { count: data.open_orders.count })}
              value={`${formatCost(data.open_orders.amount, language)} TND`}
            />
            <Tile
              label={t("purchasing.evaluation.lateLines")}
              value={String(data.late_lines)}
              hint={t("purchasing.evaluation.atRiskLines", { count: data.at_risk_lines })}
            />
            <Tile
              label={t("purchasing.evaluation.openNonconformities")}
              value={String(data.open_nonconformities)}
            />
          </div>
          <section className="grid gap-2">
            <h3 className="font-semibold">{t("purchasing.evaluation.monthly")}</h3>
            <div className="h-56 w-full" aria-hidden>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chart}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="month" fontSize={12} />
                  <YAxis fontSize={12} width={40} domain={[0, 100]} unit="%" />
                  <Tooltip formatter={(value) => `${value} %`} />
                  <Legend />
                  <Line
                    type="monotone"
                    dataKey="onTime"
                    name={t("purchasing.evaluation.onTime")}
                    stroke="var(--chart-1)"
                    strokeWidth={2}
                    connectNulls
                    dot
                  />
                  <Line
                    type="monotone"
                    dataKey="conformity"
                    name={t("purchasing.evaluation.conformity")}
                    stroke="var(--chart-2)"
                    strokeWidth={2}
                    connectNulls
                    dot
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <table className="w-full text-sm" aria-label={t("purchasing.evaluation.monthly")}>
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-1 pr-3 font-medium">{t("purchasing.evaluation.month")}</th>
                  <th className="py-1 pr-3 text-right font-medium">
                    {t("purchasing.evaluation.lines")}
                  </th>
                  <th className="py-1 pr-3 text-right font-medium">
                    {t("purchasing.evaluation.onTime")}
                  </th>
                  <th className="py-1 text-right font-medium">
                    {t("purchasing.evaluation.conformity")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.monthly.map((row) => (
                  <tr key={row.month} className="border-b tabular-nums">
                    <td className="py-1 pr-3">{row.month}</td>
                    <td className="py-1 pr-3 text-right">{row.received_lines}</td>
                    <td className="py-1 pr-3 text-right">{rate(row.on_time_rate)}</td>
                    <td className="py-1 text-right">{rate(row.conformity_rate)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </>
      )}
    </div>
  );
}
