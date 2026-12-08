import { Link, useNavigate } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { PageHeader } from "@/components/page/PageHeader";
import { RowActions } from "@/components/page/RowActions";
import { StatTiles } from "@/components/page/StatTiles";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useSupplyRisks, type RiskRow, type SupplyRisks } from "@/features/stock/replenishment-api";
import { usePermission } from "@/lib/auth/permissions";

type Section = keyof SupplyRisks;
const SECTIONS: Section[] = ["single_source", "no_approved_supplier", "long_lead_time"];

/** Une pièce et tous ses risques (une pièce peut cumuler les trois listes). */
type Merged = {
  row: RiskRow;
  risks: Section[];
  leadTime: number | null;
  suppliers: number | null;
};

function merge(data: SupplyRisks | undefined): Merged[] {
  const byItem = new Map<string, Merged>();
  for (const section of SECTIONS)
    for (const row of data?.[section] ?? []) {
      const entry = byItem.get(row.item) ?? { row, risks: [], leadTime: null, suppliers: null };
      entry.risks.push(section);
      if (section === "long_lead_time") entry.leadTime = row.lead_time_days ?? null;
      if (section === "no_approved_supplier") entry.suppliers = row.suppliers ?? 0;
      if (!entry.row.supplier_name && row.supplier_name) entry.row = { ...entry.row, ...row };
      byItem.set(row.item, entry);
    }
  return [...byItem.values()].sort(
    (a, b) => b.risks.length - a.risks.length || a.row.item_code.localeCompare(b.row.item_code),
  );
}

const norm = (value: string) => value.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

/** Risques d'approvisionnement (règle 11) : pièces vitales à source unique, sans fournisseur
 * agréé, délais longs (> 60 jours). Bloc 5.2 (E65) : trois tuiles qui filtrent un tableau unique,
 * une pastille par risque, recherche et criticité. */
export function SupplyRisksPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const canRequestPrices = usePermission("purchasing.add_rfq");
  const { data, isPending } = useSupplyRisks();
  const [risk, setRisk] = useState<Section | "">("");
  const [criticality, setCriticality] = useState("");
  const [search, setSearch] = useState("");
  const rows = useMemo(() => merge(data), [data]);
  const criticalities = [...new Set(rows.map((entry) => entry.row.criticality))].sort();
  const visible = rows
    .filter((entry) => !risk || entry.risks.includes(risk))
    .filter((entry) => !criticality || entry.row.criticality === criticality)
    .filter(
      (entry) =>
        !search ||
        norm(
          `${entry.row.item_code} ${entry.row.item_name} ${entry.row.supplier_name ?? ""}`,
        ).includes(norm(search)),
    );

  return (
    <div className="grid gap-4">
      <PageHeader title={t("risks.title")} description={t("risks.subtitle")} />
      <StatTiles
        tiles={SECTIONS.map((section) => {
          const count = data?.[section].length;
          return {
            id: section,
            label: t(`risks.sections.${section}`),
            value: count ?? "…",
            hint: t(`risks.hints.${section}`),
            tone: count ? ("red" as const) : ("green" as const),
            active: risk === section,
            onClick: () => setRisk(risk === section ? "" : section),
          };
        })}
      />
      <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-card p-3">
        <Input
          type="search"
          className="h-9 w-64"
          aria-label={t("common.search")}
          placeholder={`${t("common.search")}…`}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <NativeSelect
          aria-label={t("risks.criticality")}
          value={criticality}
          onChange={(event) => setCriticality(event.target.value)}
        >
          <NativeSelectOption value="">{t("risks.allCriticalities")}</NativeSelectOption>
          {criticalities.map((value) => (
            <NativeSelectOption key={value} value={value}>
              {t(`items.criticalities.${value}`)}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <span role="status" className="ml-auto text-sm font-medium">
          {t("risks.shown", { count: visible.length })}
        </span>
      </div>
      {isPending || !data ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : visible.length === 0 ? (
        <p className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">
          {t("risks.none")}
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full text-sm" aria-label={t("risks.title")}>
            <thead className="bg-muted/40">
              <tr className="text-left text-muted-foreground">
                <th className="px-3 py-2 font-medium">{t("risks.item")}</th>
                <th className="px-3 py-2 font-medium">{t("risks.criticality")}</th>
                <th className="px-3 py-2 font-medium">{t("risks.risks")}</th>
                <th className="px-3 py-2 font-medium">{t("risks.supplier")}</th>
                <th className="px-3 py-2 font-medium" />
              </tr>
            </thead>
            <tbody>
              {visible.map(({ row, risks, leadTime, suppliers }) => (
                <tr key={row.item} className="border-t">
                  <td className="px-3 py-2">
                    <span className="grid leading-tight">
                      <Link
                        to="/items/$itemId"
                        params={{ itemId: row.item }}
                        className="font-medium underline-offset-4 hover:underline"
                      >
                        {row.item_name}
                      </Link>
                      <span className="font-mono text-xs text-muted-foreground">
                        {row.item_code}
                      </span>
                    </span>
                  </td>
                  <td className="px-3 py-2">
                    <span className="flex flex-wrap items-center gap-1">
                      {t(`items.criticalities.${row.criticality}`)}
                      {row.is_strategic && <Badge variant="outline">{t("risks.strategic")}</Badge>}
                    </span>
                  </td>
                  <td className="px-3 py-2">
                    <span className="flex flex-wrap gap-1">
                      {risks.map((section) => (
                        <Badge key={section} variant="destructive">
                          {t(`risks.badges.${section}`)}
                          {section === "long_lead_time" &&
                            leadTime !== null &&
                            ` · ${t("risks.days", { count: leadTime })}`}
                          {section === "no_approved_supplier" &&
                            suppliers !== null &&
                            ` · ${t("risks.suppliersCount", { count: suppliers })}`}
                        </Badge>
                      ))}
                    </span>
                  </td>
                  <td className="px-3 py-2">
                    <span className="flex flex-wrap items-center gap-1">
                      {row.supplier_name ?? "—"}
                      {row.is_import && <Badge variant="outline">{t("risks.import")}</Badge>}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-right">
                    <RowActions
                      label={t("risks.actionsOf", { code: row.item_code })}
                      items={[
                        {
                          label: t("risks.openSuppliers"),
                          onSelect: () =>
                            void navigate({
                              to: "/items/$itemId",
                              params: { itemId: row.item },
                              search: { tab: "purchasing" },
                            }),
                        },
                        ...(canRequestPrices
                          ? [
                              {
                                label: t("purchasing.rfqs.fromRisk"),
                                onSelect: () =>
                                  void navigate({
                                    to: "/purchasing/rfqs",
                                    search: { new: "1", item: row.item },
                                  }),
                              },
                            ]
                          : []),
                      ]}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
