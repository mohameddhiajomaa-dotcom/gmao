import { X } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Input } from "@/components/ui/input";
import type { FieldDef, FieldSource, Option } from "./types";

/** Libellés connus des valeurs (« champ:id » → libellé), partagés par la barre de filtres. */
export type Labels = {
  get: (field: string, id: string) => string | undefined;
  remember: (field: string, options: Option[]) => void;
};

function useDebounced<T>(value: T, delay = 250): T {
  const [current, setCurrent] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setCurrent(value), delay);
    return () => window.clearTimeout(timer);
  }, [value, delay]);
  return current;
}

/** Cases à cocher avec recherche pour un champ `ref` / `tree` (valeurs de la source). */
export function OptionPicker({
  field,
  source,
  labels,
  value,
  onChange,
  counts,
}: {
  field: FieldDef;
  source: FieldSource;
  labels: Labels;
  value: string[];
  onChange: (value: string[]) => void;
  counts?: Map<string, number>;
}) {
  const { t } = useTranslation();
  const [search, setSearch] = useState("");
  const debounced = useDebounced(search);
  const [rows, setRows] = useState<Option[]>([]);
  useEffect(() => {
    let alive = true;
    void source.loadOptions(field.key, debounced).then((options) => {
      if (!alive) return;
      labels.remember(field.key, options);
      setRows(options);
    });
    return () => {
      alive = false;
    };
  }, [source, field.key, debounced, labels]);
  const toggle = (id: string, checked: boolean) =>
    onChange(checked ? [...value, id] : value.filter((item) => item !== id));

  return (
    <div className="grid gap-1.5">
      {value.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {value.map((id) => (
            <span
              key={id}
              className="inline-flex items-center gap-1 rounded bg-primary/10 px-1.5 py-0.5 text-xs font-medium text-primary"
            >
              {labels.get(field.key, id) ?? id}
              <button
                type="button"
                aria-label={t("filters.remove", { label: labels.get(field.key, id) ?? id })}
                onClick={() => toggle(id, false)}
              >
                <X className="size-3" aria-hidden />
              </button>
            </span>
          ))}
        </div>
      )}
      <Input
        type="search"
        className="h-8"
        aria-label={t("filters.builder.searchValue")}
        placeholder={t("filters.builder.searchValue")}
        value={search}
        onChange={(event) => setSearch(event.target.value)}
      />
      <div className="grid max-h-40 gap-0.5 overflow-y-auto rounded border p-1">
        {rows.length === 0 ? (
          <p className="px-1 text-xs text-muted-foreground">{t("filters.chip.empty")}</p>
        ) : (
          rows.map((row) => (
            <label key={row.id} className="flex items-center justify-between gap-2 px-1 text-sm">
              <span className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={value.includes(row.id)}
                  onChange={(event) => toggle(row.id, event.target.checked)}
                />
                {row.label}
              </span>
              {counts?.has(row.id) && (
                <span className="text-xs text-muted-foreground">{counts.get(row.id)}</span>
              )}
            </label>
          ))
        )}
      </div>
    </div>
  );
}

/** Saisie de la valeur d'une règle selon le type du champ et la condition. */
export function ValueEditor({
  field,
  operator,
  value,
  onChange,
  source,
  labels,
}: {
  field: FieldDef;
  operator: string;
  value: unknown;
  onChange: (value: unknown) => void;
  source: FieldSource;
  labels: Labels;
}) {
  const { t } = useTranslation();
  const list = Array.isArray(value) ? (value as string[]) : [];
  const text = typeof value === "string" || typeof value === "number" ? String(value) : "";
  const label = t("filters.builder.value");

  if (["empty", "not_empty", "past", "is_true", "is_false"].includes(operator)) {
    return <span className="text-sm text-muted-foreground">—</span>;
  }
  if (field.type === "choice") {
    return (
      <div className="flex flex-wrap gap-x-3 gap-y-1" role="group" aria-label={label}>
        {(field.choices ?? []).map((choice) => (
          <label key={choice.value} className="flex items-center gap-1 text-sm">
            <input
              type="checkbox"
              checked={list.includes(choice.value)}
              onChange={(event) =>
                onChange(
                  event.target.checked
                    ? [...list, choice.value]
                    : list.filter((item) => item !== choice.value),
                )
              }
            />
            {choice.label}
          </label>
        ))}
      </div>
    );
  }
  if (field.type === "ref" || field.type === "tree") {
    return (
      <OptionPicker
        field={field}
        source={source}
        labels={labels}
        value={list}
        onChange={onChange}
      />
    );
  }
  if (operator === "next_days" || operator === "last_days") {
    return (
      <span className="flex items-center gap-1 text-sm">
        <Input
          aria-label={label}
          inputMode="numeric"
          className="h-8 w-20"
          value={text}
          onChange={(event) => onChange(event.target.value.replace(/\D/g, ""))}
        />
        {t("filters.builder.days")}
      </span>
    );
  }
  const inputType = field.type === "number" ? "text" : field.type === "text" ? "text" : "date";
  if (operator === "between") {
    const [first = "", last = ""] = list;
    return (
      <span className="flex flex-wrap items-center gap-1 text-sm">
        {t("filters.builder.from")}
        <Input
          aria-label={`${label} (${t("filters.builder.from")})`}
          type={inputType}
          className="h-8 w-36"
          value={first}
          onChange={(event) => onChange([event.target.value, last])}
        />
        {t("filters.builder.to")}
        <Input
          aria-label={`${label} (${t("filters.builder.to")})`}
          type={inputType}
          className="h-8 w-36"
          value={last}
          onChange={(event) => onChange([first, event.target.value])}
        />
      </span>
    );
  }
  return (
    <Input
      aria-label={label}
      type={inputType}
      inputMode={field.type === "number" ? "decimal" : undefined}
      className="h-8"
      value={text}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}
