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
import { Textarea } from "@/components/ui/textarea";
import { useCompanyOptions } from "@/features/companies/api";
import { useWarehouses } from "@/features/stock/api";
import { isApiError } from "@/lib/api/errors";
import { toDecimal } from "@/lib/format";
import type { SerialUnit } from "./api";
import {
  useReturnFromRepair,
  useSendToRepair,
  type ComponentRepair,
  type RepairResult,
} from "./repairs-api";

function fieldErrors(error: unknown, fallback: string): Record<string, string> {
  if (!isApiError(error)) return { general: fallback };
  const fields = Object.fromEntries(
    Object.entries(error.errors ?? {}).map(([field, messages]) => [
      field,
      String((messages as string[])[0]),
    ]),
  );
  return Object.keys(fields).length ? fields : { general: error.detail };
}

/** « Envoyer en réparation » : interne (OT « Réparation de pièce ») ou externe (BC au
 *  réparateur), magasin de retour, retour prévu (lot 20.2). */
export function SendToRepairDialog({ unit, onClose }: { unit: SerialUnit; onClose: () => void }) {
  const { t } = useTranslation();
  const send = useSendToRepair();
  const { data: warehouses = [] } = useWarehouses(unit.site);
  const { data: companies = [] } = useCompanyOptions();
  const [kind, setKind] = useState<"INTERNAL" | "EXTERNAL">("INTERNAL");
  const [warehouse, setWarehouse] = useState(unit.warehouse ?? "");
  const [repairer, setRepairer] = useState("");
  const [price, setPrice] = useState("");
  const [expected, setExpected] = useState("");
  const [failure, setFailure] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const store = warehouse || warehouses.find((row) => row.is_default)?.id || "";

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (kind === "EXTERNAL" && !repairer) {
      setErrors({ repairer: t("validation.required") });
      return;
    }
    try {
      const repair = await send.mutateAsync({
        serial_unit: unit.id,
        repair_type: kind,
        warehouse: store || null,
        repairer: kind === "EXTERNAL" ? repairer : null,
        unit_price: kind === "EXTERNAL" && price ? toDecimal(price) : null,
        expected_return_on: expected || null,
        failure_description: failure.trim(),
      });
      toast.success(t("repairs.sent", { code: repair.code }));
      onClose();
    } catch (error) {
      setErrors(fieldErrors(error, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("repairs.sendTitle", { number: unit.serial_number })}</DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <Field id="repair-kind" label={t("repairs.type")} error={errors.repair_type}>
            <NativeSelect
              id="repair-kind"
              value={kind}
              onChange={(event) => setKind(event.target.value as "INTERNAL" | "EXTERNAL")}
            >
              <NativeSelectOption value="INTERNAL">
                {t("repairs.types.INTERNAL")}
              </NativeSelectOption>
              <NativeSelectOption value="EXTERNAL">
                {t("repairs.types.EXTERNAL")}
              </NativeSelectOption>
            </NativeSelect>
          </Field>
          {kind === "EXTERNAL" && (
            <div className="grid grid-cols-2 gap-3">
              <Field id="repair-repairer" label={t("repairs.repairer")} error={errors.repairer}>
                <NativeSelect
                  id="repair-repairer"
                  value={repairer}
                  onChange={(event) => setRepairer(event.target.value)}
                >
                  <NativeSelectOption value="">—</NativeSelectOption>
                  {companies.map((row) => (
                    <NativeSelectOption key={row.id} value={row.id}>
                      {row.name}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
              <Field id="repair-price" label={t("repairs.quote")} error={errors.unit_price}>
                <Input
                  id="repair-price"
                  inputMode="decimal"
                  value={price}
                  onChange={(event) => setPrice(event.target.value)}
                />
              </Field>
            </div>
          )}
          <div className="grid grid-cols-2 gap-3">
            <Field
              id="repair-warehouse"
              label={t("repairs.returnWarehouse")}
              error={errors.warehouse}
            >
              <NativeSelect
                id="repair-warehouse"
                value={store}
                onChange={(event) => setWarehouse(event.target.value)}
              >
                {warehouses.map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {row.code} — {row.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field
              id="repair-expected"
              label={t("repairs.expectedReturn")}
              error={errors.expected_return_on}
            >
              <Input
                id="repair-expected"
                type="date"
                value={expected}
                onChange={(event) => setExpected(event.target.value)}
              />
            </Field>
          </div>
          <Field id="repair-failure" label={t("repairs.failure")}>
            <Textarea
              id="repair-failure"
              value={failure}
              onChange={(event) => setFailure(event.target.value)}
            />
          </Field>
          {(errors.general || errors.serial_unit) && (
            <p role="alert" className="text-sm text-destructive">
              {errors.general ?? errors.serial_unit}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={send.isPending}>
              {t("repairs.send")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** « Retour de réparation » : réparée (en stock au CUMP), non réparée (de nouveau à réparer) ou
 *  mise au rebut ; coût et diagnostic. */
export function ReturnFromRepairDialog({
  repair,
  onClose,
}: {
  repair: ComponentRepair;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const back = useReturnFromRepair(repair.id);
  const { data: warehouses = [] } = useWarehouses(repair.site);
  const [result, setResult] = useState<RepairResult>("REPAIRED");
  const [cost, setCost] = useState("");
  const [warehouse, setWarehouse] = useState(repair.warehouse);
  const [diagnosis, setDiagnosis] = useState(repair.diagnosis ?? "");
  const [errors, setErrors] = useState<Record<string, string>>({});

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    try {
      await back.mutateAsync({
        result,
        cost: cost ? toDecimal(cost) : null,
        warehouse,
        diagnosis: diagnosis.trim(),
      });
      toast.success(t("repairs.returned"));
      onClose();
    } catch (error) {
      setErrors(fieldErrors(error, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("repairs.returnTitle", { code: repair.code })}</DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <p className="text-sm text-muted-foreground">
            {repair.item_code} · <span className="font-mono">{repair.serial_number}</span>
            {repair.repair_type === "EXTERNAL" && repair.purchase_order_code
              ? ` · ${t("repairs.viaOrder", { code: repair.purchase_order_code })}`
              : ""}
          </p>
          <Field id="return-result" label={t("repairs.result")} error={errors.result}>
            <NativeSelect
              id="return-result"
              value={result}
              onChange={(event) => setResult(event.target.value as RepairResult)}
            >
              {(["REPAIRED", "UNREPAIRED", "SCRAPPED"] as const).map((value) => (
                <NativeSelectOption key={value} value={value}>
                  {t(`repairs.results.${value}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field id="return-cost" label={t("repairs.cost")} error={errors.cost}>
              <Input
                id="return-cost"
                inputMode="decimal"
                placeholder={t("repairs.costDefault")}
                value={cost}
                onChange={(event) => setCost(event.target.value)}
              />
            </Field>
            {result === "REPAIRED" && (
              <Field
                id="return-warehouse"
                label={t("repairs.returnWarehouse")}
                error={errors.warehouse}
              >
                <NativeSelect
                  id="return-warehouse"
                  value={warehouse}
                  onChange={(event) => setWarehouse(event.target.value)}
                >
                  {warehouses.map((row) => (
                    <NativeSelectOption key={row.id} value={row.id}>
                      {row.code} — {row.name}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
            )}
          </div>
          <Field id="return-diagnosis" label={t("repairs.diagnosis")}>
            <Textarea
              id="return-diagnosis"
              value={diagnosis}
              onChange={(event) => setDiagnosis(event.target.value)}
            />
          </Field>
          {errors.general && (
            <p role="alert" className="text-sm text-destructive">
              {errors.general}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={back.isPending}>
              {t("repairs.confirmReturn")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
