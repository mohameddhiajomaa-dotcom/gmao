import { ExternalLink } from "lucide-react";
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
import { formatAmount } from "@/features/kpis/format";
import { formatDay, toDecimal } from "@/lib/format";
import type { PurchaseOrder } from "./api";
import { ShipmentStatusBadge } from "./labels";
import { lineName } from "./format";
import { errorMessage } from "./messages";
import {
  useShipmentActions,
  useShipments,
  type CustomsStatus,
  type Shipment,
  type ShipmentStatus,
  type TransportMode,
} from "./tracking-api";

const MODES: TransportMode[] = ["ROAD", "SEA", "AIR", "EXPRESS", "SUPPLIER_DELIVERY"];
const CUSTOMS: CustomsStatus[] = ["NOT_REQUIRED", "PENDING", "CLEARED", "HELD"];
const SETTABLE: ShipmentStatus[] = ["ANNOUNCED", "IN_TRANSIT", "AT_CUSTOMS"];
const OPEN = ["SENT", "CONFIRMED", "PARTIALLY_RECEIVED"];
const ACTIVE: ShipmentStatus[] = ["ANNOUNCED", "IN_TRANSIT", "AT_CUSTOMS"];

/** Expéditions annoncées par le fournisseur (acheteur et magasinier). */
export function ShipmentsSection({
  order,
  canAnnounce,
  canUpdate,
}: {
  order: PurchaseOrder;
  canAnnounce: boolean;
  canUpdate: boolean;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: shipments = [] } = useShipments(order.id);
  const actions = useShipmentActions(order.id);
  const [announcing, setAnnouncing] = useState(false);
  const [editing, setEditing] = useState<Shipment | null>(null);
  const open = OPEN.includes(order.status);
  const title = t("purchasing.shipments.title");

  return (
    <section className="grid gap-2">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">{title}</h2>
        {canAnnounce && open && (
          <Button variant="outline" size="sm" onClick={() => setAnnouncing(true)}>
            {t("purchasing.shipments.announce")}
          </Button>
        )}
      </div>
      {shipments.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("purchasing.shipments.empty")}</p>
      ) : (
        <ul aria-label={title} className="grid gap-2 text-sm">
          {shipments.map((shipment) => (
            <li key={shipment.id} className="grid gap-1 rounded-md border p-2">
              <div className="flex flex-wrap items-center gap-2">
                <ShipmentStatusBadge status={shipment.status ?? "ANNOUNCED"} />
                <span>{t(`purchasing.shipments.modes.${shipment.transport_mode}`)}</span>
                {shipment.carrier_name && <span>· {shipment.carrier_name}</span>}
                {shipment.tracking_number && (
                  <span className="font-mono">· {shipment.tracking_number}</span>
                )}
                {shipment.tracking_url && (
                  <a
                    href={shipment.tracking_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 underline-offset-4 hover:underline"
                  >
                    {t("purchasing.shipments.follow")}
                    <ExternalLink className="size-3" aria-hidden />
                  </a>
                )}
                <span className="ml-auto text-muted-foreground">
                  {shipment.arrived_on
                    ? t("purchasing.shipments.arrivedOn", {
                        date: formatDay(shipment.arrived_on, language),
                      })
                    : shipment.eta
                      ? t("purchasing.shipments.etaShown", {
                          date: formatDay(shipment.eta, language),
                        })
                      : ""}
                </span>
              </div>
              <p className="text-muted-foreground">
                {t("purchasing.shipments.customs")} :{" "}
                {t(`purchasing.shipments.customsStatuses.${shipment.customs_status}`)}
                {shipment.customs_ref ? ` · ${shipment.customs_ref}` : ""}
                {shipment.forwarder_name ? ` · ${shipment.forwarder_name}` : ""}
              </p>
              <p>
                {shipment.lines
                  .map(
                    (row) =>
                      `${row.item_code ?? row.description} × ${formatAmount(row.quantity, language)}`,
                  )
                  .join(" · ")}
              </p>
              {canUpdate && ACTIVE.includes(shipment.status ?? "ANNOUNCED") && (
                <div className="flex gap-2">
                  <Button variant="outline" size="sm" onClick={() => setEditing(shipment)}>
                    {t("purchasing.shipments.update")}
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={actions.cancel.isPending}
                    onClick={() =>
                      actions.cancel
                        .mutateAsync(shipment.id)
                        .then(() => toast.success(t("purchasing.shipments.cancelled")))
                        .catch((error) =>
                          toast.error(errorMessage(error, t("common.unexpectedError"))),
                        )
                    }
                  >
                    {t("purchasing.shipments.cancel")}
                  </Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {announcing && (
        <ShipmentDialog order={order} shipments={shipments} onClose={() => setAnnouncing(false)} />
      )}
      {editing && (
        <ShipmentDialog
          order={order}
          shipments={shipments}
          shipment={editing}
          onClose={() => setEditing(null)}
        />
      )}
    </section>
  );
}

function ShipmentDialog({
  order,
  shipments,
  shipment,
  onClose,
}: {
  order: PurchaseOrder;
  shipments: Shipment[];
  shipment?: Shipment;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const { announce, update } = useShipmentActions(order.id);
  const editing = shipment !== undefined;
  const inTransit = (lineId: string) =>
    shipments
      .filter((row) => ACTIVE.includes(row.status ?? "ANNOUNCED"))
      .flatMap((row) => row.lines)
      .filter((row) => row.purchase_order_line === lineId)
      .reduce((total, row) => total + Number(row.quantity), 0);
  const open = order.lines.filter(
    (line) =>
      Number(line.quantity_ordered) - Number(line.quantity_received) - inTransit(line.id) > 0,
  );
  const [fields, setFields] = useState({
    supplier_shipment_ref: shipment?.supplier_shipment_ref ?? "",
    shipped_on: shipment?.shipped_on ?? "",
    transport_mode: shipment?.transport_mode ?? ("ROAD" as TransportMode),
    carrier_name: shipment?.carrier_name ?? "",
    tracking_number: shipment?.tracking_number ?? "",
    tracking_url: shipment?.tracking_url ?? "",
    forwarder_name: shipment?.forwarder_name ?? "",
    customs_status: shipment?.customs_status,
    customs_ref: shipment?.customs_ref ?? "",
    eta: shipment?.eta ?? "",
    status: shipment?.status ?? ("ANNOUNCED" as ShipmentStatus),
  });
  const [quantities, setQuantities] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      open.map((line) => [
        line.id,
        String(Number(line.quantity_ordered) - Number(line.quantity_received) - inTransit(line.id)),
      ]),
    ),
  );
  const [error, setError] = useState<string | null>(null);
  const set = (key: keyof typeof fields, value: string) => setFields({ ...fields, [key]: value });

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    const common = {
      supplier_shipment_ref: fields.supplier_shipment_ref.trim(),
      shipped_on: fields.shipped_on || null,
      transport_mode: fields.transport_mode,
      carrier_name: fields.carrier_name.trim(),
      tracking_number: fields.tracking_number.trim(),
      tracking_url: fields.tracking_url.trim(),
      forwarder_name: fields.forwarder_name.trim(),
      customs_ref: fields.customs_ref.trim(),
      eta: fields.eta || null,
      ...(fields.customs_status ? { customs_status: fields.customs_status } : {}),
    };
    try {
      if (editing) {
        await update.mutateAsync({ id: shipment.id, body: { ...common, status: fields.status } });
        toast.success(t("purchasing.shipments.updated"));
      } else {
        const lines = open
          .filter((line) => Number(toDecimal(quantities[line.id] ?? "0")) > 0)
          .map((line) => ({
            purchase_order_line: line.id,
            quantity: toDecimal(quantities[line.id]),
          }));
        await announce.mutateAsync({ ...common, lines });
        toast.success(t("purchasing.shipments.announced"));
      }
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <DialogHeader>
            <DialogTitle>
              {editing
                ? t("purchasing.shipments.updateTitle")
                : t("purchasing.shipments.announceTitle", { code: order.code })}
            </DialogTitle>
          </DialogHeader>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field id="shipment-ref" label={t("purchasing.shipments.reference")}>
              <Input
                id="shipment-ref"
                value={fields.supplier_shipment_ref}
                onChange={(event) => set("supplier_shipment_ref", event.target.value)}
              />
            </Field>
            <Field id="shipment-date" label={t("purchasing.shipments.shippedOn")}>
              <Input
                id="shipment-date"
                type="date"
                value={fields.shipped_on}
                onChange={(event) => set("shipped_on", event.target.value)}
              />
            </Field>
            <Field id="shipment-mode" label={t("purchasing.shipments.mode")}>
              <NativeSelect
                id="shipment-mode"
                value={fields.transport_mode}
                onChange={(event) => set("transport_mode", event.target.value)}
              >
                {MODES.map((mode) => (
                  <NativeSelectOption key={mode} value={mode}>
                    {t(`purchasing.shipments.modes.${mode}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="shipment-eta" label={t("purchasing.shipments.eta")}>
              <Input
                id="shipment-eta"
                type="date"
                value={fields.eta}
                onChange={(event) => set("eta", event.target.value)}
              />
            </Field>
            <Field id="shipment-carrier" label={t("purchasing.shipments.carrier")}>
              <Input
                id="shipment-carrier"
                value={fields.carrier_name}
                onChange={(event) => set("carrier_name", event.target.value)}
              />
            </Field>
            <Field id="shipment-tracking" label={t("purchasing.shipments.trackingNumber")}>
              <Input
                id="shipment-tracking"
                value={fields.tracking_number}
                onChange={(event) => set("tracking_number", event.target.value)}
              />
            </Field>
            <Field id="shipment-url" label={t("purchasing.shipments.trackingUrl")}>
              <Input
                id="shipment-url"
                type="url"
                value={fields.tracking_url}
                onChange={(event) => set("tracking_url", event.target.value)}
              />
            </Field>
            <Field id="shipment-forwarder" label={t("purchasing.shipments.forwarder")}>
              <Input
                id="shipment-forwarder"
                value={fields.forwarder_name}
                onChange={(event) => set("forwarder_name", event.target.value)}
              />
            </Field>
            <Field id="shipment-customs" label={t("purchasing.shipments.customs")}>
              <NativeSelect
                id="shipment-customs"
                value={fields.customs_status ?? ""}
                onChange={(event) => set("customs_status", event.target.value)}
              >
                {!editing && (
                  <NativeSelectOption value="">
                    {t("purchasing.shipments.customsAuto")}
                  </NativeSelectOption>
                )}
                {CUSTOMS.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`purchasing.shipments.customsStatuses.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="shipment-customs-ref" label={t("purchasing.shipments.customsRef")}>
              <Input
                id="shipment-customs-ref"
                value={fields.customs_ref}
                onChange={(event) => set("customs_ref", event.target.value)}
              />
            </Field>
            {editing && (
              <Field id="shipment-status" label={t("purchasing.shipments.status")}>
                <NativeSelect
                  id="shipment-status"
                  value={fields.status}
                  onChange={(event) => set("status", event.target.value)}
                >
                  {SETTABLE.map((value) => (
                    <NativeSelectOption key={value} value={value}>
                      {t(`purchasing.shipments.statuses.${value}`)}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
            )}
          </div>
          {!editing && (
            <div className="grid gap-2">
              {open.map((line) => (
                <Field
                  key={line.id}
                  id={`shipped-${line.id}`}
                  label={t("purchasing.shipments.quantityOf", { line: lineName(line) })}
                >
                  <Input
                    id={`shipped-${line.id}`}
                    inputMode="decimal"
                    value={quantities[line.id] ?? ""}
                    onChange={(event) =>
                      setQuantities({ ...quantities, [line.id]: event.target.value })
                    }
                  />
                </Field>
              ))}
            </div>
          )}
          {error && <p className="text-sm text-destructive">{error}</p>}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={announce.isPending || update.isPending}>
              {editing ? t("purchasing.shipments.save") : t("purchasing.shipments.submit")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
