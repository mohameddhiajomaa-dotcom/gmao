import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  EMPTY_FILTERS,
  filterCount,
  useWidgetOptions,
  type FilterField,
  type WidgetFilterOptions,
  type WidgetFilters,
} from "./dashboard-api";

type ListField = "site" | "family" | "machine";
const LIST_KEY: Record<ListField, "sites" | "families" | "machines"> = {
  site: "sites",
  family: "families",
  machine: "machines",
};

function frenchDate(value: string | null): string {
  if (!value) return "…";
  const [year, month, day] = value.split("-");
  return `${day}/${month}/${year}`;
}

/** Ligne d'une liste à cocher : id et libellé (une machine garde « code — nom »). */
function rowsOf(options: WidgetFilterOptions | undefined, field: ListField, draft: WidgetFilters) {
  if (!options) return [];
  if (field === "site") return options.sites;
  if (field === "family") return options.families;
  return options.machines.filter(
    (row) =>
      (draft.sites.length === 0 || draft.sites.includes(row.site)) &&
      (draft.families.length === 0 || (row.family !== null && draft.families.includes(row.family))),
  );
}

/** Résumé « Choisi : Usine de Sfax · Presses · 3 derniers mois ». */
function summaryOf(
  options: WidgetFilterOptions | undefined,
  draft: WidgetFilters,
  t: (key: string, values?: Record<string, string>) => string,
): string {
  if (!options) return "";
  const names = (rows: { id: string; label: string }[], ids: string[]) =>
    rows.filter((row) => ids.includes(row.id)).map((row) => row.label);
  const parts = [
    names(options.sites, draft.sites).join(", "),
    names(options.families, draft.families).join(", "),
    names(options.machines, draft.machines)
      .map((label) => label.split(" — ")[0])
      .join(", "),
    draft.period === "custom"
      ? t("home.filter.between", { from: frenchDate(draft.from), to: frenchDate(draft.to) })
      : (options.periods.find((row) => row.code === draft.period)?.label ?? ""),
  ].filter(Boolean);
  return parts.length ? parts.join(" · ") : t("home.filter.nothing");
}

/** Bouton « ▼ Filtre » d'une carte et sa petite fenêtre : onglets par champ, cases à cocher,
 * « Effacer » et « Confirmer ». Rien n'est recalculé avant « Confirmer ». */
export function WidgetFilter({
  code,
  title,
  fields,
  filters,
  onConfirm,
}: {
  code: string;
  title: string;
  fields: FilterField[];
  filters: WidgetFilters;
  onConfirm: (filters: WidgetFilters) => void;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<WidgetFilters>(filters);
  const [tab, setTab] = useState<FilterField>(fields[0]);
  const [search, setSearch] = useState("");
  const { data: options } = useWidgetOptions(code, open);
  const count = filterCount(filters);
  const datesMissing =
    draft.period === "custom" && (!draft.from || !draft.to || draft.from > draft.to);

  function onOpenChange(next: boolean) {
    if (next) {
      setDraft(filters);
      setTab(fields[0]);
      setSearch("");
    }
    setOpen(next);
  }

  function confirm(next: WidgetFilters) {
    onConfirm(next);
    setOpen(false);
  }

  function toggle(field: ListField, id: string, checked: boolean) {
    const key = LIST_KEY[field];
    const current = draft[key];
    const next = {
      ...draft,
      [key]: checked ? [...current, id] : current.filter((value) => value !== id),
    };
    if (field !== "machine" && options) {
      // Une machine hors des sites et familles cochés n'est plus choisie (audit, défaut 65).
      const allowed = new Set(rowsOf(options, "machine", next).map((row) => row.id));
      next.machines = next.machines.filter((machine) => allowed.has(machine));
    }
    setDraft(next);
  }

  const listField = tab === "period" ? null : tab;
  const rows = listField ? rowsOf(options, listField, draft) : [];
  const shown = rows.filter((row) => row.label.toLowerCase().includes(search.toLowerCase()));
  const chosen = listField ? draft[LIST_KEY[listField]] : [];
  const allChecked = shown.length > 0 && shown.every((row) => chosen.includes(row.id));

  return (
    <Popover open={open} onOpenChange={onOpenChange}>
      <PopoverTrigger asChild>
        <Button size="sm" variant={count ? "default" : "outline"} className="h-7 gap-1 px-2">
          <ChevronDown className="size-3.5" aria-hidden />
          {count ? t("home.filter.buttonCount", { count }) : t("home.filter.button")}
        </Button>
      </PopoverTrigger>
      <PopoverContent aria-label={t("home.filter.dialog", { title })} className="grid gap-0">
        <Tabs
          value={tab}
          onValueChange={(value) => {
            setTab(value as FilterField);
            setSearch("");
          }}
        >
          <TabsList className="w-full rounded-b-none">
            {fields.map((field) => (
              <TabsTrigger key={field} value={field} className="flex-1 text-xs">
                {t(`home.filter.fields.${field}`)}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
        <div className="grid gap-2 p-3 text-sm">
          {!options ? (
            <p className="text-muted-foreground">{t("common.loading")}</p>
          ) : listField ? (
            <>
              <Input
                type="search"
                aria-label={t("home.filter.search")}
                placeholder={t("home.filter.search")}
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                className="h-8"
              />
              <div className="grid max-h-48 gap-1 overflow-y-auto">
                {shown.length === 0 ? (
                  <p className="text-muted-foreground">{t("home.filter.empty")}</p>
                ) : (
                  <>
                    <label className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={allChecked}
                        onChange={(event) => {
                          const key = LIST_KEY[listField];
                          const ids = shown.map((row) => row.id);
                          setDraft({
                            ...draft,
                            [key]: event.target.checked
                              ? [...new Set([...draft[key], ...ids])]
                              : draft[key].filter((id) => !ids.includes(id)),
                          });
                        }}
                      />
                      {t("home.filter.selectAll")}
                    </label>
                    {shown.map((row) => (
                      <label key={row.id} className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={chosen.includes(row.id)}
                          onChange={(event) => toggle(listField, row.id, event.target.checked)}
                        />
                        {row.label}
                      </label>
                    ))}
                  </>
                )}
              </div>
            </>
          ) : (
            <fieldset className="grid gap-1">
              <legend className="sr-only">{t("home.filter.fields.period")}</legend>
              {options.periods.map((row) => (
                <label key={row.code} className="flex items-center gap-2">
                  <input
                    type="radio"
                    name={`period-${code}`}
                    checked={draft.period === row.code}
                    onChange={() =>
                      setDraft({
                        ...draft,
                        period: row.code,
                        from: row.code === "custom" ? draft.from : null,
                        to: row.code === "custom" ? draft.to : null,
                      })
                    }
                  />
                  {row.label}
                </label>
              ))}
              {draft.period === "custom" && (
                <div className="grid grid-cols-2 gap-2 pt-1">
                  <label className="grid gap-1 text-xs">
                    {t("home.filter.from")}
                    <Input
                      type="date"
                      className="h-8"
                      value={draft.from ?? ""}
                      onChange={(event) => setDraft({ ...draft, from: event.target.value || null })}
                    />
                  </label>
                  <label className="grid gap-1 text-xs">
                    {t("home.filter.to")}
                    <Input
                      type="date"
                      className="h-8"
                      value={draft.to ?? ""}
                      onChange={(event) => setDraft({ ...draft, to: event.target.value || null })}
                    />
                  </label>
                </div>
              )}
            </fieldset>
          )}
        </div>
        <p className="border-t px-3 py-2 text-xs text-muted-foreground">
          {t("home.filter.chosen", { summary: summaryOf(options, draft, t) })}
        </p>
        <div className="flex justify-between border-t px-3 py-2">
          <Button size="sm" variant="outline" onClick={() => confirm(EMPTY_FILTERS)}>
            {t("home.filter.clear")}
          </Button>
          <Button size="sm" disabled={datesMissing} onClick={() => confirm(draft)}>
            {t("home.filter.confirm")}
          </Button>
        </div>
      </PopoverContent>
    </Popover>
  );
}
