import { useState, type FormEvent } from "react";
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
import { isApiError } from "@/lib/api/errors";
import { toDecimal } from "@/lib/format";
import { useDeclareMountedUnit } from "./api";

type Condition = "NEW" | "REPAIRED" | "USED";

/** « Déclarer l'unité montée » : reprise de l'existant sur un composant dont la pièce de
 *  remplacement est suivie par n° de série (lot 20.1). */
export function DeclareMountedUnitDialog({
  componentId,
  onClose,
}: {
  componentId: string;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const declare = useDeclareMountedUnit(componentId);
  const [number, setNumber] = useState("");
  const [condition, setCondition] = useState<Condition>("USED");
  const [cumulative, setCumulative] = useState("");
  const [sinceRepair, setSinceRepair] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!number.trim()) {
      setErrors({ serial_number: t("validation.required") });
      return;
    }
    try {
      await declare.mutateAsync({
        serial_number: number.trim(),
        condition,
        cumulative_usage: cumulative ? toDecimal(cumulative) : "0",
        usage_since_repair: sinceRepair ? toDecimal(sinceRepair) : null,
      });
      toast.success(t("serials.declared"));
      onClose();
    } catch (error) {
      if (isApiError(error)) {
        const fields = Object.fromEntries(
          Object.entries(error.errors ?? {}).map(([field, messages]) => [
            field,
            String((messages as string[])[0]),
          ]),
        );
        setErrors(Object.keys(fields).length ? fields : { general: error.detail });
      } else {
        toast.error(t("common.unexpectedError"));
      }
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("serials.declareTitle")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <p className="text-sm text-muted-foreground">{t("serials.declareHint")}</p>
          <Field id="declare-number" label={t("serials.number")} error={errors.serial_number}>
            <Input
              id="declare-number"
              value={number}
              onChange={(event) => setNumber(event.target.value)}
            />
          </Field>
          <Field id="declare-condition" label={t("serials.condition")}>
            <NativeSelect
              id="declare-condition"
              value={condition}
              onChange={(event) => setCondition(event.target.value as Condition)}
            >
              {(["NEW", "REPAIRED", "USED"] as const).map((value) => (
                <NativeSelectOption key={value} value={value}>
                  {t(`serials.conditions.${value}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field
              id="declare-cumulative"
              label={t("serials.cumulativeUsage")}
              error={errors.cumulative_usage}
            >
              <Input
                id="declare-cumulative"
                inputMode="decimal"
                value={cumulative}
                onChange={(event) => setCumulative(event.target.value)}
              />
            </Field>
            <Field
              id="declare-since-repair"
              label={t("serials.usageSinceRepair")}
              error={errors.usage_since_repair}
            >
              <Input
                id="declare-since-repair"
                inputMode="decimal"
                placeholder={t("serials.sinceRepairDefault")}
                value={sinceRepair}
                onChange={(event) => setSinceRepair(event.target.value)}
              />
            </Field>
          </div>
          {errors.general && (
            <p role="alert" className="text-sm text-destructive">
              {errors.general}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={declare.isPending}>
              {t("serials.declare")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
