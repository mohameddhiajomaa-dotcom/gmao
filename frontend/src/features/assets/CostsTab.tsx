import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import {
  PERIOD_PRESETS,
  periodRange,
  useCostsByMonth,
  useKpiSummary,
  type PeriodPreset,
} from "@/features/kpis/api";
import { CostsChart } from "@/features/kpis/CostsChart";
import { formatMoney, formatRatio } from "@/features/kpis/format";
import { useMe } from "@/lib/auth/session";
import type { Asset } from "./api";

/** Coûts de l'actif par mois (règle 3 : avec ses composants par défaut), perte de production à
 *  part, ratio coût / valeur de remplacement sur 12 mois. */
export function CostsTab({ asset }: { asset: Asset }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const currency = me?.organisation?.currency ?? "TND";
  const [preset, setPreset] = useState<PeriodPreset>("last12m");
  const [includeComponents, setIncludeComponents] = useState(true);
  const filters = { asset: asset.id, includeComponents, ...periodRange(preset) };
  const { data: summary } = useKpiSummary(filters);
  const { data: rows } = useCostsByMonth(filters);
  const isMachine = asset.node_type === "MACHINE";
  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-end gap-4">
        <div className="grid gap-1">
          <Label htmlFor="asset-costs-period">{t("kpis.period")}</Label>
          <NativeSelect
            id="asset-costs-period"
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
        <div className="flex items-center gap-2 pb-2">
          <Checkbox
            id="asset-costs-components"
            checked={includeComponents}
            onCheckedChange={(checked) => setIncludeComponents(checked === true)}
          />
          <Label htmlFor="asset-costs-components">{t("kpis.includeComponents")}</Label>
        </div>
      </div>
      {summary && (
        <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {summary.labor_cost_visible
            ? (["labor", "parts", "services", "total"] as const).map((key) => (
                <div key={key} className="grid gap-1 rounded-lg border p-3">
                  <dt className="text-sm text-muted-foreground">{t(`kpis.cost.${key}`)}</dt>
                  <dd className="font-semibold tabular-nums">
                    {formatMoney(summary.costs[key], language, currency)}
                  </dd>
                </div>
              ))
            : (["parts", "services"] as const).map((key) => (
                <div key={key} className="grid gap-1 rounded-lg border p-3">
                  <dt className="text-sm text-muted-foreground">{t(`kpis.cost.${key}`)}</dt>
                  <dd className="font-semibold tabular-nums">
                    {formatMoney(summary.costs[key], language, currency)}
                  </dd>
                </div>
              ))}
          {!summary.labor_cost_visible && (
            <div className="grid gap-1 rounded-lg border p-3">
              <dt className="text-sm text-muted-foreground">{t("kpis.cost.totalWithoutLabor")}</dt>
              <dd className="font-semibold tabular-nums">
                {formatMoney(
                  Number(summary.costs.parts) + Number(summary.costs.services),
                  language,
                  currency,
                )}
              </dd>
            </div>
          )}
          <div className="grid gap-1 rounded-lg border border-dashed p-3">
            <dt className="text-sm text-muted-foreground">{t("kpis.productionLoss")}</dt>
            <dd className="font-semibold tabular-nums">
              {formatMoney(summary.costs.production_loss, language, currency)}
            </dd>
          </div>
          {isMachine && (
            <div className="grid gap-1 rounded-lg border p-3">
              <dt className="text-sm text-muted-foreground">{t("kpis.replacementRatio")}</dt>
              <dd className="font-semibold tabular-nums">
                {formatRatio(summary.replacement_ratio, language)}
              </dd>
            </div>
          )}
        </dl>
      )}
      {rows ? (
        <CostsChart rows={rows} />
      ) : (
        <p className="text-muted-foreground">{t("common.loading")}</p>
      )}
    </div>
  );
}
