import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { errorMessage } from "@/features/purchasing/messages";
import { useLookupOptions } from "@/features/work-orders/api";
import { useUnits } from "@/features/reference/units/api";
const LIMITS = ["alarm_low", "warning_low", "warning_high", "alarm_high"] as const;
type Limit = (typeof LIMITS)[number];

/** Valeurs envoyées, communes à un point de machine et à un point de modèle. */
export type PointValues = {
  code: string;
  name: string;
  measure_type: string;
  unit: string | null;
  alarm_action: "ALERT" | "ALERT_AND_WR";
  external_tag?: string;
} & Record<Limit, string | null>;

/** Point existant (de machine ou de modèle) : seuls ces champs sont lus. */
export type EditablePoint = {
  code: string;
  name: string;
  measure_type: string;
  unit?: string | null;
  alarm_action?: string;
  external_tag?: string;
} & Partial<Record<Limit, string | null>>;

/** Créer ou modifier un point de mesure (machine ou modèle) : seuils ordonnés vérifiés avant
 * l'envoi ; `withTag` : identifiant du capteur (machine seulement). */
export function PointDialog({
  point,
  withTag = true,
  onSave,
  onClose,
}: {
  point: EditablePoint | null;
  withTag?: boolean;
  onSave: (values: PointValues) => Promise<unknown>;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [pending, setPending] = useState(false);
  const { data: types = [] } = useLookupOptions("measure_type");
  const { data: units } = useUnits(1);
  const [code, setCode] = useState(point?.code ?? "");
  const [name, setName] = useState(point?.name ?? "");
  const [measureType, setMeasureType] = useState(point?.measure_type ?? "");
  const [unit, setUnit] = useState(point?.unit ?? "");
  const [limits, setLimits] = useState<Record<Limit, string>>(
    () =>
      Object.fromEntries(
        LIMITS.map((field) => [field, point?.[field] != null ? String(Number(point[field])) : ""]),
      ) as Record<Limit, string>,
  );
  const [action, setAction] = useState(point?.alarm_action ?? "ALERT");
  const [tag, setTag] = useState(point?.external_tag ?? "");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [failure, setFailure] = useState<string | null>(null);

  function check(): Record<string, string> {
    const found: Record<string, string> = {};
    if (!code.trim()) found.code = t("common.required");
    if (!name.trim()) found.name = t("common.required");
    if (!measureType) found.measure_type = t("common.required");
    let previous: { field: Limit; value: number } | null = null;
    for (const field of LIMITS) {
      const raw = limits[field].trim().replace(",", ".");
      if (!raw) continue;
      const value = Number(raw);
      if (!Number.isFinite(value)) {
        found[field] = t("monitoring.point.number");
        continue;
      }
      if (previous && value < previous.value) {
        found[field] = t("monitoring.point.order", {
          other: t(`monitoring.point.${previous.field}`).toLowerCase(),
        });
      }
      previous = { field, value };
    }
    return found;
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const found = check();
    setErrors(found);
    if (Object.keys(found).length) return;
    setFailure(null);
    setPending(true);
    try {
      await onSave({
        code: code.trim(),
        name: name.trim(),
        measure_type: measureType,
        unit: unit || null,
        alarm_action: action as "ALERT" | "ALERT_AND_WR",
        ...(withTag ? { external_tag: tag.trim() } : {}),
        ...(Object.fromEntries(
          LIMITS.map((field) => [field, limits[field].trim().replace(",", ".") || null]),
        ) as Record<Limit, string | null>),
      });
      onClose();
    } catch (error) {
      setFailure(errorMessage(error, t("common.unexpectedError")));
    } finally {
      setPending(false);
    }
  }

  const field = (id: string, label: string, control: React.ReactNode) => (
    <div className="grid gap-1">
      <Label htmlFor={id}>{label}</Label>
      {control}
      {errors[id.replace("point-", "")] && (
        <p className="text-xs text-destructive">{errors[id.replace("point-", "")]}</p>
      )}
    </div>
  );

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>
            {point ? t("monitoring.point.edit") : t("monitoring.point.new")}
          </DialogTitle>
        </DialogHeader>
        <form className="grid gap-3" onSubmit={(event) => void submit(event)} noValidate>
          <div className="grid gap-3 sm:grid-cols-2">
            {field(
              "point-code",
              t("monitoring.point.code"),
              <Input
                id="point-code"
                value={code}
                onChange={(event) => setCode(event.target.value)}
              />,
            )}
            {field(
              "point-name",
              t("monitoring.point.name"),
              <Input
                id="point-name"
                value={name}
                onChange={(event) => setName(event.target.value)}
              />,
            )}
            {field(
              "point-measure_type",
              t("monitoring.point.type"),
              <NativeSelect
                id="point-measure_type"
                value={measureType}
                onChange={(event) => setMeasureType(event.target.value)}
              >
                <NativeSelectOption value="">{t("monitoring.point.choose")}</NativeSelectOption>
                {types.map((type) => (
                  <NativeSelectOption key={type.id} value={type.id}>
                    {type.label_fr}
                  </NativeSelectOption>
                ))}
              </NativeSelect>,
            )}
            {field(
              "point-unit",
              t("monitoring.point.unit"),
              <NativeSelect
                id="point-unit"
                value={unit}
                onChange={(event) => setUnit(event.target.value)}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {(units?.results ?? []).map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {row.code}
                  </NativeSelectOption>
                ))}
              </NativeSelect>,
            )}
            {LIMITS.map((limit) =>
              field(
                `point-${limit}`,
                t(`monitoring.point.${limit}`),
                <Input
                  id={`point-${limit}`}
                  inputMode="decimal"
                  value={limits[limit]}
                  onChange={(event) =>
                    setLimits((current) => ({ ...current, [limit]: event.target.value }))
                  }
                />,
              ),
            )}
            {field(
              "point-action",
              t("monitoring.point.action"),
              <NativeSelect
                id="point-action"
                value={action}
                onChange={(event) => setAction(event.target.value as typeof action)}
              >
                <NativeSelectOption value="ALERT">
                  {t("monitoring.point.actions.ALERT")}
                </NativeSelectOption>
                <NativeSelectOption value="ALERT_AND_WR">
                  {t("monitoring.point.actions.ALERT_AND_WR")}
                </NativeSelectOption>
              </NativeSelect>,
            )}
            {withTag &&
              field(
                "point-tag",
                t("monitoring.point.tag"),
                <Input
                  id="point-tag"
                  value={tag}
                  onChange={(event) => setTag(event.target.value)}
                />,
              )}
          </div>
          {failure && (
            <p role="alert" className="text-sm text-destructive">
              {failure}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={pending}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
