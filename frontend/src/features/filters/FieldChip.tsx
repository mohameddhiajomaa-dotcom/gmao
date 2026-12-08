import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import type { FieldDef, FieldSource } from "./types";
import { OptionPicker, type Labels } from "./ValueEditor";

/** Pastille d'un champ (« Équipe ▾ ») et sa petite fenêtre : recherche, cases à cocher avec le
 * nombre de résultats, « Choisi : … », Effacer / Confirmer (rien n'est filtré avant Confirmer). */
export function FieldChip({
  field,
  source,
  labels,
  value,
  onConfirm,
  counts,
}: {
  field: FieldDef;
  source: FieldSource;
  labels: Labels;
  value: string[];
  onConfirm: (value: string[]) => void;
  counts?: Map<string, number>;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<string[]>(value);
  const label = (id: string) =>
    field.choices?.find((choice) => choice.value === id)?.label ?? labels.get(field.key, id) ?? id;
  const active = value.length > 0;

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        if (next) setDraft(value);
        setOpen(next);
      }}
    >
      <PopoverTrigger asChild>
        <button
          type="button"
          className={`inline-flex items-center gap-1 rounded-full border px-3 py-1 text-sm whitespace-nowrap transition-colors ${
            active
              ? "border-primary bg-primary/10 font-medium text-primary"
              : "border-border bg-background hover:bg-muted"
          }`}
        >
          {active ? `${field.label} : ${value.map(label).join(", ")}` : field.label}
          <ChevronDown className="size-3.5" aria-hidden />
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" className="grid w-80 gap-2 p-3" aria-label={field.label}>
        <p className="text-sm font-medium">{field.label}</p>
        {field.choices ? (
          <div className="grid max-h-52 gap-0.5 overflow-y-auto">
            {field.choices.map((choice) => (
              <label
                key={choice.value}
                className="flex items-center justify-between gap-2 px-1 text-sm"
              >
                <span className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={draft.includes(choice.value)}
                    onChange={(event) =>
                      setDraft(
                        event.target.checked
                          ? [...draft, choice.value]
                          : draft.filter((item) => item !== choice.value),
                      )
                    }
                  />
                  {choice.label}
                </span>
                {counts?.has(choice.value) && (
                  <span className="text-xs text-muted-foreground">{counts.get(choice.value)}</span>
                )}
              </label>
            ))}
          </div>
        ) : (
          <OptionPicker
            field={field}
            source={source}
            labels={labels}
            value={draft}
            onChange={setDraft}
            counts={counts}
          />
        )}
        <p className="text-xs text-muted-foreground">
          {draft.length
            ? t("filters.chip.chosen", { values: draft.map(label).join(", ") })
            : t("filters.chip.nothing")}
        </p>
        <div className="flex justify-between">
          <button
            type="button"
            className="rounded-md border px-3 py-1 text-sm"
            onClick={() => setDraft([])}
          >
            {t("filters.chip.clear")}
          </button>
          <button
            type="button"
            className="rounded-md bg-primary px-3 py-1 text-sm text-primary-foreground"
            onClick={() => {
              onConfirm(draft);
              setOpen(false);
            }}
          >
            {t("filters.chip.confirm")}
          </button>
        </div>
      </PopoverContent>
    </Popover>
  );
}
