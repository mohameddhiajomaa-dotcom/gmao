import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { PERIOD_PRESETS, periodRange, type PeriodPreset } from "@/features/kpis/api";
import { useFailureAnalysis } from "@/features/kpis/failures-api";
import { FailurePareto } from "@/features/kpis/FailurePareto";
import { formatHours } from "@/features/kpis/format";
import { formatDay } from "@/lib/format";
import type { Asset } from "./api";

/** Fiche machine › Défaillances (bloc 1.2) : pannes et défaillances, Pareto par mode. */
export function FailuresTab({ asset }: { asset: Asset }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const [preset, setPreset] = useState<PeriodPreset>("last12m");
  const { data } = useFailureAnalysis({
    asset: asset.id,
    includeComponents: true,
    ...periodRange(preset),
  });
  return (
    <div className="grid gap-6">
      <div className="grid w-fit gap-1">
        <Label htmlFor="asset-failures-period">{t("kpis.period")}</Label>
        <NativeSelect
          id="asset-failures-period"
          value={preset}
          onChange={(event) => setPreset(event.target.value as PeriodPreset)}
        >
          {PERIOD_PRESETS.map((value) => (
            <NativeSelectOption key={value} value={value}>
              {t(`kpis.presets.${value}`)}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </div>
      {!data ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : (
        <>
          <FailurePareto data={data} />
          <section className="grid gap-2">
            <h2 className="text-lg font-semibold">{t("failures.history")}</h2>
            {data.rows.length === 0 ? (
              <p className="text-sm text-muted-foreground">{t("failures.noFailure")}</p>
            ) : (
              <div className="overflow-x-auto">
                <table aria-label={t("failures.history")} className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-left text-muted-foreground">
                      <th className="p-2 font-normal">{t("failures.date")}</th>
                      <th className="p-2 font-normal">{t("failures.workOrder")}</th>
                      <th className="p-2 font-normal">{t("failures.symptom")}</th>
                      <th className="p-2 font-normal">{t("failures.mode")}</th>
                      <th className="p-2 font-normal">{t("failures.cause")}</th>
                      <th className="p-2 font-normal">{t("failures.remedy")}</th>
                      <th className="p-2 text-right font-normal">{t("failures.downtime")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.rows.map((row) => (
                      <tr key={row.work_order} className="border-b align-top last:border-0">
                        <td className="p-2 whitespace-nowrap">
                          {formatDay(row.occurred_at.slice(0, 10), language)}
                        </td>
                        <td className="p-2">
                          <Link
                            to="/work-orders/$workOrderId"
                            params={{ workOrderId: row.work_order }}
                            className="font-mono underline-offset-2 hover:underline"
                          >
                            {row.code}
                          </Link>
                          <span className="block text-xs text-muted-foreground">
                            {row.target_code}
                            {row.component_code && ` · ${row.component_code}`}
                          </span>
                          {!["CLOSED", "COMPLETED"].includes(row.state) && (
                            <Badge variant="outline" className="mt-1">
                              {t("failures.ongoing")}
                            </Badge>
                          )}
                        </td>
                        <td className="p-2">{row.symptom || "—"}</td>
                        <td className="p-2">
                          {row.to_classify ? (
                            <>
                              <Badge variant="outline">{t("failures.pending")}</Badge>
                              <span className="mt-1 block text-xs italic">{row.observed}</span>
                            </>
                          ) : (
                            row.mode || "—"
                          )}
                        </td>
                        <td className="p-2">{row.cause || "—"}</td>
                        <td className="p-2">{row.remedy || "—"}</td>
                        <td className="p-2 text-right tabular-nums">
                          {row.downtime_hours ? formatHours(row.downtime_hours, language) : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
