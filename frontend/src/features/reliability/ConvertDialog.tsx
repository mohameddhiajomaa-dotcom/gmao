import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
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
import { AssetPicker, type AssetOption } from "@/features/assets/AssetPicker";
import { useJobPlans } from "@/features/preventive/api";
import { errorMessage } from "@/features/purchasing/messages";
import { useFmeaActions, type Fmea, type FmeaConvertResult, type FmeaLine } from "./api";

const UNITS = ["DAY", "WEEK", "MONTH", "YEAR"] as const;

/** « Créer un plan préventif » depuis une action : boîte pré-remplie, une confirmation. */
export function ConvertDialog({
  fmea,
  line,
  onClose,
}: {
  fmea: Fmea;
  line: FmeaLine;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const actions = useFmeaActions(fmea.id);
  const { data: jobPlans = [] } = useJobPlans();
  const active = jobPlans.filter((plan) => plan.status === "ACTIVE");
  const [asset, setAsset] = useState<AssetOption | null>(null);
  const [jobPlan, setJobPlan] = useState("");
  const [value, setValue] = useState("6");
  const [unit, setUnit] = useState<(typeof UNITS)[number]>("MONTH");
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<FmeaConvertResult | null>(null);

  async function submit() {
    setError(null);
    if (fmea.is_generic && !asset) {
      setError(t("reliability.convertNeedsAsset"));
      return;
    }
    try {
      setResult(
        await actions.convert.mutateAsync({
          lineId: line.id,
          body: {
            asset: fmea.is_generic ? asset?.id : null,
            job_plan: jobPlan || null,
            interval_value: Number(value) || 6,
            interval_unit: unit,
          },
        }),
      );
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("reliability.convertTitle", { sequence: line.sequence })}</DialogTitle>
        </DialogHeader>
        {result ? (
          <p className="text-sm">
            {t("reliability.converted", {
              plan: result.pm_plan_code,
              jobPlan: result.job_plan_code,
            })}{" "}
            <Link to="/preventive/plans" className="underline underline-offset-4">
              {t("reliability.openPlans")}
            </Link>
          </p>
        ) : (
          <>
            <p className="text-sm">{line.recommended_action}</p>
            {fmea.is_generic ? (
              <AssetPicker
                id="convert-asset"
                label={t("reliability.convertAsset", { type: fmea.asset_class_name })}
                value={asset}
                onChange={setAsset}
              />
            ) : (
              <p className="text-sm text-muted-foreground">
                {t("reliability.convertTarget", { code: fmea.asset_code, name: fmea.asset_name })}
              </p>
            )}
            <Field
              id="convert-job-plan"
              label={t("reliability.convertJobPlan")}
              hint={t("reliability.convertJobPlanHint")}
            >
              <NativeSelect
                id="convert-job-plan"
                className="w-full"
                value={jobPlan}
                onChange={(event) => setJobPlan(event.target.value)}
              >
                <NativeSelectOption value="">{t("reliability.newJobPlan")}</NativeSelectOption>
                {active.map((plan) => (
                  <NativeSelectOption key={plan.id} value={plan.id}>
                    {plan.code} · {plan.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <div className="flex items-end gap-2">
              <Field id="convert-every" label={t("reliability.convertEvery")}>
                <Input
                  id="convert-every"
                  type="number"
                  min="1"
                  className="w-24"
                  value={value}
                  onChange={(event) => setValue(event.target.value)}
                />
              </Field>
              <NativeSelect
                aria-label={t("reliability.convertUnit")}
                value={unit}
                onChange={(event) => setUnit(event.target.value as (typeof UNITS)[number])}
              >
                {UNITS.map((option) => (
                  <NativeSelectOption key={option} value={option}>
                    {t(`reliability.units.${option}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </div>
          </>
        )}
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            {result ? t("common.close") : t("common.cancel")}
          </Button>
          {!result && (
            <Button disabled={actions.convert.isPending} onClick={() => void submit()}>
              {t("reliability.convertConfirm")}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
