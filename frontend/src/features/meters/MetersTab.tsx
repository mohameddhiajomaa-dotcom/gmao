import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { isApiError } from "@/lib/api/errors";
import { meterTypeEnumValues } from "@/lib/api/schema";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { formatDay, toDecimal } from "@/lib/format";
import { cn } from "@/lib/utils";
import {
  useAddReading,
  useComponentLife,
  useMeters,
  useReadings,
  useSaveMeter,
  type Meter,
} from "./api";

function useNumber() {
  const { i18n } = useTranslation();
  const format = new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 });
  return (value: string | number | null | undefined) =>
    value === null || value === undefined || value === "" ? "—" : format.format(Number(value));
}

function firstError(error: unknown, fallback: string): string {
  if (!isApiError(error)) return fallback;
  const first = Object.values(error.errors ?? {})[0];
  return Array.isArray(first) ? String(first[0]) : error.detail;
}

function ReadingDialog({
  meter,
  onOpenChange,
}: {
  meter: Meter;
  onOpenChange: (o: boolean) => void;
}) {
  const { t } = useTranslation();
  const add = useAddReading(meter.id);
  const [value, setValue] = useState("");
  const [day, setDay] = useState("");
  const [reset, setReset] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setError(null);
    try {
      await add.mutateAsync({
        value: toDecimal(value),
        is_reset: reset,
        ...(day ? { read_at: `${day}T12:00:00` } : {}),
      } as never);
      toast.success(t("meters.saved"));
      onOpenChange(false);
    } catch (caught) {
      setError(firstError(caught, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("meters.readingTitle", { name: meter.name })}</DialogTitle>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="reading-value" label={t("meters.value")}>
              <Input
                id="reading-value"
                inputMode="decimal"
                value={value}
                onChange={(event) => setValue(event.target.value)}
              />
            </Field>
            <Field id="reading-day" label={t("meters.readOn")} hint={t("meters.readOnHint")}>
              <Input
                id="reading-day"
                type="date"
                value={day}
                onChange={(event) => setDay(event.target.value)}
              />
            </Field>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <Checkbox checked={reset} onCheckedChange={(checked) => setReset(checked === true)} />
            {t("meters.reset")}
          </label>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={add.isPending || !value.trim()}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function MeterDialog({
  asset,
  onOpenChange,
}: {
  asset: string;
  onOpenChange: (o: boolean) => void;
}) {
  const { t } = useTranslation();
  const save = useSaveMeter();
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [type, setType] = useState<string>("RUNNING_HOURS");
  const [unit, setUnit] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setError(null);
    try {
      await save.mutateAsync({
        asset,
        code,
        name,
        meter_type: type as Meter["meter_type"],
        unit,
      });
      toast.success(t("meters.saved"));
      onOpenChange(false);
    } catch (caught) {
      setError(firstError(caught, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("meters.newMeter")}</DialogTitle>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="meter-code" label={t("meters.code")}>
              <Input id="meter-code" value={code} onChange={(e) => setCode(e.target.value)} />
            </Field>
            <Field id="meter-name" label={t("meters.name")}>
              <Input id="meter-name" value={name} onChange={(e) => setName(e.target.value)} />
            </Field>
            <Field id="meter-type" label={t("meters.type")}>
              <NativeSelect
                id="meter-type"
                className="w-full"
                value={type}
                onChange={(e) => setType(e.target.value)}
              >
                {meterTypeEnumValues.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`meters.types.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="meter-unit" label={t("meters.unit")} hint={t("meters.unitHint")}>
              <Input id="meter-unit" value={unit} onChange={(e) => setUnit(e.target.value)} />
            </Field>
          </div>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={save.isPending || !code.trim() || !name.trim()}>
              {t("common.create")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ReadingsTable({ meter }: { meter: Meter }) {
  const { t, i18n } = useTranslation();
  const number = useNumber();
  const { data: rows = [] } = useReadings(meter.id);
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("meters.noReading")}</p>;
  }
  return (
    <table
      aria-label={t("meters.history", { code: meter.code })}
      className="w-full max-w-3xl text-sm"
    >
      <thead>
        <tr className="border-b text-left text-muted-foreground">
          <th className="p-2 font-normal">{t("meters.readOn")}</th>
          <th className="p-2 text-right font-normal">{t("meters.value")}</th>
          <th className="p-2 text-right font-normal">{t("meters.delta")}</th>
          <th className="p-2 font-normal">{t("meters.by")}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.id} className="border-b last:border-0">
            <td className="p-2">{formatDay((row.read_at ?? "").slice(0, 10), i18n.language)}</td>
            <td className="p-2 text-right tabular-nums">{number(row.value)}</td>
            <td className="p-2 text-right tabular-nums">
              {row.is_reset ? t("meters.resetShort") : `+${number(row.delta)}`}
            </td>
            <td className="p-2 text-muted-foreground">
              {row.created_by_name ?? t(`meters.sources.${row.source}`)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ComponentLifeSection({ asset }: { asset: string }) {
  const { t } = useTranslation();
  const number = useNumber();
  const { data: rows = [] } = useComponentLife(asset, true);
  if (rows.length === 0) return null;
  return (
    <section className="grid gap-2">
      <h3 className="font-medium">{t("meters.componentLife")}</h3>
      <table aria-label={t("meters.componentLife")} className="w-full max-w-4xl text-sm">
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            <th className="p-2 font-normal">{t("meters.component")}</th>
            <th className="p-2 font-normal">{t("meters.usage")}</th>
            <th className="p-2 font-normal">{t("meters.lifeUsed")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="border-b last:border-0">
              <td className="p-2">
                <span className="font-mono">{row.code}</span> · {row.name}
              </td>
              <td className="p-2 tabular-nums">
                {`${number(row.usage_since_install)} / ${number(row.expected_life_value)} ${t(
                  `meters.lifeUnits.${row.expected_life_unit}`,
                )}`}
              </td>
              <td className="p-2">
                <div className="flex items-center gap-2">
                  <div className="h-2 w-32 overflow-hidden rounded bg-muted" aria-hidden>
                    <div
                      className={cn(
                        "h-full",
                        row.alert
                          ? "bg-red-600"
                          : row.life_pct >= 75
                            ? "bg-amber-500"
                            : "bg-green-600",
                      )}
                      style={{ width: `${Math.min(row.life_pct, 100)}%` }}
                    />
                  </div>
                  <span className="tabular-nums">{`${row.life_pct} %`}</span>
                  {row.alert && <Badge variant="destructive">{t("meters.nearEnd")}</Badge>}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

/** Fiche machine ou composant › Compteurs (SPEC 2.4, lot 15). */
export function MetersTab({ asset }: { asset: { id: string; site: string; node_type: string } }) {
  const { t, i18n } = useTranslation();
  const number = useNumber();
  const { data: me } = useMe();
  const { data: meters = [], isPending } = useMeters(asset.id);
  const [selected, setSelected] = useState<string | null>(null);
  const [recording, setRecording] = useState<Meter | null>(null);
  const [creating, setCreating] = useState(false);
  const canCreate = hasPerm(me, "assets.change_asset", asset.site);
  const shown = meters.find((row) => row.id === selected) ?? meters[0];

  return (
    <div className="grid gap-6">
      <section className="grid gap-2">
        <div className="flex items-center justify-between gap-2">
          <h3 className="font-medium">{t("meters.title")}</h3>
          {canCreate && (
            <Button variant="outline" onClick={() => setCreating(true)}>
              {t("meters.newMeter")}
            </Button>
          )}
        </div>
        {isPending ? (
          <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
        ) : meters.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("meters.none")}</p>
        ) : (
          <table aria-label={t("meters.title")} className="w-full max-w-4xl text-sm">
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="p-2 font-normal">{t("meters.name")}</th>
                <th className="p-2 text-right font-normal">{t("meters.current")}</th>
                <th className="p-2 font-normal">{t("meters.lastReading")}</th>
                <th className="p-2 font-normal">{t("meters.average")}</th>
                <th className="p-2 font-normal" />
              </tr>
            </thead>
            <tbody>
              {meters.map((row) => (
                <tr
                  key={row.id}
                  className={cn("border-b last:border-0", row.id === shown?.id && "bg-muted/50")}
                >
                  <td className="p-2">
                    <button
                      type="button"
                      className="text-left underline-offset-2 hover:underline"
                      onClick={() => setSelected(row.id)}
                    >
                      <span className="font-mono">{row.code}</span> · {row.name}
                    </button>
                  </td>
                  <td className="p-2 text-right tabular-nums">
                    {`${number(row.current_value)} ${row.unit}`}
                  </td>
                  <td className="p-2">
                    {row.last_reading_at
                      ? formatDay(row.last_reading_at.slice(0, 10), i18n.language)
                      : "—"}
                  </td>
                  <td className="p-2">
                    {row.avg_daily_usage
                      ? t("meters.perDay", { value: number(row.avg_daily_usage), unit: row.unit })
                      : "—"}
                  </td>
                  <td className="p-2">
                    {row.can_record && (
                      <Button
                        size="sm"
                        variant="outline"
                        aria-label={t("meters.recordOf", { code: row.code })}
                        onClick={() => setRecording(row)}
                      >
                        {t("meters.record")}
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      {shown && (
        <section className="grid gap-2">
          <h3 className="font-medium">{t("meters.history", { code: shown.code })}</h3>
          <ReadingsTable meter={shown} />
        </section>
      )}
      {asset.node_type === "MACHINE" && <ComponentLifeSection asset={asset.id} />}
      {recording && (
        <ReadingDialog meter={recording} onOpenChange={(open) => !open && setRecording(null)} />
      )}
      {creating && (
        <MeterDialog asset={asset.id} onOpenChange={(open) => !open && setCreating(false)} />
      )}
    </div>
  );
}
