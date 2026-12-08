import { Link } from "@tanstack/react-router";
import { Check } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { useAssetPosition } from "@/features/floor-plans/api";
import { useAssetHealth } from "@/features/health/api";
import { HealthBadge } from "@/features/health/HealthBadge";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { formatCost } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { BaseState, WorkOrder } from "./api";
import { PriorityBadge, StatusBadge } from "./labels";
import { useApplyTransition, useTransitions, type TransitionRow } from "./sheet-api";
import { openWorkOrderPdf } from "./closure-api";
import { TransitionDialog } from "./TransitionDialog";
import { failedTransition, transitionLabelKey } from "./transitions";

/** Chemin nominal de l'OT dans la frise ; les états d'attente se placent sur leur étape. */
const STEPS: BaseState[] = ["DRAFT", "APPROVED", "PLANNED", "IN_PROGRESS", "COMPLETED", "CLOSED"];
const STEP_OF: Partial<Record<BaseState, BaseState>> = {
  WAITING_APPROVAL: "DRAFT",
  WAITING_PARTS: "PLANNED",
};

export function WorkOrderHeader({ workOrder }: { workOrder: WorkOrder }) {
  const { t, i18n } = useTranslation();
  const { data: transitions = [] } = useTransitions(workOrder.id);
  const apply = useApplyTransition(workOrder.id);
  const [pending, setPending] = useState<TransitionRow | null>(null);
  const language = i18n.resolvedLanguage ?? "fr";
  const current = STEP_OF[workOrder.base_state] ?? workOrder.base_state;
  const currentIndex = STEPS.indexOf(current);
  const sameTarget = (row: TransitionRow) =>
    transitions.filter((other) => other.base_state === row.base_state).length > 1;
  const blocked = transitions.filter((row) => row.missing.length > 0);
  // Lot 19.1 : « Voir sur le plan » quand la machine de l'OT est placée sur un plan.
  const machineId = workOrder.machine?.id ?? (workOrder.asset || null);
  const { data: position } = useAssetPosition(machineId);
  // Refonte 1 : santé de la machine à côté de la machine, avec la lecture de la surveillance.
  const { data: me } = useMe();
  const canHealth = hasPerm(me, "monitoring.view_measurementpoint", workOrder.site);
  const { data: health } = useAssetHealth(machineId ?? "", canHealth && Boolean(machineId));

  async function run(row: TransitionRow) {
    if (row.comment_required) {
      setPending(row);
      return;
    }
    try {
      await apply.mutateAsync({ to_status: row.to_status, comment: "" });
      toast.success(t("workOrders.statusChanged", { status: row.label }));
    } catch (error) {
      failedTransition(error, t("common.unexpectedError"));
    }
  }

  const machine = workOrder.machine;
  const target = machine
    ? `${machine.code} › ${workOrder.asset_code}`
    : (workOrder.asset_code ?? workOrder.location_name ?? "");

  return (
    <section aria-labelledby="work-order-title" className="grid gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <h1 id="work-order-title" className="text-2xl font-semibold">
          <span className="font-mono text-muted-foreground">{workOrder.code}</span>{" "}
          {workOrder.title}
        </h1>
        <span className="rounded-md border px-2 text-sm">{workOrder.wo_type_label}</span>
        <PriorityBadge priority={workOrder.priority ?? 3} />
        <StatusBadge status={workOrder.status} />
        {workOrder.pm_plan_code && (
          <Link
            to="/preventive/plans"
            className="rounded-md border px-2 text-sm underline-offset-2 hover:underline"
          >
            {t("preventive.fromPlan", { code: workOrder.pm_plan_code })}
          </Link>
        )}
      </div>
      <p className="text-sm text-muted-foreground">
        {[target, workOrder.asset_name, workOrder.location_path.join(" › ")]
          .filter(Boolean)
          .join(" · ")}
        {workOrder.production_stopped && (
          <span className="font-medium text-destructive">
            {" "}
            · {t("workOrders.productionStopped")}
          </span>
        )}
        {workOrder.downtime_cost_per_hour && (
          <>
            {" · "}
            {t("workOrders.downtimeRate", {
              amount: formatCost(workOrder.downtime_cost_per_hour, language),
            })}
          </>
        )}
        {workOrder.work_request_code && (
          <> · {t("workOrders.fromRequest", { code: workOrder.work_request_code })}</>
        )}
        {workOrder.cost_center_code && (
          <> · {t("workOrders.costCenter", { code: workOrder.cost_center_code })}</>
        )}
        {health && machineId && (
          <>
            {" · "}
            <Link
              to="/assets/$assetId"
              params={{ assetId: machineId }}
              search={{ tab: "health" }}
              aria-label={t("workOrders.machineHealth", {
                score: health.score,
                band: t(`health.bands.${health.band}`),
              })}
              className="inline-flex items-center gap-1 align-middle"
            >
              {t("floorPlans.health")} <HealthBadge score={health.score} band={health.band} />
            </Link>
          </>
        )}
        {position && machineId && (
          <>
            {" · "}
            <Link
              to="/floor-plans"
              search={{ plan: position.floor_plan, asset: machineId }}
              className="text-primary underline-offset-2 hover:underline"
            >
              {t("floorPlans.seeOnPlan")}
            </Link>
          </>
        )}
      </p>
      <ol aria-label={t("workOrders.steps")} className="flex flex-wrap items-center gap-2 text-xs">
        {STEPS.map((step, index) => (
          <li key={step} className="flex items-center gap-2">
            <span
              aria-current={index === currentIndex ? "step" : undefined}
              className={cn(
                "flex items-center gap-1 rounded-full border px-2 py-0.5",
                index < currentIndex && "border-green-600 text-green-700 dark:text-green-400",
                index === currentIndex && "border-primary bg-primary text-primary-foreground",
                (index > currentIndex || currentIndex < 0) && "text-muted-foreground",
              )}
            >
              {index < currentIndex && <Check className="size-3" aria-hidden />}
              {t(`workOrders.states.${step}`)}
            </span>
            {index < STEPS.length - 1 && <span aria-hidden>—</span>}
          </li>
        ))}
      </ol>
      <div className="flex flex-wrap gap-2">
        <Button
          variant="outline"
          onClick={() =>
            openWorkOrderPdf(workOrder.id).catch(() => toast.error(t("common.unexpectedError")))
          }
        >
          {t("workOrders.pdf")}
        </Button>
      </div>
      {transitions.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {transitions.map((row) => (
            <Button
              key={row.to_status}
              variant={row.base_state === "CANCELLED" ? "outline" : "default"}
              disabled={row.missing.length > 0 || apply.isPending}
              onClick={() => run(row)}
            >
              {t(transitionLabelKey(row, workOrder.base_state))}
              {sameTarget(row) && ` (${row.label})`}
            </Button>
          ))}
        </div>
      )}
      {blocked.length > 0 && (
        <div
          role="note"
          className="rounded-md border border-amber-300 bg-amber-50 p-2 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
        >
          <p className="font-medium">{t("workOrders.missingConditions")}</p>
          <ul className="list-disc pl-5">
            {blocked.map((row) => (
              <li key={row.to_status}>
                {t(transitionLabelKey(row, workOrder.base_state))} : {row.missing.join(" · ")}
              </li>
            ))}
          </ul>
        </div>
      )}
      {pending && (
        <TransitionDialog
          workOrder={workOrder}
          transition={pending}
          onOpenChange={(open) => !open && setPending(null)}
        />
      )}
    </section>
  );
}
