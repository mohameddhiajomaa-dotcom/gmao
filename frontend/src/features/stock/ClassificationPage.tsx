import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { formatTimestamp } from "@/features/audit/format";
import { formatAmount } from "@/features/kpis/format";
import { errorMessage } from "@/features/purchasing/messages";
import { useOrgPermission } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { cn } from "@/lib/utils";
import { useDebouncedValue } from "@/lib/use-debounced";
import {
  CLASSIFICATION_PAGE_SIZE,
  FREQUENCIES,
  IMPORTANCES,
  REGULARITIES,
  useClassificationMatrix,
  useClassifications,
  useConfirmPolicies,
  useRecomputeClassification,
  type ClassificationFilters,
  type ClassificationMatrix,
  type ItemClassification,
} from "./classification-api";

/** Classification multicritère des pièces de rechange : tuiles de synthèse, puis deux onglets —
 * « Vue d'ensemble » (matrice importance × régularité, fréquence de mouvement) et « Liste des
 * pièces » (filtres, confirmation des politiques proposées). Un clic sur une tuile ou une case
 * filtre la liste et l'ouvre. */
export function ClassificationPage() {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const canRecompute = useOrgPermission("inventory.change_itemscoring");
  const canConfirm = useOrgPermission("inventory.set_supply_policy");
  const [filters, setFilters] = useState<ClassificationFilters>({});
  const [selected, setSelected] = useState<string[]>([]);
  const [tab, setTab] = useState<"overview" | "list">("overview");
  const { data: matrix } = useClassificationMatrix();
  const search = useDebouncedValue(filters.search ?? "");
  const { data: list } = useClassifications({ ...filters, search: search || undefined });
  const recompute = useRecomputeClassification();
  const confirm = useConfirmPolicies();
  const rows = list?.results ?? [];
  const page = filters.page ?? 1;

  function update(changes: ClassificationFilters) {
    setFilters({ ...filters, ...changes, page: 1 });
    setSelected([]);
  }

  /** Filtre depuis une tuile ou la matrice : la liste s'ouvre avec ce seul filtre. */
  function focus(changes: ClassificationFilters) {
    setFilters({ ...changes, page: 1 });
    setSelected([]);
    setTab("list");
  }

  async function onRecompute() {
    try {
      const counts = await recompute.mutateAsync();
      toast.success(t("classification.recomputed", { count: counts.items }));
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  async function onConfirm() {
    try {
      const result = await confirm.mutateAsync(selected);
      toast.success(t("classification.confirmed", { count: result.confirmed }));
      setSelected([]);
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">{t("classification.title")}</h1>
          <p className="max-w-3xl text-sm text-muted-foreground">{t("classification.subtitle")}</p>
          <p className="text-xs text-muted-foreground">
            {matrix?.computed_at
              ? t("classification.computedAt", {
                  date: formatTimestamp(matrix.computed_at, language, timeZone),
                })
              : t("classification.neverComputed")}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" asChild>
            <Link to="/stock/classification/weights">{t("classification.weightsLink")}</Link>
          </Button>
          {canRecompute && (
            <Button disabled={recompute.isPending} onClick={() => void onRecompute()}>
              {t("classification.recompute")}
            </Button>
          )}
        </div>
      </div>

      {matrix && <SummaryTiles matrix={matrix} onPick={focus} />}

      <Tabs value={tab} onValueChange={(value) => setTab(value as "overview" | "list")}>
        <TabsList>
          <TabsTrigger value="overview">{t("classification.tabs.overview")}</TabsTrigger>
          <TabsTrigger value="list">{t("classification.tabs.list")}</TabsTrigger>
        </TabsList>
        <TabsContent value="overview" className="pt-4">
          {matrix && (
            <div className="grid gap-6 lg:grid-cols-[1fr_18rem]">
              <ImportanceMatrix
                matrix={matrix}
                filters={filters}
                language={language}
                onPick={(importance, xyz) => focus({ importance, xyz })}
              />
              <FrequencyTable
                matrix={matrix}
                active={filters.fsn}
                language={language}
                onPick={(fsn) => focus({ fsn })}
              />
            </div>
          )}
        </TabsContent>
        <TabsContent value="list" className="pt-4">
          <section className="grid gap-3">
            <div className="flex flex-wrap items-end gap-3">
              <FilterSelect
                id="classification-importance"
                label={t("classification.filters.importance")}
                value={filters.importance}
                options={IMPORTANCES.map((code) => [code, t(`classification.importance.${code}`)])}
                onChange={(importance) => update({ importance })}
              />
              <FilterSelect
                id="classification-xyz"
                label={t("classification.filters.xyz")}
                value={filters.xyz}
                options={REGULARITIES.map((code) => [
                  code,
                  `${code} — ${t(`classification.xyz.${code}`)}`,
                ])}
                onChange={(xyz) => update({ xyz })}
              />
              <FilterSelect
                id="classification-fsn"
                label={t("classification.filters.fsn")}
                value={filters.fsn}
                options={FREQUENCIES.map((code) => [
                  code,
                  `${code} — ${t(`classification.fsn.${code}`)}`,
                ])}
                onChange={(fsn) => update({ fsn })}
              />
              <div className="grid gap-1">
                <label htmlFor="classification-search" className="text-sm font-medium">
                  {t("classification.filters.search")}
                </label>
                <Input
                  id="classification-search"
                  className="w-56"
                  value={filters.search ?? ""}
                  onChange={(event) => update({ search: event.target.value })}
                />
              </div>
              <label className="flex items-center gap-2 pb-2 text-sm">
                <input
                  type="checkbox"
                  checked={Boolean(filters.toConfirm)}
                  onChange={(event) => update({ toConfirm: event.target.checked })}
                />
                {t("classification.filters.toConfirm")}
              </label>
              <Button
                variant="ghost"
                onClick={() => {
                  setFilters({});
                  setSelected([]);
                }}
              >
                {t("classification.filters.clear")}
              </Button>
              {canConfirm && (
                <Button
                  className="ml-auto"
                  disabled={selected.length === 0 || confirm.isPending}
                  onClick={() => void onConfirm()}
                >
                  {t("classification.confirm", { count: selected.length })}
                </Button>
              )}
            </div>
            <ClassificationTable
              rows={rows}
              selectable={canConfirm}
              selected={selected}
              onSelect={setSelected}
            />
            {(list?.count ?? 0) > CLASSIFICATION_PAGE_SIZE && (
              <div className="flex items-center justify-end gap-2 text-sm">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={!list?.previous}
                  onClick={() => {
                    setSelected([]); // audit, défaut 81
                    setFilters({ ...filters, page: page - 1 });
                  }}
                >
                  {t("classification.previous")}
                </Button>
                <span className="tabular-nums">
                  {t("classification.page", {
                    page,
                    pages: Math.ceil((list?.count ?? 0) / CLASSIFICATION_PAGE_SIZE),
                  })}
                </span>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={!list?.next}
                  onClick={() => {
                    setSelected([]);
                    setFilters({ ...filters, page: page + 1 });
                  }}
                >
                  {t("classification.next")}
                </Button>
              </div>
            )}
          </section>
        </TabsContent>
      </Tabs>
    </div>
  );
}

function SummaryTiles({
  matrix,
  onPick,
}: {
  matrix: ClassificationMatrix;
  onPick: (filters: ClassificationFilters) => void;
}) {
  const { t } = useTranslation();
  const tile =
    "grid min-w-28 gap-0.5 rounded-lg border bg-card px-4 py-3 text-left shadow-xs transition-colors";
  return (
    <ul aria-label={t("classification.summary")} className="flex flex-wrap gap-3">
      <li className={tile}>
        <span className="text-xs text-muted-foreground">{t("classification.tiles.total")}</span>
        <span className="text-2xl font-semibold tabular-nums">{matrix.items}</span>
      </li>
      {IMPORTANCES.map((code) => (
        <li key={code}>
          <button
            type="button"
            className={cn(tile, "hover:bg-accent")}
            onClick={() => onPick({ importance: code })}
          >
            <span className="text-xs text-muted-foreground">
              {t("classification.tiles.importance", { code })}
            </span>
            <span className="text-2xl font-semibold tabular-nums">
              {matrix.importance[code as keyof ClassificationMatrix["importance"]]}
            </span>
          </button>
        </li>
      ))}
      <li>
        <button
          type="button"
          className={cn(tile, "hover:bg-accent")}
          onClick={() => onPick({ toConfirm: true })}
        >
          <span className="text-xs text-muted-foreground">
            {t("classification.tiles.toConfirm")}
          </span>
          <span className="text-2xl font-semibold tabular-nums">{matrix.to_confirm}</span>
        </button>
      </li>
      <li className={cn(tile, "min-w-56")}>
        <span className="text-xs text-muted-foreground">{t("classification.tiles.policies")}</span>
        <span className="flex flex-wrap gap-1 pt-1">
          {(Object.entries(matrix.policies) as [string, number][])
            .filter(([, count]) => count > 0)
            .map(([policy, count]) => (
              <Badge key={policy} variant="outline" className="gap-1">
                {t(`classification.policies.${policy}`)}
                <span className="tabular-nums font-semibold">{count}</span>
              </Badge>
            ))}
        </span>
      </li>
    </ul>
  );
}

function FilterSelect({
  id,
  label,
  value,
  options,
  onChange,
}: {
  id: string;
  label: string;
  value: string | undefined;
  options: [string, string][];
  onChange: (value: string | undefined) => void;
}) {
  const { t } = useTranslation();
  return (
    <div className="grid gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <NativeSelect
        id={id}
        value={value ?? ""}
        onChange={(event) => onChange(event.target.value || undefined)}
      >
        <NativeSelectOption value="">{t("classification.filters.all")}</NativeSelectOption>
        {options.map(([code, text]) => (
          <NativeSelectOption key={code} value={code}>
            {text}
          </NativeSelectOption>
        ))}
      </NativeSelect>
    </div>
  );
}

function ImportanceMatrix({
  matrix,
  filters,
  language,
  onPick,
}: {
  matrix: ClassificationMatrix;
  filters: ClassificationFilters;
  language: string;
  onPick: (importance: string, xyz: string) => void;
}) {
  const { t } = useTranslation();
  const cell = (importance: string, xyz: string) =>
    matrix.cells.find((row) => row.importance === importance && row.xyz === xyz);
  return (
    <section className="grid gap-2">
      <h2 className="text-lg font-semibold">{t("classification.matrix")}</h2>
      <p className="text-sm text-muted-foreground">{t("classification.matrixHint")}</p>
      <table className="w-full table-fixed text-sm" aria-label={t("classification.matrix")}>
        <thead>
          <tr className="text-left text-muted-foreground">
            <th className="w-28 py-1 font-medium" />
            {REGULARITIES.map((xyz) => (
              <th key={xyz} className="py-1 font-medium">
                {xyz} — {t(`classification.xyz.${xyz}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {IMPORTANCES.map((importance) => (
            <tr key={importance}>
              <th className="py-1 text-left font-medium">
                {t(`classification.importance.${importance}`)}
              </th>
              {REGULARITIES.map((xyz) => {
                const data = cell(importance, xyz);
                const active = filters.importance === importance && filters.xyz === xyz;
                return (
                  <td key={xyz} className="p-1">
                    <button
                      type="button"
                      aria-pressed={active}
                      onClick={() => onPick(importance, xyz)}
                      className={cn(
                        "grid w-full gap-0.5 rounded-md border p-2 text-left hover:bg-muted",
                        active && "border-primary bg-primary/10",
                      )}
                    >
                      <span className="text-xs text-muted-foreground">
                        {importance}-{xyz}
                      </span>
                      <span className="text-lg font-semibold tabular-nums">{data?.items ?? 0}</span>
                      <span className="text-xs tabular-nums text-muted-foreground">
                        {formatAmount(data?.value ?? 0, language)}
                      </span>
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function FrequencyTable({
  matrix,
  active,
  language,
  onPick,
}: {
  matrix: ClassificationMatrix;
  active: string | undefined;
  language: string;
  onPick: (fsn: string) => void;
}) {
  const { t } = useTranslation();
  return (
    <section className="grid content-start gap-2">
      <h2 className="text-lg font-semibold">{t("classification.frequency")}</h2>
      <table className="w-full text-sm" aria-label={t("classification.frequency")}>
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            <th className="py-1 font-medium">{t("classification.columns.fsn")}</th>
            <th className="py-1 text-right font-medium">{t("classification.columns.items")}</th>
            <th className="py-1 text-right font-medium">{t("classification.columns.value")}</th>
          </tr>
        </thead>
        <tbody>
          {matrix.fsn.map((row) => (
            <tr key={row.fsn} className="border-b">
              <td className="py-1">
                <button
                  type="button"
                  aria-pressed={active === row.fsn}
                  className={cn("hover:underline", active === row.fsn && "font-semibold")}
                  onClick={() => onPick(row.fsn)}
                >
                  {row.fsn} — {t(`classification.fsn.${row.fsn}`)}
                </button>
              </td>
              <td className="py-1 text-right tabular-nums">{row.items}</td>
              <td className="py-1 text-right tabular-nums">{formatAmount(row.value, language)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function ClassificationTable({
  rows,
  selectable,
  selected,
  onSelect,
}: {
  rows: ItemClassification[];
  selectable: boolean;
  selected: string[];
  onSelect: (items: string[]) => void;
}) {
  const { t } = useTranslation();
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("classification.empty")}</p>;
  }
  const all = rows.length > 0 && rows.every((row) => selected.includes(row.item));
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" aria-label={t("classification.table")}>
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            {selectable && (
              <th className="py-1 pr-2">
                <input
                  type="checkbox"
                  aria-label={t("classification.selectAll")}
                  checked={all}
                  onChange={(event) =>
                    onSelect(event.target.checked ? rows.map((row) => row.item) : [])
                  }
                />
              </th>
            )}
            <th className="py-1 pr-3 font-medium">{t("classification.columns.code")}</th>
            <th className="py-1 pr-3 font-medium">{t("classification.columns.name")}</th>
            <th className="py-1 pr-3 font-medium">{t("classification.columns.criticality")}</th>
            <th className="py-1 pr-3 text-right font-medium">
              {t("classification.columns.score")}
            </th>
            <th className="py-1 pr-3 font-medium">{t("classification.columns.segment")}</th>
            <th className="py-1 pr-3 font-medium">{t("classification.columns.proposed")}</th>
            <th className="py-1 pr-3 font-medium">{t("classification.columns.chosen")}</th>
            <th className="py-1 pr-3 text-right font-medium">
              {t("classification.columns.count")}
            </th>
            <th className="py-1 font-medium">{t("classification.columns.reason")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="border-b align-top">
              {selectable && (
                <td className="py-1 pr-2">
                  <input
                    type="checkbox"
                    aria-label={t("classification.select", { code: row.item_code })}
                    checked={selected.includes(row.item)}
                    onChange={(event) =>
                      onSelect(
                        event.target.checked
                          ? [...selected, row.item]
                          : selected.filter((id) => id !== row.item),
                      )
                    }
                  />
                </td>
              )}
              <td className="py-1 pr-3 font-mono">
                <Link to="/items/$itemId" params={{ itemId: row.item }} className="hover:underline">
                  {row.item_code}
                </Link>
              </td>
              <td className="py-1 pr-3">{row.item_name}</td>
              <td className="py-1 pr-3">{t(`items.criticalities.${row.criticality}`)}</td>
              <td className="py-1 pr-3 text-right tabular-nums">
                {Math.round(Number(row.score) * 100)}
              </td>
              <td className="py-1 pr-3 font-mono">{row.segment}</td>
              <td className="py-1 pr-3">
                {row.proposed_policy ? t(`classification.policies.${row.proposed_policy}`) : "—"}
              </td>
              <td className="py-1 pr-3">
                {row.supply_policy ? (
                  t(`classification.policies.${row.supply_policy}`)
                ) : (
                  <span className="text-muted-foreground">
                    {t("classification.followsProposal")}
                  </span>
                )}
              </td>
              <td className="py-1 pr-3 text-right tabular-nums">
                {t("classification.days", {
                  count: row.count_frequency_days ?? row.proposed_count_days ?? 0,
                })}
              </td>
              <td className="max-w-xs truncate py-1 text-muted-foreground" title={row.reason}>
                {row.reason}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
