import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { PurchaseOrderStatus, PurchaseRequestStatus } from "./api";
import type { LineTrackingStatus, ShipmentStatus } from "./tracking-api";

const REQUEST_CLASSES: Record<PurchaseRequestStatus, string> = {
  DRAFT: "bg-muted text-muted-foreground",
  SUBMITTED: "bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-100",
  APPROVED: "bg-emerald-100 text-emerald-900 dark:bg-emerald-900/40 dark:text-emerald-100",
  REJECTED: "bg-destructive/10 text-destructive",
  ORDERED: "bg-sky-100 text-sky-900 dark:bg-sky-900/40 dark:text-sky-100",
  CANCELLED: "bg-muted text-muted-foreground line-through",
};

const ORDER_CLASSES: Record<PurchaseOrderStatus, string> = {
  DRAFT: "bg-muted text-muted-foreground",
  SENT: "bg-sky-100 text-sky-900 dark:bg-sky-900/40 dark:text-sky-100",
  CONFIRMED: "bg-sky-100 text-sky-900 dark:bg-sky-900/40 dark:text-sky-100",
  PARTIALLY_RECEIVED: "bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-100",
  RECEIVED: "bg-emerald-100 text-emerald-900 dark:bg-emerald-900/40 dark:text-emerald-100",
  CLOSED: "bg-muted text-muted-foreground",
  CANCELLED: "bg-muted text-muted-foreground line-through",
};

export function RequestStatusBadge({ status }: { status: PurchaseRequestStatus }) {
  const { t } = useTranslation();
  return (
    <Badge className={cn(REQUEST_CLASSES[status])}>
      {t(`purchasing.requests.statuses.${status}`)}
    </Badge>
  );
}

export function OrderStatusBadge({ status }: { status: PurchaseOrderStatus }) {
  const { t } = useTranslation();
  return (
    <Badge className={cn(ORDER_CLASSES[status])}>{t(`purchasing.orders.statuses.${status}`)}</Badge>
  );
}

const TRACKING_CLASSES: Record<LineTrackingStatus, string> = {
  AWAITING_CONFIRMATION: "bg-muted text-muted-foreground",
  CONFIRMED: "bg-sky-100 text-sky-900 dark:bg-sky-900/40 dark:text-sky-100",
  SHIPPED: "bg-indigo-100 text-indigo-900 dark:bg-indigo-900/40 dark:text-indigo-100",
  AT_CUSTOMS: "bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-100",
  PARTIALLY_RECEIVED: "bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-100",
  RECEIVED: "bg-emerald-100 text-emerald-900 dark:bg-emerald-900/40 dark:text-emerald-100",
  CANCELLED: "bg-muted text-muted-foreground line-through",
};

export function TrackingStatusBadge({ status }: { status: LineTrackingStatus | "" }) {
  const { t } = useTranslation();
  if (!status) return null;
  return (
    <Badge className={cn(TRACKING_CLASSES[status])}>
      {t(`purchasing.tracking.statuses.${status}`)}
    </Badge>
  );
}

const SHIPMENT_CLASSES: Record<ShipmentStatus, string> = {
  ANNOUNCED: "bg-muted text-muted-foreground",
  IN_TRANSIT: "bg-indigo-100 text-indigo-900 dark:bg-indigo-900/40 dark:text-indigo-100",
  AT_CUSTOMS: "bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-100",
  DELIVERED: "bg-emerald-100 text-emerald-900 dark:bg-emerald-900/40 dark:text-emerald-100",
  CANCELLED: "bg-muted text-muted-foreground line-through",
};

export function ShipmentStatusBadge({ status }: { status: ShipmentStatus }) {
  const { t } = useTranslation();
  return (
    <Badge className={cn(SHIPMENT_CLASSES[status])}>
      {t(`purchasing.shipments.statuses.${status}`)}
    </Badge>
  );
}

/** Retard et risque d'une ligne suivie (calculés par l'API). */
export function DelayBadges({ lateDays, atRisk }: { lateDays: number; atRisk: boolean }) {
  const { t } = useTranslation();
  return (
    <>
      {lateDays > 0 && (
        <Badge className="bg-destructive/10 text-destructive">
          {t("purchasing.tracking.lateBy", { count: lateDays })}
        </Badge>
      )}
      {atRisk && (
        <Badge className="bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-100">
          {t("purchasing.tracking.atRisk")}
        </Badge>
      )}
    </>
  );
}
