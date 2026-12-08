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
import { useWarehouses } from "@/features/stock/api";
import { isApiError } from "@/lib/api/errors";
import { toDecimal } from "@/lib/format";
import { useLookupOptions, type WorkOrder } from "./api";
import { useStock } from "@/features/stock/api";
import { useReplaceComponent, type ReplaceableComponent } from "./components-api";
import { useItemTracking } from "@/features/serials/api";
import { SerialUnitPicker } from "@/features/serials/SerialUnitPicker";

type Destination = "REPAIR" | "STOCK" | "SCRAP";

function spareOf(node: ReplaceableComponent | undefined): ItemOption | null {
  if (!node?.spare_item) return null;
  return {
    id: node.spare_item,
    code: node.spare_item_code ?? "",
    name: node.spare_item_name ?? "",
  };
}

/** « Remplacer un composant » (règle 5) : dépose avec motif, pose de la pièce sortie du stock. */
export function ReplaceComponentDialog({
  workOrder,
  nodes,
  onClose,
}: {
  workOrder: WorkOrder;
  nodes: ReplaceableComponent[];
  onClose: () => void;
}) {
  const { t, i18n } = useTranslation();
  const english = (i18n.resolvedLanguage ?? "fr").startsWith("en");
  const { data: reasons = [] } = useLookupOptions("removal_reason");
  const { data: warehouses = [] } = useWarehouses(workOrder.site);
  const replace = useReplaceComponent(workOrder.id);
  const [componentId, setComponentId] = useState(nodes[0]?.id ?? "");
  const node = nodes.find((row) => row.id === componentId);
  const [item, setItem] = useState<ItemOption | null>(spareOf(nodes[0]));
  const [reason, setReason] = useState("");
  const [comment, setComment] = useState("");
  const [warehouse, setWarehouse] = useState("");
  const [quantity, setQuantity] = useState("1");
  // Lot 20.1 : unité posée, n° et destination de l'unité déposée.
  const [serialUnit, setSerialUnit] = useState<string[]>([]);
  const [removedNumber, setRemovedNumber] = useState("");
  const [destination, setDestination] = useState<Destination>("REPAIR");
  const [returnWarehouse, setReturnWarehouse] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const store = warehouse || warehouses.find((row) => row.is_default)?.id || "";
  const fetched = useItemTracking(item && item.id !== node?.spare_item ? item.id : null);
  const serial = (item?.id === node?.spare_item ? node?.tracking : fetched) === "SERIAL";
  const removedSerial = node?.tracking === "SERIAL" || Boolean(node?.mounted_unit);
  // Un autre magasin choisi : son stock disponible, pas celui du magasin principal (défaut 101).
  const { data: chosenStock } = useStock(
    { warehouse, item: item?.id },
    Boolean(warehouse && item?.id),
  );
  const available =
    warehouse && item?.id
      ? chosenStock
        ? Number(chosenStock.results[0]?.qty_available ?? 0)
        : null
      : node?.available != null
        ? Number(node.available)
        : null;

  function chooseComponent(id: string) {
    setComponentId(id);
    setItem(spareOf(nodes.find((row) => row.id === id)));
    setSerialUnit([]);
    setRemovedNumber("");
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const missing: Record<string, string> = {};
    if (!reason) missing.removal_reason = t("workOrders.replacement.reasonRequired");
    if (!item) missing.item = t("workOrders.replacement.itemRequired");
    if (serial && serialUnit.length !== 1) missing.serial_unit = t("serials.chooseUnit");
    setErrors(missing);
    if (Object.keys(missing).length || !item) return;
    try {
      await replace.mutateAsync({
        component: componentId,
        removal_reason: reason,
        removal_comment: comment.trim(),
        item: item.id,
        warehouse: store || null,
        quantity: serial ? "1" : toDecimal(quantity),
        ...(serial ? { serial_unit: serialUnit[0] } : {}),
        removed_unit_destination: removedSerial ? destination : "",
        removed_serial_number: removedSerial ? removedNumber.trim() : "",
        return_warehouse:
          removedSerial && destination === "STOCK" ? returnWarehouse || store || null : null,
      });
      toast.success(t("workOrders.replacement.done"));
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

  const general = errors.general ?? errors.work_order ?? errors.component;
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("workOrders.replacement.title")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <Field id="replace-component" label={t("workOrders.replacement.component")}>
            <NativeSelect
              id="replace-component"
              value={componentId}
              onChange={(event) => chooseComponent(event.target.value)}
            >
              {nodes.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {row.code} — {row.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          {available != null && (
            <p className="-mt-2 text-sm text-muted-foreground">
              {t("workOrders.replacement.available", { count: available })}
            </p>
          )}
          <Field
            id="replace-reason"
            label={t("workOrders.replacement.reason")}
            error={errors.removal_reason}
          >
            <NativeSelect
              id="replace-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            >
              <NativeSelectOption value="">
                {t("workOrders.replacement.chooseReason")}
              </NativeSelectOption>
              {reasons.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {english && row.label_en ? row.label_en : row.label_fr}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="replace-comment" label={t("workOrders.replacement.comment")}>
            <Textarea
              id="replace-comment"
              value={comment}
              onChange={(event) => setComment(event.target.value)}
            />
          </Field>
          <div className="grid gap-1.5">
            <ItemPicker
              id="replace-item"
              label={t("workOrders.replacement.newPart")}
              value={item}
              onChange={setItem}
            />
            {errors.item && <p className="text-sm text-destructive">{errors.item}</p>}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field
              id="replace-warehouse"
              label={t("workOrders.replacement.warehouse")}
              error={errors.warehouse}
            >
              <NativeSelect
                id="replace-warehouse"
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
            {!serial && (
              <Field id="replace-quantity" label={t("stock.quantity")} error={errors.quantity}>
                <Input
                  id="replace-quantity"
                  inputMode="decimal"
                  value={quantity}
                  onChange={(event) => setQuantity(event.target.value)}
                />
              </Field>
            )}
          </div>
          {serial && item && (
            <SerialUnitPicker
              id="replace-unit"
              item={item.id}
              warehouse={store}
              max={1}
              label={t("serials.unitToMount")}
              value={serialUnit}
              onChange={setSerialUnit}
              error={errors.serial_unit}
            />
          )}
          {removedSerial && (
            <fieldset className="grid gap-3 rounded-md border p-3">
              <legend className="px-1 text-sm font-medium">{t("serials.removedUnit")}</legend>
              {node?.mounted_unit ? (
                <p className="text-sm">
                  {t("serials.removedKnown")}{" "}
                  <span className="font-mono">{node.mounted_unit.serial_number}</span>
                </p>
              ) : (
                <Field
                  id="replace-removed-number"
                  label={t("serials.removedNumber")}
                  error={errors.removed_serial_number}
                >
                  <Input
                    id="replace-removed-number"
                    value={removedNumber}
                    onChange={(event) => setRemovedNumber(event.target.value)}
                  />
                </Field>
              )}
              <Field
                id="replace-destination"
                label={t("serials.destination")}
                error={errors.removed_unit_destination}
              >
                <NativeSelect
                  id="replace-destination"
                  value={destination}
                  onChange={(event) => setDestination(event.target.value as Destination)}
                >
                  {(["REPAIR", "STOCK", "SCRAP"] as const).map((value) => (
                    <NativeSelectOption key={value} value={value}>
                      {t(`serials.destinations.${value}`)}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
              {destination === "STOCK" && (
                <Field
                  id="replace-return-warehouse"
                  label={t("serials.returnWarehouse")}
                  error={errors.return_warehouse}
                >
                  <NativeSelect
                    id="replace-return-warehouse"
                    value={returnWarehouse || store}
                    onChange={(event) => setReturnWarehouse(event.target.value)}
                  >
                    {warehouses.map((row) => (
                      <NativeSelectOption key={row.id} value={row.id}>
                        {row.code} — {row.name}
                      </NativeSelectOption>
                    ))}
                  </NativeSelect>
                </Field>
              )}
            </fieldset>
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
            <Button type="submit" disabled={replace.isPending}>
              {t("workOrders.replacement.submit")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
