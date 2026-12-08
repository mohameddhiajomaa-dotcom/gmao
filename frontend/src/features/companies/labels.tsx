import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { CompanyStatus } from "./api";

/** Couleurs des statuts (04-ecrans § 2.5) : agréé vert, en évaluation ambre, bloqué rouge. */
const STATUS_CLASSES: Record<CompanyStatus, string> = {
  APPROVED: "border-transparent bg-green-600 text-white",
  UNDER_EVALUATION: "border-transparent bg-amber-500 text-white",
  BLOCKED: "border-transparent bg-red-600 text-white",
};

export function CompanyStatusBadge({ status }: { status: CompanyStatus }) {
  const { t } = useTranslation();
  return <Badge className={cn(STATUS_CLASSES[status])}>{t(`companies.statuses.${status}`)}</Badge>;
}
