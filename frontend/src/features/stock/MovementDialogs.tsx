import { useQuery } from "@tanstack/react-query";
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
import { ItemPicker, type ItemOption } from "@/features/items/ItemPicker";
import { useItemTracking } from "@/features/serials/api";
import { SerialNumbersInput } from "@/features/serials/SerialNumbersInput";
import { SerialUnitPicker } from "@/features/serials/SerialUnitPicker";
import { useWorkOrders } from "@/features/work-orders/api";
import { api } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import { ScanField } from "./ScanField";
import {
  useAdjust,
  useIssue,
  useLots,
  useReceive,
  useScrap,
  useTransfer,
  useWarehouses,
  type ScanResult,
} from "./api";

export type MovementKind = "receive" | "issue" | "transfer" | "adjust" | "scrap";

function useCostCenterOptions() {
  return useQuery({
    queryKey: ["cost-centers", "options"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/cost-centers/", {
        params: { query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Centres de coût indisponibles");
      return data.results.filter((row) => row.is_active !== false);
    },
  });
}

function useScrapReasons(enabled: boolean) {
  return useQuery({
    queryKey: ["lookups", "options", "scrap_reason"],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/lookups/", {
        params: { query: { domain: "scrap_reason", page_size: 100 } },
      });
      if (error || !data) throw error ?? new Error("Motifs indisponibles");
      return data.results.filter((row) => row.is_active !== false);
    },
  });
}

/** Entrée, sortie (imputée — règle 7), transfert, ajustement ou rebut ; accepte un code scanné. */
export function MovementDialog({ kind, onClose }: { kind: MovementKind; onClose: () => void }) {
  const { t } = useTranslation();
  const { data: warehouses = [] } = useWarehouses();
  const { data: centers = [] } = useCostCenterOptions();
  const { data: reasons = [] } = useScrapReasons(kind === "scrap");
  const { data: orders } = useWorkOrders({ open: true, pageSize: 50 }, kind === "issue");
  const [item, setItem] = useState<ItemOption | null>(null);
  const [warehouse, setWarehouse] = useState("");
  const [target, setTarget] = useState("");
  const [quantity, setQuantity] = useState("");
  const [unitCost, setUnitCost] = useState("");
  const [lotNumber, setLotNumber] = useState("");
  const [expiresOn, setExpiresOn] = useState("");
  const [lot, setLot] = useState("");
  const [workOrder, setWorkOrder] = useState("");
  const [costCenter, setCostCenter] = useState("");
  const [reason, setReason] = useState("");
  const [comment, setComment] = useState("");
  // Lot 20.1 : article suivi par n° de série — n° qui entrent, unités qui sortent.
  const [serialNumbers, setSerialNumbers] = useState<string[]>([]);
  const [serialUnits, setSerialUnits] = useState<string[]>([]);
  const [direction, setDirection] = useState<"missing" | "found">("missing");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const serial = useItemTracking(item?.id) === "SERIAL";
  const incoming = kind === "receive" || (kind === "adjust" && direction === "found");
  const serialCount = incoming ? serialNumbers.length : serialUnits.length;
  const { data: lots = [] } = useLots({ item: item?.id, warehouse: warehouse || undefined });
  const receive = useReceive();
  const issue = useIssue();
  const transfer = useTransfer();
  const adjust = useAdjust();
  const scrap = useScrap();
  const pending =
    receive.isPending ||
    issue.isPending ||
    transfer.isPending ||
    adjust.isPending ||
    scrap.isPending;

  function onScanned(result: ScanResult) {
    if (result.kind === "item") setItem({ id: result.id, code: result.code, name: result.label });
    if (result.kind === "bin" && result.warehouse) setWarehouse(result.warehouse);
    if (result.kind === "lot" && result.item) {
      setItem({ id: result.item, code: "", name: result.label });
      setLot(result.id);
    }
    // Lot 20.1 : une unité scannée choisit son article, son magasin et l'unité elle-même.
    if (result.kind === "serial" && result.item) {
      if (item?.id !== result.item) setItem({ id: result.item, code: "", name: result.label });
      if (result.warehouse) setWarehouse(result.warehouse);
      setSerialUnits((current) =>
        current.includes(result.id) ? current : [...current, result.id],
      );
    }
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setErrors({});
    if (!item || !warehouse) {
      setErrors({
        ...(item ? {} : { item: t("validation.required") }),
        ...(warehouse ? {} : { warehouse: t("validation.required") }),
      });
      return;
    }
    const base = {
      item: item.id,
      warehouse,
      comment,
      lot: lot || null,
      ...(serial && incoming ? { serial_numbers: serialNumbers } : {}),
      ...(serial && !incoming ? { serial_units: serialUnits } : {}),
    };
    const amount = serial ? String(serialCount) : quantity;
    try {
      if (kind === "receive") {
        await receive.mutateAsync({
          ...base,
          quantity: amount,
          unit_cost: unitCost || "0",
          lot_number: lotNumber,
          expires_on: expiresOn || null,
        });
      } else if (kind === "issue") {
        const result = await issue.mutateAsync({
          ...base,
          quantity,
          work_order: workOrder || null,
          cost_center: costCenter || null,
        });
        if (Number(result.shortfall) > 0) {
          toast.warning(t("stock.shortfall", { count: Number(result.shortfall) }));
        }
      } else if (kind === "transfer") {
        await transfer.mutateAsync({ ...base, target, quantity: amount });
      } else if (kind === "adjust") {
        const delta = serial ? (direction === "found" ? amount : `-${amount}`) : quantity;
        await adjust.mutateAsync({ ...base, delta });
      } else {
        await scrap.mutateAsync({ ...base, quantity: amount, reason: reason || null });
      }
      toast.success(t("stock.saved"));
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

  const general = errors.imputation ?? errors.general ?? errors.non_field_errors;
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t(`stock.kinds.${kind}`)}</DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <ScanField id="movement-scan" onResolved={onScanned} />
          <ItemPicker
            id="movement-item"
            label={t("stock.item")}
            value={item}
            onChange={(value) => {
              setItem(value);
              setLot("");
              setSerialNumbers([]);
              setSerialUnits([]);
            }}
          />
          {errors.item && <p className="text-sm text-destructive">{errors.item}</p>}
          <Field id="movement-warehouse" label={t("stock.warehouse")} error={errors.warehouse}>
            <NativeSelect
              id="movement-warehouse"
              value={warehouse}
              onChange={(event) => {
                setWarehouse(event.target.value);
                setSerialUnits([]);
              }}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {warehouses.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {row.code} · {row.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          {kind === "transfer" && (
            <Field id="movement-target" label={t("stock.target")} error={errors.target}>
              <NativeSelect
                id="movement-target"
                value={target}
                onChange={(event) => setTarget(event.target.value)}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {warehouses
                  .filter((row) => row.id !== warehouse)
                  .map((row) => (
                    <NativeSelectOption key={row.id} value={row.id}>
                      {row.code} · {row.name}
                    </NativeSelectOption>
                  ))}
              </NativeSelect>
            </Field>
          )}
          {serial && kind === "issue" && (
            <p role="note" className="rounded-md border border-amber-300 bg-amber-50 p-2 text-sm">
              {t("serials.issueRefused")}
            </p>
          )}
          {serial && kind === "adjust" && (
            <Field id="movement-direction" label={t("serials.adjustDirection")}>
              <NativeSelect
                id="movement-direction"
                value={direction}
                onChange={(event) => setDirection(event.target.value as "missing" | "found")}
              >
                <NativeSelectOption value="missing">{t("serials.missing")}</NativeSelectOption>
                <NativeSelectOption value="found">{t("serials.found")}</NativeSelectOption>
              </NativeSelect>
            </Field>
          )}
          {serial && kind !== "issue" ? (
            incoming ? (
              <SerialNumbersInput
                id="movement-serials"
                value={serialNumbers}
                onChange={setSerialNumbers}
                error={errors.serial_numbers ?? errors.quantity ?? errors.delta}
              />
            ) : (
              <SerialUnitPicker
                id="movement-units"
                item={item?.id ?? ""}
                warehouse={warehouse}
                value={serialUnits}
                onChange={setSerialUnits}
                error={errors.serial_units ?? errors.quantity ?? errors.delta}
              />
            )
          ) : (
            <Field
              id="movement-quantity"
              label={t(kind === "adjust" ? "stock.delta" : "stock.quantity")}
              error={errors.quantity ?? errors.delta}
            >
              <Input
                id="movement-quantity"
                inputMode="decimal"
                value={quantity}
                onChange={(event) => setQuantity(event.target.value)}
              />
            </Field>
          )}
          {kind === "receive" ? (
            <>
              <Field id="movement-cost" label={t("stock.unitCost")} error={errors.unit_cost}>
                <Input
                  id="movement-cost"
                  inputMode="decimal"
                  value={unitCost}
                  onChange={(event) => setUnitCost(event.target.value)}
                />
              </Field>
              <Field
                id="movement-lot-number"
                label={t("stock.lotNumber")}
                error={errors.lot_number}
              >
                <Input
                  id="movement-lot-number"
                  value={lotNumber}
                  onChange={(event) => setLotNumber(event.target.value)}
                />
              </Field>
              <Field id="movement-expiry" label={t("stock.expiresOn")} error={errors.expires_on}>
                <Input
                  id="movement-expiry"
                  type="date"
                  value={expiresOn}
                  onChange={(event) => setExpiresOn(event.target.value)}
                />
              </Field>
            </>
          ) : (
            lots.length > 0 && (
              <Field id="movement-lot" label={t("stock.lot")} error={errors.lot}>
                <NativeSelect
                  id="movement-lot"
                  value={lot}
                  onChange={(event) => setLot(event.target.value)}
                >
                  <NativeSelectOption value="">{t("stock.lotAuto")}</NativeSelectOption>
                  {lots.map((row) => (
                    <NativeSelectOption key={row.id} value={row.id}>
                      {row.number}
                      {row.expires_on ? ` · ${row.expires_on}` : ""}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
            )
          )}
          {kind === "issue" && (
            <>
              <Field
                id="movement-work-order"
                label={t("stock.workOrder")}
                error={errors.work_order}
              >
                <NativeSelect
                  id="movement-work-order"
                  value={workOrder}
                  onChange={(event) => setWorkOrder(event.target.value)}
                >
                  <NativeSelectOption value="">—</NativeSelectOption>
                  {(orders?.results ?? []).map((row) => (
                    <NativeSelectOption key={row.id} value={row.id}>
                      {row.code} · {row.title}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
              <Field
                id="movement-cost-center"
                label={t("stock.costCenter")}
                error={errors.cost_center}
              >
                <NativeSelect
                  id="movement-cost-center"
                  value={costCenter}
                  onChange={(event) => setCostCenter(event.target.value)}
                >
                  <NativeSelectOption value="">—</NativeSelectOption>
                  {centers.map((row) => (
                    <NativeSelectOption key={row.id} value={row.id}>
                      {row.code} · {row.name}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
            </>
          )}
          {kind === "scrap" && (
            <Field id="movement-reason" label={t("stock.reason")} error={errors.reason}>
              <NativeSelect
                id="movement-reason"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {reasons.map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {row.label_fr}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
          )}
          {(kind === "adjust" || kind === "scrap" || kind === "receive") && (
            <Field id="movement-comment" label={t("stock.comment")} error={errors.comment}>
              <Textarea
                id="movement-comment"
                value={comment}
                onChange={(event) => setComment(event.target.value)}
              />
            </Field>
          )}
          {general && (
            <p role="alert" className="text-sm text-destructive">
              {general}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={pending || (serial && kind === "issue")}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
