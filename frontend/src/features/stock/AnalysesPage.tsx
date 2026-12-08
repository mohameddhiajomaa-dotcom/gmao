import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useStockAnalyses } from "@/features/kpis/api";
import { EMPTY, formatMoney, formatRatio } from "@/features/kpis/format";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";

const IMPORTANCE = ["A", "B", "C", "-"] as const;
const CRITICALITY = ["VITAL", "IMPORTANT", "STANDARD"] as const;

/** Stock › Analyses (lot 25.1, SPEC 10.7) : valeur, rotation, taux de service, ruptures,
 * ABC × criticité (classe du lot 11.1), stock dormant, pièces à revoir. */
export function AnalysesPage() {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: me } = useMe();
  const currency = me?.organisation?.currency ?? "TND";
  const [site] = useCurrentSite();
  const [months, setMonths] = useState(12);
  const { data, isPending } = useStockAnalyses(site ?? undefined, months);
  const money = (value: string | number) => formatMoney(value, language, currency);
  const ratio = (value: string | null | undefined) =>
    value == null ? EMPTY : formatRatio(Number(value), language);
  const when = (value: string | null | undefined) =>
    value ? new Date(value).toLocaleDateString(language) : EMPTY;

  return (
    <div className="grid gap-4">
      <h1 className="text-2xl font-semibold">{t("stockAnalyses.title")}</h1>
      {isPending || !data ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : (
        <>
          <dl className="grid max-w-4xl grid-cols-2 gap-3 sm:grid-cols-4">
            {(
              [
                ["value", money(data.value), t("stockAnalyses.valueHint")],
                [
                  "rotation",
                  data.rotation.rate == null ? EMPTY : String(Number(data.rotation.rate)),
                  t("stockAnalyses.rotationHint", { issued: money(data.rotation.issued_value) }),
                ],
                [
                  "service",
                  ratio(data.service.rate),
                  t("stockAnalyses.serviceHint", {
                    served: data.service.served,
                    requested: data.service.requested,
                  }),
                ],
                ["stockouts", String(data.service.stockouts), t("stockAnalyses.stockoutsHint")],
              ] as const
            ).map(([key, value, hint]) => (
              <div key={key} className="grid gap-1 rounded-lg border p-3">
                <dt className="text-sm text-muted-foreground">{t(`stockAnalyses.${key}`)}</dt>
                <dd className="text-xl font-semibold tabular-nums">{value}</dd>
                <dd className="text-xs text-muted-foreground">{hint}</dd>
              </div>
            ))}
          </dl>

          <section className="grid gap-2">
            <h2 className="text-lg font-semibold">{t("stockAnalyses.serviceByCriticality")}</h2>
            <table
              className="w-full max-w-2xl text-sm"
              aria-label={t("stockAnalyses.serviceByCriticality")}
            >
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-2 pr-3 font-medium">{t("stockAnalyses.criticality")}</th>
                  <th className="py-2 pr-3 font-medium">{t("stockAnalyses.measured")}</th>
                  <th className="py-2 pr-3 font-medium">{t("stockAnalyses.target")}</th>
                  <th className="py-2 font-medium">{t("stockAnalyses.stockouts")}</th>
                </tr>
              </thead>
              <tbody>
                {data.service.by_criticality.map((row) => {
                  const below = row.rate != null && Number(row.rate) < Number(row.target);
                  return (
                    <tr key={row.criticality} className="border-b">
                      <td className="py-2 pr-3">
                        {t(`stockAnalyses.criticalities.${row.criticality}`)}
                      </td>
                      <td className={`py-2 pr-3 ${below ? "font-medium text-red-700" : ""}`}>
                        {ratio(row.rate)}
                      </td>
                      <td className="py-2 pr-3">{ratio(row.target)}</td>
                      <td className="py-2">{row.stockouts}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>

          <section className="grid gap-2">
            <h2 className="text-lg font-semibold">{t("stockAnalyses.abc")}</h2>
            <p className="text-sm text-muted-foreground">{t("stockAnalyses.abcHelp")}</p>
            <table className="w-full max-w-3xl text-sm" aria-label={t("stockAnalyses.abc")}>
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-2 pr-3 font-medium">{t("stockAnalyses.importance")}</th>
                  {CRITICALITY.map((criticality) => (
                    <th key={criticality} className="py-2 pr-3 font-medium">
                      {t(`stockAnalyses.criticalities.${criticality}`)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {IMPORTANCE.map((importance) => (
                  <tr key={importance} className="border-b">
                    <th scope="row" className="py-2 pr-3 text-left font-medium">
                      {importance === "-" ? t("stockAnalyses.unclassified") : importance}
                    </th>
                    {CRITICALITY.map((criticality) => {
                      const cell = data.abc.find(
                        (row) => row.importance === importance && row.criticality === criticality,
                      );
                      return (
                        <td key={criticality} className="py-2 pr-3">
                          {cell
                            ? t("stockAnalyses.cell", {
                                count: cell.items,
                                value: money(cell.value),
                              })
                            : EMPTY}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section className="grid gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold">
                {t("stockAnalyses.dormant", { count: data.dormant.length })}
              </h2>
              <NativeSelect
                aria-label={t("stockAnalyses.months")}
                value={String(months)}
                onChange={(event) => setMonths(Number(event.target.value))}
              >
                {[6, 12, 24].map((value) => (
                  <NativeSelectOption key={value} value={String(value)}>
                    {t("stockAnalyses.sinceMonths", { count: value })}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </div>
            <ItemTable
              label={t("stockAnalyses.dormantTable")}
              rows={data.dormant.slice(0, 30).map((row) => ({
                id: row.item,
                code: row.item_code,
                name: row.item_name,
                extra: when(row.last_issue_at),
                value: money(row.value),
              }))}
              extraHeader={t("stockAnalyses.lastIssue")}
            />
          </section>

          <section className="grid gap-2">
            <h2 className="text-lg font-semibold">
              {t("stockAnalyses.obsolete", { count: data.obsolete.length })}
            </h2>
            <ItemTable
              label={t("stockAnalyses.obsoleteTable")}
              rows={data.obsolete.map((row) => ({
                id: row.item,
                code: row.item_code,
                name: row.item_name,
                extra: row.reason || EMPTY,
                value: money(row.value),
              }))}
              extraHeader={t("stockAnalyses.reason")}
            />
          </section>

          <section className="grid gap-2">
            <h2 className="text-lg font-semibold">{t("stockAnalyses.stockoutHistory")}</h2>
            {data.stockouts.length === 0 ? (
              <p className="text-sm text-muted-foreground">{t("stockAnalyses.noStockout")}</p>
            ) : (
              <table
                className="w-full max-w-4xl text-sm"
                aria-label={t("stockAnalyses.stockoutHistory")}
              >
                <thead>
                  <tr className="border-b text-left text-muted-foreground">
                    <th className="py-2 pr-3 font-medium">{t("stockAnalyses.date")}</th>
                    <th className="py-2 pr-3 font-medium">{t("stockAnalyses.item")}</th>
                    <th className="py-2 pr-3 font-medium">{t("stockAnalyses.workOrder")}</th>
                    <th className="py-2 pr-3 font-medium">{t("stockAnalyses.missing")}</th>
                    <th className="py-2 font-medium">{t("stockAnalyses.servedLater")}</th>
                  </tr>
                </thead>
                <tbody>
                  {data.stockouts.map((row) => (
                    <tr key={`${row.item}-${row.occurred_at}`} className="border-b">
                      <td className="py-2 pr-3">{when(row.occurred_at)}</td>
                      <td className="py-2 pr-3">
                        <Link
                          to="/items/$itemId"
                          params={{ itemId: row.item }}
                          className="font-mono underline-offset-2 hover:underline"
                        >
                          {row.item_code}
                        </Link>{" "}
                        {row.item_name}
                      </td>
                      <td className="py-2 pr-3 font-mono">{row.work_order_code || EMPTY}</td>
                      <td className="py-2 pr-3">
                        {Number(row.requested_qty) - Number(row.available_qty)}
                      </td>
                      <td className="py-2">
                        {row.served_later ? t("common.yes") : t("common.no")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </>
      )}
    </div>
  );
}

function ItemTable({
  label,
  rows,
  extraHeader,
}: {
  label: string;
  rows: { id: string; code: string; name: string; extra: string; value: string }[];
  extraHeader: string;
}) {
  const { t } = useTranslation();
  if (rows.length === 0)
    return <p className="text-sm text-muted-foreground">{t("stockAnalyses.none")}</p>;
  return (
    <table className="w-full max-w-4xl text-sm" aria-label={label}>
      <thead>
        <tr className="border-b text-left text-muted-foreground">
          <th className="py-2 pr-3 font-medium">{t("stockAnalyses.item")}</th>
          <th className="py-2 pr-3 font-medium">{extraHeader}</th>
          <th className="py-2 font-medium">{t("stockAnalyses.value")}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.id} className="border-b">
            <td className="py-2 pr-3">
              <Link
                to="/items/$itemId"
                params={{ itemId: row.id }}
                className="font-mono underline-offset-2 hover:underline"
              >
                {row.code}
              </Link>{" "}
              {row.name}
            </td>
            <td className="py-2 pr-3">{row.extra}</td>
            <td className="py-2 tabular-nums">{row.value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
