import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useStock } from "@/features/stock/api";
import { isApiError } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import {
  SERIAL_STATES,
  downloadUnitLabels,
  useConvertToSerial,
  useSerialUnits,
  type SerialState,
} from "./api";
import { SerialNumbersInput } from "./SerialNumbersInput";
import { SerialStateBadge } from "./labels";

/** « Passer au suivi par n° de série » : reprise du stock, n° saisis par magasin ou générés. */
function ConvertToSerialDialog({ itemId, onClose }: { itemId: string; onClose: () => void }) {
  const { t } = useTranslation();
  const { data: stock } = useStock({ item: itemId, inStock: true });
  const convert = useConvertToSerial(itemId);
  const [numbers, setNumbers] = useState<Record<string, string[]>>({});
  const [error, setError] = useState<string | null>(null);
  const lines = (stock?.results ?? []).filter((line) => Number(line.qty_on_hand) > 0);

  async function submit() {
    setError(null);
    try {
      const result = await convert.mutateAsync(numbers);
      toast.success(t("serials.converted", { count: result.units }));
      onClose();
    } catch (failure) {
      if (isApiError(failure)) {
        const messages = Object.values(failure.errors ?? {}).flat();
        setError(messages.length ? String(messages[0]) : failure.detail);
      } else {
        setError(t("common.unexpectedError"));
      }
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t("serials.convertTitle")}</DialogTitle>
        </DialogHeader>
        <p className="text-sm text-muted-foreground">{t("serials.convertHint")}</p>
        {lines.length === 0 ? (
          <p className="text-sm">{t("serials.convertNoStock")}</p>
        ) : (
          lines.map((line) => (
            <SerialNumbersInput
              key={line.id}
              id={`convert-${line.warehouse}`}
              label={`${line.warehouse_code} · ${Number(line.qty_on_hand)} ${line.stock_unit}`}
              expected={Number(line.qty_on_hand)}
              value={numbers[line.warehouse] ?? []}
              onChange={(value) => setNumbers({ ...numbers, [line.warehouse]: value })}
            />
          ))
        )}
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button type="button" onClick={() => void submit()} disabled={convert.isPending}>
            {t("serials.convert")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Onglet « Numéros de série » de la fiche article (lot 20.1). */
export function SerialUnitsTab({ itemId, tracking }: { itemId: string; tracking: string }) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const [state, setState] = useState<SerialState | "">("");
  const [selected, setSelected] = useState<string[]>([]);
  const [converting, setConverting] = useState(false);
  const serial = tracking === "SERIAL";
  const { data, isPending } = useSerialUnits(
    { item: itemId, state: state ? [state] : undefined, pageSize: 200 },
    serial,
  );

  if (!serial) {
    return (
      <div className="grid max-w-xl gap-3 text-sm">
        <p>{t("serials.notTracked")}</p>
        {hasPerm(me, "inventory.convert_serial") && (
          <div>
            <Button size="sm" onClick={() => setConverting(true)}>
              {t("serials.convert")}
            </Button>
          </div>
        )}
        {converting && (
          <ConvertToSerialDialog itemId={itemId} onClose={() => setConverting(false)} />
        )}
      </div>
    );
  }

  const units = data?.results ?? [];
  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-end gap-3">
        <div className="grid gap-1">
          <label htmlFor="units-state" className="text-sm text-muted-foreground">
            {t("serials.state")}
          </label>
          <NativeSelect
            id="units-state"
            value={state}
            onChange={(event) => setState(event.target.value as SerialState | "")}
          >
            <NativeSelectOption value="">{t("serials.allStates")}</NativeSelectOption>
            {SERIAL_STATES.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`serials.states.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        <Button
          size="sm"
          variant="outline"
          disabled={selected.length === 0}
          onClick={() => void downloadUnitLabels(selected)}
        >
          {t("serials.labels", { count: selected.length })}
        </Button>
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : units.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("serials.noUnit")}</p>
      ) : (
        <table className="w-full text-sm" aria-label={t("serials.tab")}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="w-8 py-2" />
              <th className="py-2 pr-3 font-medium">{t("serials.number")}</th>
              <th className="py-2 pr-3 font-medium">{t("serials.state")}</th>
              <th className="py-2 pr-3 font-medium">{t("serials.where")}</th>
              <th className="py-2 pr-3 font-medium">{t("serials.condition")}</th>
              <th className="py-2 pr-3 text-right font-medium">{t("serials.cumulativeUsage")}</th>
            </tr>
          </thead>
          <tbody>
            {units.map((unit) => (
              <tr key={unit.id} className="border-b">
                <td className="py-2">
                  <Checkbox
                    aria-label={unit.serial_number}
                    checked={selected.includes(unit.id)}
                    onCheckedChange={(checked) =>
                      setSelected(
                        checked === true
                          ? [...selected, unit.id]
                          : selected.filter((id) => id !== unit.id),
                      )
                    }
                  />
                </td>
                <td className="py-2 pr-3">
                  <Link
                    to="/stock/serial-units/$unitId"
                    params={{ unitId: unit.id }}
                    className="font-mono underline-offset-2 hover:underline"
                  >
                    {unit.serial_number}
                  </Link>
                </td>
                <td className="py-2 pr-3">
                  <SerialStateBadge state={unit.state} label={unit.state_display} />
                </td>
                <td className="py-2 pr-3">
                  {unit.warehouse_code ??
                    (unit.component_code ? `${unit.component_code} (${unit.machine_code})` : "—")}
                </td>
                <td className="py-2 pr-3">{unit.condition_display}</td>
                <td className="py-2 pr-3 text-right tabular-nums">
                  {Number(unit.cumulative_usage).toLocaleString()}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
