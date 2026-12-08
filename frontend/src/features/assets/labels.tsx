import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { AssetStatus } from "./api";

// Codes couleur de 04-ecrans § 2.5 : statut et criticité.
const STATUS_CLASSES: Record<AssetStatus, string> = {
  IN_SERVICE: "bg-green-600 text-white",
  BROKEN_DOWN: "bg-red-600 text-white",
  IN_MAINTENANCE: "bg-orange-500 text-white",
  STOPPED: "bg-gray-400 text-white",
  DECOMMISSIONED: "bg-gray-700 text-white line-through",
};

const CRITICALITY_CLASSES: Record<string, string> = {
  A: "bg-red-600 text-white",
  B: "bg-amber-500 text-white",
  C: "bg-green-600 text-white",
};

export function AssetStatusBadge({ status, reason }: { status: AssetStatus; reason?: string }) {
  const { t } = useTranslation();
  return (
    <Badge className={cn("border-transparent", STATUS_CLASSES[status])} title={reason || undefined}>
      {t(`assets.statuses.${status}`)}
    </Badge>
  );
}

export function CriticalityBadge({ criticality }: { criticality: string | null | undefined }) {
  const { t } = useTranslation();
  if (!criticality) {
    return <Badge variant="outline">{t("assets.notAssessed")}</Badge>;
  }
  return (
    <Badge
      className={cn("border-transparent", CRITICALITY_CLASSES[criticality])}
      title={t("assets.criticality")}
    >
      {criticality}
    </Badge>
  );
}
