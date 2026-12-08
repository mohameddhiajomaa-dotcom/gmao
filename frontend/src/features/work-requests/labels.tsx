import { Check } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { Urgency, WorkRequest } from "./api";

const URGENCY_CLASSES: Record<Urgency, string> = {
  URGENT: "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-200",
  NORMAL: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-100",
  LOW: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-200",
};

export function UrgencyBadge({ urgency }: { urgency: Urgency }) {
  const { t } = useTranslation();
  return (
    <Badge variant="outline" className={URGENCY_CLASSES[urgency]}>
      {t(`workRequests.urgencies.${urgency}`)}
    </Badge>
  );
}

/** Étape atteinte dans la frise : 0 soumise, 1 prise en charge, 2 en cours, 3 résolue. */
function stepOf(request: WorkRequest): number {
  if (request.status === "RESOLVED") return 3;
  if (request.status !== "CONVERTED") return 0;
  switch (request.work_order_state) {
    case "IN_PROGRESS":
    case "COMPLETED":
      return 2;
    case "CLOSED":
      return 3;
    default:
      return 1;
  }
}

const STEPS = ["submitted", "taken", "inProgress", "resolved"] as const;

/** Suivi de la demande par le demandeur (SPEC 5) : frise, ou issue du tri. */
export function RequestTimeline({ request }: { request: WorkRequest }) {
  const { t } = useTranslation();
  if (request.status === "REJECTED") {
    return (
      <div className="grid gap-1 text-sm">
        <p className="font-medium text-destructive">{t("workRequests.statuses.REJECTED")}</p>
        <p>{request.rejection_reason}</p>
      </div>
    );
  }
  if (request.status === "MERGED") {
    return (
      <p className="text-sm">
        {t("workRequests.mergedInto", { code: request.merged_into_code ?? "" })}
      </p>
    );
  }
  if (request.status === "CANCELLED") {
    return <p className="text-sm text-muted-foreground">{t("workRequests.statuses.CANCELLED")}</p>;
  }
  const current = stepOf(request);
  return (
    <ol className="flex flex-wrap items-center gap-2 text-xs" aria-label={t("workRequests.follow")}>
      {STEPS.map((step, index) => (
        <li key={step} className="flex items-center gap-2">
          <span
            aria-current={index === current ? "step" : undefined}
            className={cn(
              "flex items-center gap-1 rounded-full border px-2 py-0.5",
              index < current && "border-green-600 text-green-700 dark:text-green-400",
              index === current && "border-primary bg-primary text-primary-foreground",
              index > current && "text-muted-foreground",
            )}
          >
            {index < current && <Check className="size-3" aria-hidden />}
            {t(`workRequests.steps.${step}`)}
          </span>
          {index < STEPS.length - 1 && <span aria-hidden>—</span>}
        </li>
      ))}
    </ol>
  );
}
