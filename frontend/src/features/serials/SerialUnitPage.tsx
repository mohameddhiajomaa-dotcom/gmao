import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { usePermission } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { SendToRepairDialog } from "./RepairDialogs";
import { useRepairs } from "./repairs-api";
import { RepairsTable } from "./RepairsTable";
import { SerialStateBadge } from "./labels";
import { formatDay } from "@/lib/format";
import {
  downloadUnitLabels,
  useSerialUnit,
  useSerialUnitEvents,
  useSerialUnitMountings,
  useUpdateSerialUnit,
  type SerialUnit,
} from "./api";

function usage(value: string | number, unit: string, t: (key: string) => string) {
  return `${Number(value).toLocaleString()} ${t(`serials.usageUnits.${unit || "NONE"}`)}`;
}

function Where({ unit }: { unit: SerialUnit }) {
  const { t } = useTranslation();
  if (unit.state === "IN_STOCK") {
    return <span>{t("serials.inWarehouse", { code: unit.warehouse_code })}</span>;
  }
  if (unit.machine && unit.component) {
    return (
      <span>
        {t("serials.mountedOn")}{" "}
        <Link
          to="/assets/$assetId"
          params={{ assetId: unit.component }}
          className="font-mono underline-offset-2 hover:underline"
        >
          {unit.component_code}
        </Link>{" "}
        ({unit.machine_code})
      </span>
    );
  }
  return <span>{unit.site_code ? t("serials.lastSite", { code: unit.site_code }) : "—"}</span>;
}

function WarrantyForm({ unit }: { unit: SerialUnit }) {
  const { t } = useTranslation();
  const update = useUpdateSerialUnit(unit.id);
  const [warranty, setWarranty] = useState(unit.warranty_end ?? "");
  const [notes, setNotes] = useState(unit.notes ?? "");
  async function save() {
    try {
      await update.mutateAsync({ warranty_end: warranty || null, notes });
      toast.success(t("serials.saved"));
    } catch {
      toast.error(t("common.unexpectedError"));
    }
  }
  return (
    <div className="grid max-w-md gap-3">
      <div className="grid gap-1">
        <Label htmlFor="unit-warranty">{t("serials.warrantyEnd")}</Label>
        <Input
          id="unit-warranty"
          type="date"
          value={warranty}
          onChange={(event) => setWarranty(event.target.value)}
        />
      </div>
      <div className="grid gap-1">
        <Label htmlFor="unit-notes">{t("serials.notes")}</Label>
        <Textarea
          id="unit-notes"
          value={notes}
          onChange={(event) => setNotes(event.target.value)}
        />
      </div>
      <div>
        <Button size="sm" onClick={() => void save()} disabled={update.isPending}>
          {t("common.save")}
        </Button>
      </div>
    </div>
  );
}

/** Fiche d'une unité sérialisée : où elle est, usage, garantie, journal et poses (lot 20.1). */
export function SerialUnitPage({ unitId }: { unitId: string }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: me } = useMe();
  const { data: unit, isPending } = useSerialUnit(unitId);
  const { data: events = [] } = useSerialUnitEvents(unitId);
  const { data: mountings = [] } = useSerialUnitMountings(unitId);
  const canSeeRepairs = usePermission("work.view_componentrepair");
  const canSend = usePermission("work.add_componentrepair");
  const { data: repairs } = useRepairs({ serialUnit: unitId }, canSeeRepairs);
  const [sending, setSending] = useState(false);
  const moment = new Intl.DateTimeFormat(language, {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: me?.organisation?.timezone ?? "Africa/Tunis",
  });

  if (isPending) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  if (!unit) return <p className="text-muted-foreground">{t("serials.unknownUnit")}</p>;

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-1">
          <Link
            to="/items/$itemId"
            params={{ itemId: unit.item }}
            className="text-sm text-primary underline-offset-4 hover:underline"
          >
            {unit.item_code} · {unit.item_name}
          </Link>
          <h1 className="flex flex-wrap items-center gap-2 text-2xl font-semibold">
            <span className="font-mono">{unit.serial_number}</span>
            <SerialStateBadge state={unit.state} label={unit.state_display} />
            <Badge variant="secondary">{unit.condition_display}</Badge>
          </h1>
          <p className="text-sm text-muted-foreground">
            <Where unit={unit} />
          </p>
        </div>
        <div className="flex gap-2">
          {canSend && (unit.state === "REMOVED" || unit.state === "IN_STOCK") && (
            <Button size="sm" onClick={() => setSending(true)}>
              {t("repairs.send")}
            </Button>
          )}
          <Button variant="outline" size="sm" onClick={() => void downloadUnitLabels([unit.id])}>
            {t("serials.label")}
          </Button>
        </div>
        {sending && <SendToRepairDialog unit={unit} onClose={() => setSending(false)} />}
      </div>

      <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm md:grid-cols-4">
        <div>
          <dt className="text-muted-foreground">{t("serials.cumulativeUsage")}</dt>
          <dd className="tabular-nums">{usage(unit.cumulative_usage, unit.usage_unit, t)}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">{t("serials.usageSinceRepair")}</dt>
          <dd className="tabular-nums">{usage(unit.usage_since_repair, unit.usage_unit, t)}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">{t("serials.receivedOn")}</dt>
          <dd>{unit.received_on ? formatDay(unit.received_on, language) : "—"}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">{t("serials.supplier")}</dt>
          <dd>{unit.supplier_name ?? "—"}</dd>
        </div>
        {!unit.can_change && (
          <div>
            <dt className="text-muted-foreground">{t("serials.warrantyEnd")}</dt>
            <dd>{unit.warranty_end ? formatDay(unit.warranty_end, language) : "—"}</dd>
          </div>
        )}
      </dl>

      {unit.can_change && <WarrantyForm key={unit.id} unit={unit} />}

      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("serials.journal")}</h2>
        <ol aria-label={t("serials.journal")} className="grid gap-3 border-l pl-4">
          {events.map((event) => (
            <li key={event.id} className="relative grid gap-0.5 text-sm">
              <span
                aria-hidden
                className="absolute -left-[21px] top-1.5 size-2.5 rounded-full bg-primary"
              />
              <div className="font-medium">{event.event_display}</div>
              <div className="flex flex-wrap gap-x-2 text-muted-foreground">
                <span>{moment.format(new Date(event.at))}</span>
                {event.by_name && <span>· {event.by_name}</span>}
                {event.warehouse_code && <span>· {event.warehouse_code}</span>}
                {event.component_code && (
                  <span>
                    · {event.component_code}
                    {event.machine_code ? ` (${event.machine_code})` : ""}
                  </span>
                )}
                {event.work_order && event.work_order_code && (
                  <Link
                    to="/work-orders/$workOrderId"
                    params={{ workOrderId: event.work_order }}
                    className="font-mono underline-offset-2 hover:underline"
                  >
                    {event.work_order_code}
                  </Link>
                )}
              </div>
              {event.comment && <div>{event.comment}</div>}
            </li>
          ))}
        </ol>
      </section>

      {canSeeRepairs && (
        <section className="grid gap-2">
          <h2 className="text-lg font-semibold">{t("repairs.title")}</h2>
          <RepairsTable repairs={repairs?.results ?? []} />
        </section>
      )}

      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("serials.mountings")}</h2>
        {mountings.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("serials.noMounting")}</p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="py-2 pr-3 font-medium">{t("serials.component")}</th>
                <th className="py-2 pr-3 font-medium">{t("serials.mountedAt")}</th>
                <th className="py-2 pr-3 font-medium">{t("serials.removedAt")}</th>
                <th className="py-2 pr-3 font-medium">{t("serials.removalReason")}</th>
                <th className="py-2 pr-3 text-right font-medium">{t("serials.usage")}</th>
              </tr>
            </thead>
            <tbody>
              {mountings.map((row) => (
                <tr key={row.id} className="border-b">
                  <td className="py-2 pr-3">
                    <span className="font-mono">{row.component_code}</span> ({row.machine_code})
                  </td>
                  <td className="py-2 pr-3">
                    {row.mounted_at ? formatDay(row.mounted_at.slice(0, 10), language) : "—"}
                  </td>
                  <td className="py-2 pr-3">
                    {row.removed_at ? formatDay(row.removed_at.slice(0, 10), language) : "—"}
                  </td>
                  <td className="py-2 pr-3">
                    {row.removal_reason_label ?? ""}
                    {row.removal_destination
                      ? ` · ${t(`serials.destinations.${row.removal_destination}`)}`
                      : ""}
                  </td>
                  <td className="py-2 pr-3 text-right tabular-nums">
                    {row.usage != null ? usage(row.usage, unit.usage_unit, t) : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
