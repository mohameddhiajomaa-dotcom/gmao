import { Trash2 } from "lucide-react";
import { useState } from "react";
import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import {
  useAddTemplatePmPlan,
  useDeleteTemplatePmPlan,
  useJobPlans,
  useTemplatePmPlans,
  type TemplatePmPlan,
} from "@/features/preventive/api";
import { isApiError } from "@/lib/api/errors";
import type { MachineTemplate } from "./api";

function firstError(error: unknown, fallback: string): string {
  if (!isApiError(error)) return fallback;
  const first = Object.values(error.errors ?? {})[0];
  return Array.isArray(first) ? String(first[0]) : error.detail;
}

function AddDialog({
  templateId,
  onOpenChange,
}: {
  templateId: string;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const { data: jobPlans = [] } = useJobPlans();
  const add = useAddTemplatePmPlan(templateId);
  const [jobPlan, setJobPlan] = useState("");
  const [kind, setKind] = useState<"TIME" | "METER">("TIME");
  const [interval, setInterval] = useState("1");
  const [unit, setUnit] = useState("MONTH");
  const [lead, setLead] = useState("7");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setError(null);
    try {
      await add.mutateAsync({
        job_plan: jobPlan,
        trigger_type: kind,
        interval_value: kind === "TIME" ? Number(interval) : null,
        interval_unit: kind === "TIME" ? unit : "",
        meter_interval: kind === "METER" ? interval : null,
        lead_time_days: Number(lead) || 0,
      } as never);
      toast.success(t("preventive.saved"));
      onOpenChange(false);
    } catch (caught) {
      setError(firstError(caught, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("preventive.addTemplatePlan")}</DialogTitle>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          <Field id="tp-job-plan" label={t("preventive.jobPlan")}>
            <NativeSelect
              id="tp-job-plan"
              className="w-full"
              value={jobPlan}
              onChange={(e) => setJobPlan(e.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {jobPlans
                .filter((row) => row.status !== "OBSOLETE")
                .map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {`${row.code} · ${row.name}`}
                  </NativeSelectOption>
                ))}
            </NativeSelect>
          </Field>
          <Field id="tp-kind" label={t("preventive.trigger")}>
            <NativeSelect
              id="tp-kind"
              className="w-full"
              value={kind}
              onChange={(e) => setKind(e.target.value as "TIME" | "METER")}
            >
              <NativeSelectOption value="TIME">
                {t("preventive.triggerTypes.TIME")}
              </NativeSelectOption>
              <NativeSelectOption value="METER">{t("preventive.runningHours")}</NativeSelectOption>
            </NativeSelect>
          </Field>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field id="tp-interval" label={t("preventive.every")}>
              <Input
                id="tp-interval"
                inputMode="numeric"
                value={interval}
                onChange={(e) => setInterval(e.target.value)}
              />
            </Field>
            {kind === "TIME" ? (
              <Field id="tp-unit" label={t("preventive.unit")}>
                <NativeSelect
                  id="tp-unit"
                  className="w-full"
                  value={unit}
                  onChange={(e) => setUnit(e.target.value)}
                >
                  {(["DAY", "WEEK", "MONTH", "YEAR"] as const).map((value) => (
                    <NativeSelectOption key={value} value={value}>
                      {t(`preventive.units.${value}`)}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
            ) : (
              <p className="self-end pb-2 text-sm text-muted-foreground">
                {t("preventive.hoursUnit")}
              </p>
            )}
            <Field id="tp-lead" label={t("preventive.leadTime")}>
              <Input
                id="tp-lead"
                inputMode="numeric"
                value={lead}
                onChange={(e) => setLead(e.target.value)}
              />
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
            <Button type="submit" disabled={add.isPending || !jobPlan}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function triggerText(row: TemplatePmPlan, t: TFunction) {
  if (row.trigger_type === "METER") {
    return t("preventive.everyHours", { value: Number(row.meter_interval) });
  }
  return t("preventive.everyTime", {
    value: row.interval_value,
    unit: t(`preventive.units.${row.interval_unit}`),
  });
}

/** Onglet « Préventif » d'un modèle : plans recopiés sur chaque machine créée (lot 16.2). */
export function TemplatePmPlansTab({
  template,
  canEdit,
}: {
  template: MachineTemplate;
  canEdit: boolean;
}) {
  const { t } = useTranslation();
  const { data: rows = [] } = useTemplatePmPlans(template.id);
  const remove = useDeleteTemplatePmPlan(template.id);
  const [adding, setAdding] = useState(false);

  return (
    <div className="grid gap-4">
      <div className="flex items-center justify-between gap-4">
        <p className="text-sm text-muted-foreground">{t("preventive.templatePlansHint")}</p>
        {canEdit && (
          <Button onClick={() => setAdding(true)}>{t("preventive.addTemplatePlan")}</Button>
        )}
      </div>
      {!canEdit && template.status !== "DRAFT" && (
        <p className="text-sm text-muted-foreground">{t("preventive.templatePlansReadOnly")}</p>
      )}
      <table aria-label={t("preventive.templatePlans")} className="w-full max-w-3xl text-sm">
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            <th className="p-2 font-normal">{t("preventive.jobPlan")}</th>
            <th className="p-2 font-normal">{t("preventive.trigger")}</th>
            <th className="p-2 font-normal">{t("preventive.leadTime")}</th>
            {canEdit && <th className="p-2 font-normal" />}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="border-b last:border-0">
              <td className="p-2">
                <span className="font-mono">{row.job_plan_code}</span> · {row.job_plan_name}
              </td>
              <td className="p-2">{triggerText(row, t)}</td>
              <td className="p-2">{row.lead_time_days}</td>
              {canEdit && (
                <td className="p-2">
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={t("preventive.removeTemplatePlan", { code: row.job_plan_code })}
                    onClick={() =>
                      void remove
                        .mutateAsync(row.id)
                        .catch((error: unknown) =>
                          toast.error(firstError(error, t("common.unexpectedError"))),
                        )
                    }
                  >
                    <Trash2 className="size-4" aria-hidden />
                  </Button>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      {adding && <AddDialog templateId={template.id} onOpenChange={setAdding} />}
    </div>
  );
}
