import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { formatTimestamp } from "@/features/audit/format";
import { formatAmount } from "@/features/kpis/format";
import { usePermission } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { formatCost, formatDay } from "@/lib/format";
import { formatPrice } from "./format";
import { DelayBadges, ShipmentStatusBadge, TrackingStatusBadge } from "./labels";
import { ReceiveOrderDialog } from "./ReceiptDialog";
import { ReceiptDetailDialog } from "./ReceiptsSection";
import { useReceipts, type Receipt } from "./receipts-api";
import { PageHeader } from "@/components/page/PageHeader";
import { useOrderTracking, type TrackedLine } from "./tracking-api";

function isoDay(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function inDays(days: number): string {
  const date = new Date();
  date.setDate(date.getDate() + days);
  return isoDay(date);
}

/** Espace du magasinier : arrivées attendues à réceptionner, réceptions faites (valeurs en TND). */
export function ReceptionsPage() {
  const { t } = useTranslation();
  return (
    <div className="grid gap-4">
      <PageHeader
        title={t("purchasing.receipts.title")}
        description={t("purchasing.receipts.subtitle")}
      ></PageHeader>
      <Tabs defaultValue="awaited">
        <TabsList>
          <TabsTrigger value="awaited">{t("purchasing.receipts.awaited")}</TabsTrigger>
          <TabsTrigger value="done">{t("purchasing.receipts.done")}</TabsTrigger>
        </TabsList>
        <TabsContent value="awaited" className="pt-4">
          <AwaitedTab />
        </TabsContent>
        <TabsContent value="done" className="pt-4">
          <DoneTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}

function AwaitedTab() {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const canReceive = usePermission("purchasing.add_receipt");
  const [until, setUntil] = useState(() => inDays(7));
  const [receiving, setReceiving] = useState<string | null>(null);
  const { data } = useOrderTracking({ expected_before: until });
  const rows = data?.results ?? [];
  const groups = rows.reduce<Map<string, TrackedLine[]>>((map, row) => {
    map.set(row.order_id, [...(map.get(row.order_id) ?? []), row]);
    return map;
  }, new Map());
  const title = t("purchasing.receipts.awaited");
  const day = (value: string | null | undefined) => (value ? formatDay(value, language) : "—");

  return (
    <div className="grid gap-3">
      <label className="flex items-center gap-2 text-sm">
        {t("purchasing.receipts.expectedUntil")}
        <Input
          type="date"
          className="w-44"
          value={until}
          onChange={(event) => setUntil(event.target.value)}
        />
      </label>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" aria-label={title}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-1 pr-3 font-medium">{t("purchasing.tracking.order")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.orders.item")}</th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.receipts.remaining")}
              </th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.receipts.unitCostTnd")}
              </th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.tracking.expected")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.tracking.tracking")}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={7} className="py-3 text-muted-foreground">
                  {t("purchasing.receipts.awaitedEmpty")}
                </td>
              </tr>
            )}
            {[...groups.values()].map((lines) =>
              lines.map((row, index) => (
                <tr key={row.id} className="border-b tabular-nums">
                  <td className="py-1 pr-3">
                    {index === 0 && (
                      <>
                        <Link
                          to="/purchasing/orders/$orderId"
                          params={{ orderId: row.order_id }}
                          className="font-mono underline-offset-4 hover:underline"
                        >
                          {row.order_code}
                        </Link>
                        <span className="block text-xs text-muted-foreground">
                          {row.supplier_name}
                        </span>
                      </>
                    )}
                  </td>
                  <td className="py-1 pr-3">
                    {row.item_code && <span className="font-mono">{row.item_code}</span>}{" "}
                    {row.item_name ?? row.description}
                    {row.warehouse_code && (
                      <span className="block text-xs text-muted-foreground">
                        {row.warehouse_code}
                      </span>
                    )}
                  </td>
                  <td className="py-1 pr-3 text-right">{formatAmount(row.remaining, language)}</td>
                  <td className="py-1 pr-3 text-right">
                    {formatPrice(row.unit_cost_tnd, language, "TND")}
                  </td>
                  <td className="py-1 pr-3">{day(row.expected_on)}</td>
                  <td className="py-1 pr-3">
                    <div className="flex flex-wrap gap-1">
                      <TrackingStatusBadge status={row.tracking_status} />
                      {row.shipment_status && <ShipmentStatusBadge status={row.shipment_status} />}
                      <DelayBadges lateDays={row.late_days} atRisk={row.is_at_risk} />
                    </div>
                  </td>
                  <td className="py-1 text-right">
                    {index === 0 && canReceive && (
                      <Button
                        size="sm"
                        aria-label={t("purchasing.receipts.receiveOf", { code: row.order_code })}
                        onClick={() => setReceiving(row.order_id)}
                      >
                        {t("purchasing.receipts.receive")}
                      </Button>
                    )}
                  </td>
                </tr>
              )),
            )}
          </tbody>
        </table>
      </div>
      {receiving && <ReceiveOrderDialog orderId={receiving} onClose={() => setReceiving(null)} />}
    </div>
  );
}

function DoneTab() {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const [from, setFrom] = useState(() => inDays(-30));
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [shown, setShown] = useState<Receipt | null>(null);
  const { data } = useReceipts({ page, from, search });
  const rows = data?.results ?? [];
  const title = t("purchasing.receipts.done");

  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-end gap-3 text-sm">
        <label className="flex items-center gap-2">
          {t("purchasing.receipts.since")}
          <Input
            type="date"
            className="w-44"
            value={from}
            onChange={(event) => {
              setFrom(event.target.value);
              setPage(1);
            }}
          />
        </label>
        <Input
          className="w-60"
          aria-label={t("common.search")}
          placeholder={t("purchasing.receipts.searchHint")}
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
            setPage(1);
          }}
        />
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" aria-label={title}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-1 pr-3 font-medium">{t("purchasing.receipts.code")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.receipts.date")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.tracking.order")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.orders.supplier")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.receipts.by")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.receipts.deliveryNote")}</th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.receipts.rejectedLines")}
              </th>
              <th className="py-1 text-right font-medium">{t("purchasing.receipts.valueTnd")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={8} className="py-3 text-muted-foreground">
                  {t("purchasing.receipts.empty")}
                </td>
              </tr>
            )}
            {rows.map((receipt) => (
              <tr key={receipt.id} className="border-b tabular-nums">
                <td className="py-1 pr-3">
                  <Button
                    variant="link"
                    className="h-auto p-0 font-mono"
                    onClick={() => setShown(receipt)}
                  >
                    {receipt.code}
                  </Button>
                </td>
                <td className="py-1 pr-3">
                  {formatTimestamp(receipt.received_at, language, timeZone)}
                </td>
                <td className="py-1 pr-3">
                  <Link
                    to="/purchasing/orders/$orderId"
                    params={{ orderId: receipt.purchase_order }}
                    className="font-mono underline-offset-4 hover:underline"
                  >
                    {receipt.order_code}
                  </Link>
                </td>
                <td className="py-1 pr-3">{receipt.supplier_name}</td>
                <td className="py-1 pr-3">{receipt.received_by_name ?? "—"}</td>
                <td className="py-1 pr-3">{receipt.delivery_note_ref || "—"}</td>
                <td className="py-1 pr-3 text-right">{receipt.rejected_lines || "—"}</td>
                <td className="py-1 text-right">{formatCost(receipt.value_tnd, language)} TND</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {data && data.count > rows.length && (
        <div className="flex gap-2 text-sm">
          <Button
            variant="ghost"
            size="sm"
            disabled={!data.previous}
            onClick={() => setPage(page - 1)}
          >
            {t("common.previous")}
          </Button>
          <Button variant="ghost" size="sm" disabled={!data.next} onClick={() => setPage(page + 1)}>
            {t("common.next")}
          </Button>
        </div>
      )}
      {shown && <ReceiptDetailDialog receipt={shown} onClose={() => setShown(null)} />}
    </div>
  );
}
