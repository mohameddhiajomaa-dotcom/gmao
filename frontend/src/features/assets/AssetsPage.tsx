import { Link } from "@tanstack/react-router";
import type { ColumnDef } from "@tanstack/react-table";
import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { DataTable } from "@/components/data-table/DataTable";
import { ExportMenu } from "@/components/ExportMenu";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useAssetClasses } from "@/features/asset-classes/api";
import { useTemplates } from "@/features/machine-templates/api";
import { FilterBar } from "@/features/filters/FilterBar";
import { useListFilter, whereOf } from "@/features/filters/list-filter";
import type { ConditionTree } from "@/features/filters/types";
import { SavedViewMenu } from "@/features/saved-views/SavedViewMenu";
import { api } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import { assetStatusEnumValues, criticalityEnumValues } from "@/lib/api/schema";
import { usePermission } from "@/lib/auth/permissions";
import { useCurrentSite } from "@/lib/current-site";
import {
  downloadLabels,
  listQuery,
  useAssets,
  type Asset,
  type AssetListParams,
  type AssetStatus,
  type Criticality,
} from "./api";
import { AssetCreateDialog } from "./AssetCreateDialog";
import { AssetStatusBadge, CriticalityBadge } from "./labels";

const MAX_LABELS = 100;

export function AssetsPage() {
  const { t } = useTranslation();
  const [site] = useCurrentSite();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<AssetStatus | "">("");
  const [criticality, setCriticality] = useState<Criticality | "">("");
  const [assetClass, setAssetClass] = useState("");
  const [underWarranty, setUnderWarranty] = useState(false);
  const [template, setTemplate] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [creating, setCreating] = useState(false);
  const [printing, setPrinting] = useState(false);
  const filter = useListFilter("assets", site);
  const params: AssetListParams = {
    page,
    where: filter.where,
    search,
    site: site ?? undefined,
    status: status || undefined,
    criticality: criticality || undefined,
    assetClass: assetClass || undefined,
    underWarranty,
    template: template || undefined,
    nodeType: "MACHINE",
  };
  const { data, isPending } = useAssets(params);
  const { data: families = [] } = useAssetClasses("MACHINE_FAMILY");
  const { data: allTemplates = [] } = useTemplates();
  // Un choix par code de modèle (la dernière version) : le filtre couvre toutes les versions.
  const templateOptions = allTemplates.filter(
    (option, index) => allTemplates.findIndex((other) => other.code === option.code) === index,
  );
  const canCreate = usePermission("assets.add_asset");
  // Filtres courants (sans les valeurs vides), enregistrables en vue.
  const current = Object.fromEntries(
    Object.entries({ status, criticality, assetClass, search, underWarranty, template }).filter(
      ([, value]) => value,
    ),
  );
  const { fromView } = filter;
  const applyView = useCallback(
    (filters: Record<string, unknown>) => {
      fromView(filters);
      setStatus((filters.status as AssetStatus) ?? "");
      setCriticality((filters.criticality as Criticality) ?? "");
      setAssetClass((filters.assetClass as string) ?? "");
      setSearch((filters.search as string) ?? "");
      setUnderWarranty(filters.underWarranty === true);
      setTemplate((filters.template as string) ?? "");
      setPage(1);
    },
    [fromView],
  );
  const exportParams = Object.fromEntries(
    Object.entries(listQuery({ ...params, page: 1 }))
      .filter(([key]) => key !== "page")
      .map(([key, value]) => [key, value === undefined ? undefined : String(value)]),
  );

  async function printLabels() {
    setPrinting(true);
    try {
      await downloadLabels(selected);
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    } finally {
      setPrinting(false);
    }
  }

  const reset =
    <T,>(setter: (value: T) => void) =>
    (value: T) => {
      setter(value);
      setPage(1);
      setSelected([]); // des machines masquées ne restent pas choisies (audit, défaut 22)
    };

  const columns: ColumnDef<Asset>[] = [
    {
      accessorKey: "code",
      header: t("assets.code"),
      cell: (info) => <span className="font-mono">{info.getValue<string>()}</span>,
    },
    {
      accessorKey: "name",
      header: t("assets.name"),
      cell: ({ row }) => (
        <Link
          to="/assets/$assetId"
          params={{ assetId: row.original.id }}
          className="font-medium underline-offset-4 hover:underline"
        >
          {row.original.name}
        </Link>
      ),
    },
    { accessorKey: "asset_class_name", header: t("assets.family") },
    {
      id: "location",
      header: t("assets.location"),
      cell: ({ row }) => {
        const last = row.original.location_path.at(-1);
        return last ? (
          <span className="font-mono" title={last.name}>
            {last.code}
          </span>
        ) : (
          <span className="text-muted-foreground">{t("assets.notInstalled")}</span>
        );
      },
    },
    {
      accessorKey: "status",
      header: t("assets.status"),
      cell: ({ row }) => (
        <AssetStatusBadge status={row.original.status} reason={row.original.status_reason} />
      ),
    },
    {
      accessorKey: "criticality",
      header: t("assets.criticality"),
      cell: ({ row }) => <CriticalityBadge criticality={row.original.criticality} />,
    },
    { accessorKey: "manufacturer_name", header: t("assets.manufacturer") },
  ];

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("assets.title")}</h1>
        <div className="flex flex-wrap gap-2">
          {selected.length > 0 && (
            <Button
              variant="outline"
              disabled={printing || selected.length > MAX_LABELS}
              title={selected.length > MAX_LABELS ? t("assets.labelsLimit") : undefined}
              onClick={() => void printLabels()}
            >
              {t("assets.printLabels", { count: selected.length })}
            </Button>
          )}
          <ExportMenu path="/api/v1/assets/export/" name="machines" params={exportParams} />
          {canCreate && <Button onClick={() => setCreating(true)}>{t("assets.new")}</Button>}
        </div>
      </div>
      <SavedViewMenu
        resource="assets"
        current={filter.where ? { ...current, where: filter.tree } : current}
        onApply={applyView}
      />
      <FilterBar
        resource="assets"
        source={filter.source}
        tree={filter.tree}
        onChange={(tree) => {
          filter.setTree(tree);
          setPage(1);
        }}
        quickFields={["asset_class", "location", "criticality"]}
        count={t("filters.results", { count: data?.count ?? 0 })}
        preview={async (tree: ConditionTree) => {
          const { data: rows } = await api.GET("/api/v1/assets/", {
            params: { query: listQuery({ ...params, page: 1, where: whereOf(tree) }) },
          });
          return rows?.count ?? 0;
        }}
        applyDefault={false}
      />
      <div className="grid max-w-6xl items-end gap-4 sm:grid-cols-6">
        <Input
          type="search"
          aria-label={t("common.search")}
          placeholder={`${t("common.search")}…`}
          value={search}
          onChange={(event) => reset(setSearch)(event.target.value)}
        />
        <Field id="assets-status" label={t("assets.status")}>
          <NativeSelect
            id="assets-status"
            className="w-full"
            value={status}
            onChange={(event) => reset(setStatus)(event.target.value as AssetStatus | "")}
          >
            <NativeSelectOption value="">{t("assets.allStatuses")}</NativeSelectOption>
            {assetStatusEnumValues.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`assets.statuses.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field id="assets-criticality" label={t("assets.criticality")}>
          <NativeSelect
            id="assets-criticality"
            className="w-full"
            value={criticality}
            onChange={(event) => reset(setCriticality)(event.target.value as Criticality | "")}
          >
            <NativeSelectOption value="">{t("assets.allCriticalities")}</NativeSelectOption>
            {criticalityEnumValues.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {value}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field id="assets-family" label={t("assets.family")}>
          <NativeSelect
            id="assets-family"
            className="w-full"
            value={assetClass}
            onChange={(event) => reset(setAssetClass)(event.target.value)}
          >
            <NativeSelectOption value="">{t("assets.allFamilies")}</NativeSelectOption>
            {families.map((family) => (
              <NativeSelectOption key={family.id} value={family.id}>
                {family.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field id="assets-template" label={t("assets.templateOrigin")}>
          <NativeSelect
            id="assets-template"
            className="w-full"
            value={template}
            onChange={(event) => reset(setTemplate)(event.target.value)}
          >
            <NativeSelectOption value="">{t("assets.allTemplates")}</NativeSelectOption>
            {templateOptions.map((option) => (
              <NativeSelectOption key={option.id} value={option.id}>
                {option.code}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <div className="flex items-center gap-2 pb-2">
          <Checkbox
            id="assets-warranty"
            checked={underWarranty}
            onCheckedChange={(checked) => reset(setUnderWarranty)(checked === true)}
          />
          <Label htmlFor="assets-warranty">{t("assets.underWarranty")}</Label>
        </div>
      </div>
      <DataTable
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("assets.empty")}
        selection={{
          selected,
          onChange: setSelected,
          getRowId: (row) => row.id,
          rowLabel: (row) => row.code,
        }}
        pagination={
          data && {
            page,
            count: data.count,
            hasNext: Boolean(data.next),
            hasPrevious: Boolean(data.previous),
            onPageChange: setPage,
          }
        }
      />
      {creating && <AssetCreateDialog onOpenChange={setCreating} />}
    </div>
  );
}
