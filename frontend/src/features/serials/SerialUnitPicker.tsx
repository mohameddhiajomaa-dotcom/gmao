import { useState, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useSerialUnits, type SerialState } from "./api";

/** Choix d'unités d'un article dans un magasin (état « en stock » par défaut) : cases à cocher,
 *  filtre, et douchette (un n° tapé puis Entrée coche l'unité). `max = 1` : choix unique. */
export function SerialUnitPicker({
  id,
  item,
  warehouse,
  value,
  onChange,
  max,
  states = ["IN_STOCK"],
  label,
  error,
}: {
  id: string;
  item: string;
  warehouse?: string;
  value: string[];
  onChange: (value: string[]) => void;
  max?: number;
  states?: SerialState[];
  label?: string;
  error?: string;
}) {
  const { t } = useTranslation();
  const [filter, setFilter] = useState("");
  const { data, isLoading } = useSerialUnits(
    { item, warehouse: warehouse || undefined, state: states, pageSize: 200 },
    Boolean(item),
  );
  const units = data?.results ?? [];
  const wanted = filter.trim().toUpperCase();
  const shown = wanted ? units.filter((unit) => unit.serial_number.includes(wanted)) : units;

  function toggle(unitId: string, checked: boolean) {
    if (!checked) {
      onChange(value.filter((row) => row !== unitId));
    } else if (max === 1) {
      onChange([unitId]);
    } else if (max == null || value.length < max) {
      onChange([...value, unitId]);
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key !== "Enter") return;
    event.preventDefault();
    const match = units.find((unit) => unit.serial_number === wanted);
    if (match) {
      toggle(match.id, true);
      setFilter("");
    } else if (wanted) {
      toast.error(t("serials.notHere", { number: wanted }));
    }
  }

  return (
    <fieldset className="grid gap-1.5">
      <div className="flex items-center justify-between gap-2">
        <Label htmlFor={id}>{label ?? t("serials.units")}</Label>
        <span className="text-xs text-muted-foreground">
          {max != null ? `${value.length} / ${max}` : value.length}
        </span>
      </div>
      <Input
        id={id}
        value={filter}
        placeholder={t("serials.filterPlaceholder")}
        onChange={(event) => setFilter(event.target.value)}
        onKeyDown={onKeyDown}
      />
      <div className="max-h-44 overflow-y-auto rounded-md border p-1">
        {isLoading ? (
          <p className="p-2 text-sm text-muted-foreground">{t("common.loading")}</p>
        ) : shown.length === 0 ? (
          <p className="p-2 text-sm text-muted-foreground">{t("serials.noUnit")}</p>
        ) : (
          <ul>
            {shown.map((unit) => {
              const checked = value.includes(unit.id);
              return (
                <li key={unit.id}>
                  <label className="flex cursor-pointer items-center gap-2 rounded px-2 py-1 hover:bg-muted">
                    <Checkbox
                      checked={checked}
                      aria-label={unit.serial_number}
                      onCheckedChange={(state) => toggle(unit.id, state === true)}
                    />
                    <span className="font-mono text-sm">{unit.serial_number}</span>
                    <span className="text-xs text-muted-foreground">
                      {unit.condition_display}
                      {Number(unit.usage_since_repair) > 0
                        ? ` · ${Number(unit.usage_since_repair).toLocaleString()} ${t(`serials.usageUnits.${unit.usage_unit || "NONE"}`)}`
                        : ""}
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        )}
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
    </fieldset>
  );
}
