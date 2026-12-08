import { Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { AssetPicker } from "@/features/assets/AssetPicker";
import { useAsset } from "@/features/assets/api";
import { useSiteLocations } from "@/features/locations/api";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import {
  PERIOD_PRESETS,
  periodRange,
  useCostBreakdown,
  useComponentTypes,
  useCostsByMonth,
  useFailureParetoBy,
  useKpiSummary,
  useTopAssets,
  type CostBreakdownRow,
  type KpiFilters,
  type PeriodPreset,
  type TopAssetSort,
} from "./api";
import { SortableTable } from "@/components/data-table/SortableTable";
import { ComponentTypesTable } from "./ComponentTypesTable";
import { CostsChart } from "./CostsChart";
import { formatHours, formatMoney } from "./format";
import { useFailureAnalysis } from "./failures-api";
import { FailurePareto } from "./FailurePareto";
import { KpiCards } from "./KpiCards";
import { MachinePareto } from "./MachinePareto";
import { TeamIndicators } from "@/features/timesheets/Indicators";
import { AdvancedCards } from "./AdvancedCards";
import { MyIndicators } from "./MyIndicators";

export type KpiSearch = {
  site?: string;
  location?: string;
  asset?: string;
  period?: PeriodPreset | "custom";
  from?: string;
  to?: string;
};

/** Indicateurs de base (SPEC 14, E34) : filtres site, période, ligne ou machine, gardés dans
 *  l'adresse ; la version complète (rapports, exports) arrive en phase 3. */
export function KpiPage({ search }: { search: KpiSearch }) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const [currentSite] = useCurrentSite();
  const language = i18n.resolvedLanguage ?? "fr";
  const currency = me?.organisation?.currency ?? "TND";
  const sites = (me?.sites ?? []).filter((site) => hasPerm(me, "work.view_workorder", site.id));
  const site =
    sites.find((row) => row.id === search.site)?.id ??
    sites.find((row) => row.id === currentSite)?.id ??
    sites[0]?.id;
  const period = search.period ?? "last12m";
  const range =
    period === "custom"
      ? { from: search.from, to: search.to }
      : periodRange(period as PeriodPreset);
  const filters: KpiFilters = {
    site,
    location: search.asset ? undefined : search.location,
    asset: search.asset,
    ...range,
  };
  const ready = Boolean(site);
  const { data: summary } = useKpiSummary(filters, ready);
  const { data: months } = useCostsByMonth(filters, ready);
  const [topSort, setTopSort] = useState<TopAssetSort>("failures");
  const [paretoBy, setParetoBy] = useState<"mode" | "machine" | "cost">("mode");
  const { data: top = [] } = useTopAssets(filters, 10, ready, topSort);
  const { data: failures } = useFailureAnalysis(filters, ready);
  const { data: machinePareto } = useFailureParetoBy(
    filters,
    paretoBy === "cost" ? "cost" : "machine",
    ready && paretoBy !== "mode",
  );
  const { data: componentTypes } = useComponentTypes(filters, ready);
  const breakdownBy = filters.location ? "machine" : "line";
  const { data: breakdown = [] } = useCostBreakdown(filters, breakdownBy, ready && !filters.asset);
  const { data: locations = [] } = useSiteLocations(site);
  const lines = locations.filter((row) => row.location_type === "LINE");
  const { data: selectedAsset } = useAsset(search.asset);

  const update = (patch: Partial<KpiSearch>) =>
    navigate({ to: "/indicators", search: (previous: KpiSearch) => ({ ...previous, ...patch }) });

  if (sites.length === 0) {
    return <p className="text-muted-foreground">{t("kpis.noSite")}</p>;
  }
  return (
    <div className="grid gap-6">
      <div className="grid gap-1">
        <h1 className="text-2xl font-semibold">{t("kpis.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("kpis.description")}</p>
      </div>
      <div className="flex flex-wrap items-end gap-4">
        <div className="grid gap-1">
          <Label htmlFor="kpi-site">{t("kpis.site")}</Label>
          <NativeSelect
            id="kpi-site"
            value={site}
            onChange={(event) =>
              update({ site: event.target.value, location: undefined, asset: undefined })
            }
          >
            {sites.map((row) => (
              <NativeSelectOption key={row.id} value={row.id}>
                {row.code} · {row.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        <div className="grid gap-1">
          <span className="text-sm font-medium">{t("kpis.period")}</span>
          <div
            id="kpi-period"
            role="group"
            aria-label={t("kpis.period")}
            className="flex flex-wrap gap-1"
          >
            {[...PERIOD_PRESETS, "custom" as const].map((value) => (
              <Button
                key={value}
                size="sm"
                variant={period === value ? "default" : "outline"}
                aria-pressed={period === value}
                onClick={() =>
                  update(
                    value === "custom"
                      ? { period: value, ...periodRange("last12m") }
                      : { period: value, from: undefined, to: undefined },
                  )
                }
              >
                {t(`kpis.presets.${value}`)}
              </Button>
            ))}
          </div>
        </div>
        {period === "custom" && (
          <>
            <div className="grid gap-1">
              <Label htmlFor="kpi-from">{t("kpis.from")}</Label>
              <Input
                id="kpi-from"
                type="date"
                value={search.from ?? ""}
                onChange={(event) => update({ from: event.target.value || undefined })}
              />
            </div>
            <div className="grid gap-1">
              <Label htmlFor="kpi-to">{t("kpis.to")}</Label>
              <Input
                id="kpi-to"
                type="date"
                value={search.to ?? ""}
                onChange={(event) => update({ to: event.target.value || undefined })}
              />
            </div>
          </>
        )}
        <div className="grid gap-1">
          <Label htmlFor="kpi-line">{t("kpis.line")}</Label>
          <NativeSelect
            id="kpi-line"
            value={filters.location ?? ""}
            disabled={Boolean(search.asset)}
            onChange={(event) =>
              update({ location: event.target.value || undefined, asset: undefined })
            }
          >
            <NativeSelectOption value="">{t("kpis.allLines")}</NativeSelectOption>
            {lines.map((row) => (
              <NativeSelectOption key={row.id} value={row.id}>
                {row.code} · {row.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        <div className="min-w-64">
          <AssetPicker
            id="kpi-asset"
            label={t("kpis.machine")}
            siteId={site}
            value={
              search.asset && selectedAsset
                ? { id: selectedAsset.id, code: selectedAsset.code, name: selectedAsset.name }
                : null
            }
            onChange={(asset) => update({ asset: asset?.id, location: undefined })}
          />
        </div>
      </div>

      {summary ? (
        <KpiCards summary={summary} showResponseTime />
      ) : (
        <p className="text-muted-foreground">{t("common.loading")}</p>
      )}
      <AdvancedCards filters={filters} enabled={ready} />

      <section className="grid content-start gap-3">
        <Tabs value={paretoBy} onValueChange={(value) => setParetoBy(value as typeof paretoBy)}>
          <TabsList aria-label={t("kpis.paretoOf")}>
            <TabsTrigger value="mode">{t("kpis.paretoModes.mode")}</TabsTrigger>
            <TabsTrigger value="machine">{t("kpis.paretoModes.machine")}</TabsTrigger>
            <TabsTrigger value="cost">{t("kpis.paretoModes.cost")}</TabsTrigger>
          </TabsList>
        </Tabs>
        {paretoBy === "mode"
          ? failures && <FailurePareto data={failures} />
          : machinePareto && <MachinePareto data={machinePareto} currency={currency} />}
      </section>

      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("kpis.componentTypes")}</h2>
        <p className="text-sm text-muted-foreground">{t("kpis.componentTypesHint")}</p>
        {componentTypes && <ComponentTypesTable rows={componentTypes} />}
      </section>

      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("kpis.costsByMonth")}</h2>
        {months && <CostsChart rows={months} />}
      </section>

      <div className="grid gap-6 xl:grid-cols-2">
        <section className="grid content-start gap-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold">{t("kpis.topAssets")}</h2>
            <NativeSelect
              aria-label={t("kpis.topSort")}
              value={topSort}
              onChange={(event) => setTopSort(event.target.value as TopAssetSort)}
            >
              {(["failures", "downtime", "cost"] as const).map((value) => (
                <NativeSelectOption key={value} value={value}>
                  {t(`kpis.topSorts.${value}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </div>
          {top.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("kpis.noFailure")}</p>
          ) : (
            <SortableTable
              label={t("kpis.topAssets")}
              rows={top}
              rowKey={(row) => row.asset_id}
              key={topSort}
              initialSort={{
                key: topSort === "downtime" ? "downtime" : topSort === "cost" ? "cost" : "failures",
                desc: true,
              }}
              columns={[
                {
                  key: "machine",
                  label: t("kpis.machine"),
                  value: (row) => row.code,
                  render: (row) => (
                    <Link
                      to="/assets/$assetId"
                      params={{ assetId: row.asset_id }}
                      className="underline-offset-2 hover:underline"
                    >
                      <span className="font-mono">{row.code}</span> · {row.name}
                    </Link>
                  ),
                },
                {
                  key: "failures",
                  label: t("kpis.failures"),
                  align: "right",
                  bar: true,
                  value: (row) => Number(row.failures),
                  render: (row) => row.failures,
                  footer: (rows) => rows.reduce((sum, row) => sum + Number(row.failures), 0),
                },
                {
                  key: "downtime",
                  label: t("kpis.downtimeColumn"),
                  align: "right",
                  value: (row) => Number(row.downtime_hours ?? 0),
                  render: (row) => formatHours(row.downtime_hours, language),
                  footer: (rows) =>
                    formatHours(
                      rows.reduce((sum, row) => sum + Number(row.downtime_hours ?? 0), 0),
                      language,
                    ),
                },
                {
                  key: "cost",
                  label: t("kpis.failureCost"),
                  align: "right",
                  value: (row) => Number(row.cost ?? 0),
                  render: (row) => formatMoney(row.cost, language, currency),
                },
                {
                  key: "criticality",
                  label: t("kpis.criticality"),
                  value: (row) => row.criticality ?? "",
                  render: (row) => row.criticality ?? "—",
                },
                {
                  key: "fmea",
                  label: t("kpis.fmeaMax"),
                  align: "right",
                  value: (row) => Number(row.fmea_max_criticality ?? 0),
                  render: (row) =>
                    row.fmea ? (
                      <Link
                        to="/reliability/fmeas/$fmeaId"
                        params={{ fmeaId: row.fmea }}
                        className="underline-offset-2 hover:underline"
                      >
                        {row.fmea_max_criticality ?? "—"}
                      </Link>
                    ) : (
                      (row.fmea_max_criticality ?? "—")
                    ),
                },
                {
                  key: "loss",
                  label: t("kpis.productionLoss"),
                  align: "right",
                  value: (row) => Number(row.production_loss ?? 0),
                  render: (row) => formatMoney(row.production_loss, language, currency),
                  footer: (rows) =>
                    formatMoney(
                      rows.reduce((sum, row) => sum + Number(row.production_loss ?? 0), 0),
                      language,
                      currency,
                    ),
                },
              ]}
            />
          )}
        </section>

        {!filters.asset && (
          <section className="grid content-start gap-2">
            <h2 className="text-lg font-semibold">
              {t(breakdownBy === "machine" ? "kpis.costsByMachine" : "kpis.costsByLine")}
            </h2>
            <Breakdown
              rows={breakdown}
              by={breakdownBy}
              onPickLine={(id) => update({ location: id, asset: undefined })}
              onPickMachine={(id) => update({ asset: id, location: undefined })}
            />
          </section>
        )}
      </div>
      <TeamIndicators />
      <MyIndicators />
    </div>
  );
}

/** Règle 3 : coûts par ligne (une ligne se choisit comme filtre) ou par machine de la ligne. */
function Breakdown({
  rows,
  by,
  onPickLine,
  onPickMachine,
}: {
  rows: CostBreakdownRow[];
  by: "line" | "machine";
  onPickLine: (id: string) => void;
  onPickMachine: (id: string) => void;
}) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const currency = me?.organisation?.currency ?? "TND";
  const title = t(by === "machine" ? "kpis.costsByMachine" : "kpis.costsByLine");
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("kpis.noCost")}</p>;
  }
  return (
    <SortableTable
      label={title}
      rows={rows}
      rowKey={(row) => row.id ?? "none"}
      initialSort={{ key: "total", desc: true }}
      columns={[
        {
          key: "name",
          label: t(by === "machine" ? "kpis.machine" : "kpis.line"),
          value: (row) => row.code ?? row.name,
          render: (row) => {
            const label = row.code ? `${row.code} · ${row.name}` : row.name;
            return row.id ? (
              <Button
                variant="link"
                className="h-auto p-0"
                onClick={() => (by === "machine" ? onPickMachine(row.id!) : onPickLine(row.id!))}
              >
                {label}
              </Button>
            ) : (
              <span className="text-muted-foreground">{label}</span>
            );
          },
        },
        {
          key: "total",
          label: t("kpis.cost.total"),
          align: "right",
          bar: true,
          value: (row) => Number(row.total ?? 0),
          render: (row) => formatMoney(row.total, language, currency),
          footer: (all) =>
            formatMoney(
              all.reduce((sum, row) => sum + Number(row.total ?? 0), 0),
              language,
              currency,
            ),
        },
        {
          key: "loss",
          label: t("kpis.productionLoss"),
          align: "right",
          value: (row) => Number(row.production_loss ?? 0),
          render: (row) => formatMoney(row.production_loss, language, currency),
          footer: (all) =>
            formatMoney(
              all.reduce((sum, row) => sum + Number(row.production_loss ?? 0), 0),
              language,
              currency,
            ),
        },
        {
          key: "orders",
          label: t("kpis.workOrdersColumn"),
          align: "right",
          value: (row) => Number(row.work_orders),
          render: (row) => row.work_orders,
          footer: (all) => all.reduce((sum, row) => sum + Number(row.work_orders), 0),
        },
      ]}
    />
  );
}
