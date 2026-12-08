import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { formatAmount } from "@/features/kpis/format";
import { isApiError } from "@/lib/api/errors";
import { formatCost, toDecimal } from "@/lib/format";
import { usePurchaseOrder, type PurchaseOrder, type PurchaseOrderLine } from "./api";
import { formatPrice, lineName } from "./format";
import { NC_TYPES, useReceive, type ReceiptLineInput } from "./receipts-api";
import { useShipments } from "./tracking-api";
import { SerialNumbersInput } from "@/features/serials/SerialNumbersInput";

type Row = {
  received: string;
  accepted: string;
  acceptedTouched: boolean;
  ncType: string;
  ncDescription: string;
  lot: string;
  expires: string;
  serials: string[];
};
type RowErrors = Record<string, string>;

const ACTIVE = ["ANNOUNCED", "IN_TRANSIT", "AT_CUSTOMS"];

function remaining(line: PurchaseOrderLine): number {
  return Math.max(Number(line.quantity_ordered) - Number(line.quantity_received), 0);
}

/** Réception d'un BC chargé par son identifiant (espace « Réceptions »). */
export function ReceiveOrderDialog({ orderId, onClose }: { orderId: string; onClose: () => void }) {
  const { data: order } = usePurchaseOrder(orderId);
  if (!order) return null;
  return <ReceiptDialog order={order} onClose={onClose} />;
}

/** Réception totale ou partielle : reçu, accepté, refusé (non-conformité), lot ; coûts en TND. */
export function ReceiptDialog({ order, onClose }: { order: PurchaseOrder; onClose: () => void }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const receive = useReceive(order.id);
  const { data: shipments = [] } = useShipments(order.id);
  const active = shipments.filter((row) => ACTIVE.includes(row.status ?? "ANNOUNCED"));
  const open = order.lines.filter((line) => remaining(line) > 0);
  const [rows, setRows] = useState<Record<string, Row>>(() =>
    Object.fromEntries(
      open.map((line) => [
        line.id,
        {
          received: String(remaining(line)),
          accepted: String(remaining(line)),
          acceptedTouched: false,
          ncType: "",
          ncDescription: "",
          lot: "",
          expires: "",
          serials: [],
        },
      ]),
    ),
  );
  const [deliveryNote, setDeliveryNote] = useState("");
  const [shipment, setShipment] = useState("");
  const [errors, setErrors] = useState<Record<string, RowErrors>>({});
  const [general, setGeneral] = useState<string | null>(null);

  const change = (lineId: string, patch: Partial<Row>) =>
    setRows((current) => {
      const row = { ...current[lineId], ...patch };
      if ("received" in patch && !row.acceptedTouched) row.accepted = row.received;
      return { ...current, [lineId]: row };
    });

  function chooseShipment(id: string) {
    setShipment(id);
    const chosen = active.find((row) => row.id === id);
    if (!chosen) return;
    for (const line of open) {
      const shipped = chosen.lines
        .filter((row) => row.purchase_order_line === line.id)
        .reduce((total, row) => total + Number(row.quantity), 0);
      change(line.id, {
        received: String(shipped),
        accepted: String(shipped),
        acceptedTouched: false,
      });
    }
  }

  const value = (line: PurchaseOrderLine) =>
    line.unit_cost_tnd == null
      ? null
      : Number(toDecimal(rows[line.id]?.accepted || "0")) * Number(line.unit_cost_tnd);
  const total = open.reduce((sum, line) => sum + (value(line) ?? 0), 0);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setGeneral(null);
    const found: Record<string, RowErrors> = {};
    const submitted: PurchaseOrderLine[] = [];
    const lines: ReceiptLineInput[] = [];
    for (const line of open) {
      const row = rows[line.id];
      const received = Number(toDecimal(row.received || "0"));
      const accepted = Number(toDecimal(row.accepted || "0"));
      if (!(received > 0)) continue;
      const rowErrors: RowErrors = {};
      if (accepted < 0 || accepted > received) {
        rowErrors.quantity_accepted = t("purchasing.receipts.acceptedRange");
      }
      if (accepted < received) {
        if (!row.ncType) rowErrors.nc_type = t("purchasing.receipts.ncTypeRequired");
        if (!row.ncDescription.trim()) {
          rowErrors.nc_description = t("purchasing.receipts.ncDescriptionRequired");
        }
      }
      if (Object.keys(rowErrors).length > 0) found[line.id] = rowErrors;
      const payload: ReceiptLineInput = {
        line: line.id,
        quantity_received: toDecimal(row.received),
        quantity_accepted: toDecimal(row.accepted),
      };
      if (accepted < received) {
        payload.nc_type = row.ncType as ReceiptLineInput["nc_type"];
        payload.nc_description = row.ncDescription.trim();
      }
      if (line.item_tracking === "LOT") {
        if (row.lot.trim()) payload.lot_number = row.lot.trim();
        if (row.expires) payload.expires_on = row.expires;
      }
      if (line.item_tracking === "SERIAL") payload.serial_numbers = row.serials;
      submitted.push(line);
      lines.push(payload);
    }
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    if (lines.length === 0) {
      setGeneral(t("purchasing.receipts.nothing"));
      return;
    }
    try {
      const created = await receive.mutateAsync({
        delivery_note_ref: deliveryNote.trim(),
        ...(shipment ? { shipment } : {}),
        lines,
      });
      toast.success(t("purchasing.receipts.received", { code: created.code }));
      onClose();
    } catch (failure) {
      if (!isApiError(failure)) {
        setGeneral(t("common.unexpectedError"));
        return;
      }
      const byLine: Record<string, RowErrors> = {};
      const rest: string[] = [];
      for (const [key, messages] of Object.entries(failure.errors ?? {})) {
        const text = Array.isArray(messages) ? messages.join(" ") : String(messages);
        const match = /^lines\.(\d+)\.(\w+)$/.exec(key);
        const line = match ? submitted[Number(match[1])] : undefined;
        if (match && line) {
          byLine[line.id] = { ...byLine[line.id], [match[2]]: text };
        } else {
          rest.push(text);
        }
      }
      setErrors(byLine);
      setGeneral(
        rest.length > 0 ? rest.join(" ") : Object.keys(byLine).length ? null : failure.detail,
      );
    }
  }

  return (
    <Dialog open onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-5xl">
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <DialogHeader>
            <DialogTitle>{t("purchasing.receipts.receiveTitle", { code: order.code })}</DialogTitle>
            <DialogDescription>
              {order.supplier_name}
              {order.currency !== "TND" && order.exchange_rate
                ? ` · ${t("purchasing.receipts.rateShown", {
                    currency: order.currency,
                    rate: Number(order.exchange_rate),
                  })}`
                : ""}
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field id="receipt-note" label={t("purchasing.receipts.deliveryNote")}>
              <Input
                id="receipt-note"
                value={deliveryNote}
                maxLength={60}
                onChange={(event) => setDeliveryNote(event.target.value)}
              />
            </Field>
            {active.length > 0 && (
              <Field id="receipt-shipment" label={t("purchasing.receipts.shipment")}>
                <NativeSelect
                  id="receipt-shipment"
                  value={shipment}
                  onChange={(event) => chooseShipment(event.target.value)}
                >
                  <NativeSelectOption value="">
                    {t("purchasing.receipts.noShipment")}
                  </NativeSelectOption>
                  {active.map((row) => (
                    <NativeSelectOption key={row.id} value={row.id}>
                      {[row.supplier_shipment_ref, row.carrier_name, row.tracking_number]
                        .filter(Boolean)
                        .join(" · ") || t(`purchasing.shipments.modes.${row.transport_mode}`)}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
            )}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm" aria-label={t("purchasing.receipts.lines")}>
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-1 pr-2 font-medium">{t("purchasing.orders.item")}</th>
                  <th className="py-1 pr-2 text-right font-medium">
                    {t("purchasing.receipts.remaining")}
                  </th>
                  <th className="py-1 pr-2 text-right font-medium">
                    {t("purchasing.receipts.orderPrice")}
                  </th>
                  <th className="py-1 pr-2 text-right font-medium">
                    {t("purchasing.receipts.unitCostTnd")}
                  </th>
                  <th className="py-1 pr-2 font-medium">{t("purchasing.receipts.receivedQty")}</th>
                  <th className="py-1 pr-2 font-medium">{t("purchasing.receipts.accepted")}</th>
                  <th className="py-1 pr-2 text-right font-medium">
                    {t("purchasing.receipts.refused")}
                  </th>
                  <th className="py-1 pr-2 text-right font-medium">
                    {t("purchasing.receipts.valueTnd")}
                  </th>
                  <th className="py-1 font-medium">{t("purchasing.receipts.details")}</th>
                </tr>
              </thead>
              <tbody>
                {open.map((line) => {
                  const row = rows[line.id];
                  const name = lineName(line);
                  const rowErrors = errors[line.id] ?? {};
                  const refused =
                    Number(toDecimal(row.received || "0")) - Number(toDecimal(row.accepted || "0"));
                  const lineValue = value(line);
                  return (
                    <tr key={line.id} aria-label={name} className="border-b align-top tabular-nums">
                      <td className="py-1 pr-2">
                        {name}
                        {line.warehouse_code && (
                          <span className="block text-xs text-muted-foreground">
                            {line.warehouse_code}
                          </span>
                        )}
                      </td>
                      <td className="py-1 pr-2 text-right">
                        {formatAmount(String(remaining(line)), language)}
                      </td>
                      <td className="py-1 pr-2 text-right">
                        {formatPrice(line.unit_price, language, order.currency)}
                      </td>
                      <td className="py-1 pr-2 text-right">
                        {formatPrice(line.unit_cost_tnd, language, "TND")}
                      </td>
                      <td className="py-1 pr-2">
                        <Input
                          className="w-20 text-right"
                          inputMode="decimal"
                          aria-label={t("purchasing.receipts.receivedOf", { line: name })}
                          value={row.received}
                          onChange={(event) => change(line.id, { received: event.target.value })}
                        />
                        {rowErrors.quantity_received && (
                          <p className="text-xs text-destructive">{rowErrors.quantity_received}</p>
                        )}
                      </td>
                      <td className="py-1 pr-2">
                        <Input
                          className="w-20 text-right"
                          inputMode="decimal"
                          aria-label={t("purchasing.receipts.acceptedOf", { line: name })}
                          value={row.accepted}
                          onChange={(event) =>
                            change(line.id, { accepted: event.target.value, acceptedTouched: true })
                          }
                        />
                        {rowErrors.quantity_accepted && (
                          <p className="text-xs text-destructive">{rowErrors.quantity_accepted}</p>
                        )}
                      </td>
                      <td className="py-1 pr-2 text-right">
                        {refused > 0 ? formatAmount(String(refused), language) : "—"}
                      </td>
                      <td className="py-1 pr-2 text-right">
                        {lineValue == null ? "—" : `${formatCost(lineValue, language)} TND`}
                      </td>
                      <td className="grid gap-1 py-1">
                        {refused > 0 && (
                          <>
                            <NativeSelect
                              aria-label={t("purchasing.receipts.ncTypeOf", { line: name })}
                              value={row.ncType}
                              onChange={(event) => change(line.id, { ncType: event.target.value })}
                            >
                              <NativeSelectOption value="">
                                {t("purchasing.receipts.chooseNcType")}
                              </NativeSelectOption>
                              {NC_TYPES.map((type) => (
                                <NativeSelectOption key={type} value={type}>
                                  {t(`purchasing.nonconformities.types.${type}`)}
                                </NativeSelectOption>
                              ))}
                            </NativeSelect>
                            {rowErrors.nc_type && (
                              <p className="text-xs text-destructive">{rowErrors.nc_type}</p>
                            )}
                            <Input
                              aria-label={t("purchasing.receipts.ncDescriptionOf", { line: name })}
                              placeholder={t("purchasing.receipts.ncDescription")}
                              value={row.ncDescription}
                              onChange={(event) =>
                                change(line.id, { ncDescription: event.target.value })
                              }
                            />
                            {rowErrors.nc_description && (
                              <p className="text-xs text-destructive">{rowErrors.nc_description}</p>
                            )}
                          </>
                        )}
                        {line.item_tracking === "SERIAL" && (
                          <SerialNumbersInput
                            id={`receipt-serials-${line.id}`}
                            value={row.serials}
                            expected={Number(toDecimal(row.accepted || "0"))}
                            onChange={(serials) => change(line.id, { serials })}
                            error={rowErrors.serial_numbers}
                          />
                        )}
                        {line.item_tracking === "LOT" && (
                          <>
                            <Input
                              aria-label={t("purchasing.receipts.lotOf", { line: name })}
                              placeholder={t("purchasing.receipts.lot")}
                              value={row.lot}
                              onChange={(event) => change(line.id, { lot: event.target.value })}
                            />
                            {rowErrors.lot_number && (
                              <p className="text-xs text-destructive">{rowErrors.lot_number}</p>
                            )}
                            {line.item_has_expiry && (
                              <Input
                                type="date"
                                aria-label={t("purchasing.receipts.expiryOf", { line: name })}
                                value={row.expires}
                                onChange={(event) =>
                                  change(line.id, { expires: event.target.value })
                                }
                              />
                            )}
                            {rowErrors.expires_on && (
                              <p className="text-xs text-destructive">{rowErrors.expires_on}</p>
                            )}
                          </>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="ml-auto text-sm font-semibold tabular-nums">
            {t("purchasing.receipts.total")} : {formatCost(total, language)} TND
          </p>
          {general && <p className="text-sm text-destructive">{general}</p>}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={receive.isPending}>
              {t("purchasing.receipts.submit")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
