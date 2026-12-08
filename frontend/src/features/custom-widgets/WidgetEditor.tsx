import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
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
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { FilterBar } from "@/features/filters/FilterBar";
import { useServerSource } from "@/features/filters/server-source";
import { EMPTY_TREE, type ConditionTree } from "@/features/filters/types";
import { errorMessage } from "@/features/purchasing/messages";
import { cn } from "@/lib/utils";
import { usePreview, useSaveCustomWidget, type CustomWidget, type CustomWidgetInput } from "./api";
import { CustomWidgetBody } from "./CustomWidgetBody";

const RESOURCES = ["work_orders", "work_requests", "assets", "items", "stock", "pm_plans"] as const;
const DISPLAYS = ["COUNT", "BREAKDOWN", "TREND", "LIST"] as const;
type Resource = (typeof RESOURCES)[number];
type Display = (typeof DISPLAYS)[number];

/** Créer ou modifier un widget sur mesure (bloc 4.1, E67) : source, filtre sur mesure, affichage,
 * mesure, aperçu en direct. */
export function WidgetEditor({
  widget,
  defaults = {},
  onClose,
  onSaved,
}: {
  widget?: CustomWidget;
  defaults?: Partial<CustomWidgetInput>;
  onClose: () => void;
  onSaved?: (widget: CustomWidget) => void;
}) {
  const { t } = useTranslation();
  const save = useSaveCustomWidget();
  const [name, setName] = useState(widget?.name ?? "");
  const [resource, setResource] = useState<Resource>(
    (widget?.resource as Resource) ?? "work_orders",
  );
  const [tree, setTree] = useState<ConditionTree>(
    (widget?.where as ConditionTree | undefined)?.rules
      ? (widget?.where as ConditionTree)
      : EMPTY_TREE,
  );
  const [display, setDisplay] = useState<Display>((widget?.display as Display) ?? "COUNT");
  const [groupBy, setGroupBy] = useState(widget?.group_by ?? "");
  const [dateField, setDateField] = useState(widget?.date_field ?? "");
  const [months, setMonths] = useState(widget?.months ?? 12);
  const [measure, setMeasure] = useState(widget?.measure ?? "COUNT");
  const [measureField, setMeasureField] = useState(widget?.measure_field ?? "");
  const [shared, setShared] = useState(widget?.is_shared ?? false);
  const [onHome, setOnHome] = useState(widget?.on_home ?? defaults.on_home ?? true);
  const [onIndicators, setOnIndicators] = useState(
    widget?.on_indicators ?? defaults.on_indicators ?? true,
  );
  const [error, setError] = useState<string | null>(null);
  const source = useServerSource(resource);
  const fields = source?.fields ?? [];
  const groupable = fields.filter((row) => row.type === "choice" || row.type === "ref");
  const dates = fields.filter((row) => row.type === "date" || row.type === "datetime");
  const numbers = fields.filter((row) => row.type === "number");

  const ready =
    (display !== "BREAKDOWN" || Boolean(groupBy)) &&
    (display !== "TREND" || Boolean(dateField)) &&
    (measure === "COUNT" || Boolean(measureField));
  const body: CustomWidgetInput = {
    name: name.trim() || t("customWidgets.untitled"),
    resource,
    where: tree,
    display,
    group_by: display === "BREAKDOWN" ? groupBy : "",
    date_field: display === "TREND" ? dateField : "",
    months,
    measure,
    measure_field: measure === "COUNT" ? "" : measureField,
    is_shared: shared,
    on_home: onHome,
    on_indicators: onIndicators,
  };
  // La clé de requête compare le contenu : l'aperçu se recalcule à chaque changement utile.
  const previewBody = ready ? { ...body, name: "preview" } : null;
  const preview = usePreview(previewBody);

  async function submit() {
    setError(null);
    if (!name.trim()) {
      setError(t("customWidgets.nameRequired"));
      return;
    }
    try {
      const saved = await save.mutateAsync({ id: widget?.id, body });
      toast.success(t("customWidgets.saved"));
      onSaved?.(saved);
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  const fieldSelect = (
    id: string,
    label: string,
    value: string,
    onChange: (value: string) => void,
    options: { key: string; label: string }[],
  ) => (
    <Field id={id} label={label}>
      <NativeSelect
        id={id}
        className="w-full"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        <NativeSelectOption value="">—</NativeSelectOption>
        {options.map((option) => (
          <NativeSelectOption key={option.key} value={option.key}>
            {option.label}
          </NativeSelectOption>
        ))}
      </NativeSelect>
    </Field>
  );

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>
            {widget ? t("customWidgets.editTitle") : t("customWidgets.newTitle")}
          </DialogTitle>
        </DialogHeader>
        <div className="grid gap-4 lg:grid-cols-[3fr_2fr]">
          <div className="grid content-start gap-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field id="cw-name" label={t("customWidgets.name")}>
                <Input
                  id="cw-name"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                />
              </Field>
              <Field id="cw-resource" label={t("customWidgets.resource")}>
                <NativeSelect
                  id="cw-resource"
                  className="w-full"
                  value={resource}
                  onChange={(event) => {
                    setResource(event.target.value as Resource);
                    setTree(EMPTY_TREE);
                    setGroupBy("");
                    setDateField("");
                    setMeasureField("");
                  }}
                >
                  {RESOURCES.map((value) => (
                    <NativeSelectOption key={value} value={value}>
                      {t(`customWidgets.resources.${value}`)}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
            </div>
            <div className="grid gap-1">
              <span className="text-sm font-medium">{t("customWidgets.filter")}</span>
              <FilterBar
                resource={resource}
                source={source}
                tree={tree}
                onChange={setTree}
                applyDefault={false}
              />
            </div>
            <fieldset className="grid gap-2">
              <legend className="text-sm font-medium">{t("customWidgets.display")}</legend>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {DISPLAYS.map((value) => (
                  <button
                    key={value}
                    type="button"
                    aria-pressed={display === value}
                    onClick={() => setDisplay(value)}
                    className={cn(
                      "grid gap-0.5 rounded-lg border p-2 text-left text-sm",
                      display === value && "border-primary ring-1 ring-primary",
                    )}
                  >
                    <span className="font-medium">{t(`customWidgets.displays.${value}`)}</span>
                    <span className="text-xs text-muted-foreground">
                      {t(`customWidgets.displayHints.${value}`)}
                    </span>
                  </button>
                ))}
              </div>
            </fieldset>
            <div className="grid gap-3 sm:grid-cols-2">
              {display === "BREAKDOWN" &&
                fieldSelect("cw-group", t("customWidgets.groupBy"), groupBy, setGroupBy, groupable)}
              {display === "TREND" && (
                <>
                  {fieldSelect(
                    "cw-date",
                    t("customWidgets.dateField"),
                    dateField,
                    setDateField,
                    dates,
                  )}
                  <Field id="cw-months" label={t("customWidgets.months")}>
                    <NativeSelect
                      id="cw-months"
                      className="w-full"
                      value={String(months)}
                      onChange={(event) => setMonths(Number(event.target.value))}
                    >
                      {[6, 12, 24].map((value) => (
                        <NativeSelectOption key={value} value={String(value)}>
                          {t("customWidgets.monthsCount", { count: value })}
                        </NativeSelectOption>
                      ))}
                    </NativeSelect>
                  </Field>
                </>
              )}
              <Field id="cw-measure" label={t("customWidgets.measure")}>
                <NativeSelect
                  id="cw-measure"
                  className="w-full"
                  value={measure}
                  onChange={(event) => setMeasure(event.target.value as typeof measure)}
                >
                  {(["COUNT", "SUM", "AVG"] as const).map((value) => (
                    <NativeSelectOption
                      key={value}
                      value={value}
                      disabled={value !== "COUNT" && numbers.length === 0}
                    >
                      {t(`customWidgets.measures.${value}`)}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
              {measure !== "COUNT" &&
                fieldSelect(
                  "cw-measure-field",
                  t("customWidgets.measureField"),
                  measureField,
                  setMeasureField,
                  numbers,
                )}
            </div>
            <div className="flex flex-wrap gap-4 text-sm">
              {[
                ["cw-home", t("customWidgets.onHome"), onHome, setOnHome],
                ["cw-indicators", t("customWidgets.onIndicators"), onIndicators, setOnIndicators],
                ["cw-shared", t("customWidgets.shared"), shared, setShared],
              ].map(([id, label, value, set]) => (
                <div key={id as string} className="flex items-center gap-2">
                  <Checkbox
                    id={id as string}
                    checked={value as boolean}
                    onCheckedChange={(checked) => (set as (v: boolean) => void)(checked === true)}
                  />
                  <Label htmlFor={id as string}>{label as string}</Label>
                </div>
              ))}
            </div>
          </div>
          <section
            aria-label={t("customWidgets.preview")}
            className="grid content-start gap-2 rounded-xl border bg-muted/20 p-4"
          >
            <h3 className="font-semibold">{name.trim() || t("customWidgets.untitled")}</h3>
            {!ready ? (
              <p className="text-sm text-muted-foreground">{t("customWidgets.completeFields")}</p>
            ) : preview.isError ? (
              <p role="alert" className="text-sm text-destructive">
                {errorMessage(preview.error, t("customWidgets.previewFailed"))}
              </p>
            ) : preview.data ? (
              <CustomWidgetBody widget={{ display, measure }} data={preview.data} />
            ) : (
              <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
            )}
          </section>
        </div>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button disabled={save.isPending || !ready} onClick={() => void submit()}>
            {t("common.save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
