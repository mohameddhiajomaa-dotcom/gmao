import { Link, useParams } from "@tanstack/react-router";
import { ArrowLeft, Pause, Play } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { useTerrain } from "./offline/context";
import { ClosureSection } from "./ClosureSection";
import { elapsed } from "./format";
import { PartsSection } from "./PartsSection";
import { PhotosSection } from "./PhotosSection";
import { SafetySection } from "./SafetySection";
import { TasksSection } from "./TasksSection";
import { useNow } from "./useNow";

/**
 * Fiche OT terrain (lot 26.3, SPEC 15) : chronomètre, Démarrer et Terminer, puis Sécurité →
 * Tâches → Pièces → Photos → Clôture. Chaque geste est une saisie en file, visible tout de suite.
 */
export function TerrainWorkOrderPage() {
  const { t } = useTranslation();
  const { workOrderId } = useParams({ from: "/terrain/work-orders/$workOrderId" });
  const { view, record, online } = useTerrain();
  const wo = view?.workOrders.find((row) => row.id === workOrderId);
  const now = useNow(Boolean(wo?.timerStartedAt));
  if (!wo) {
    return (
      <div className="grid gap-3">
        <p className="text-sm">{t("terrain.workOrder.notFound")}</p>
        <Link to="/terrain" className="text-sm underline">
          {t("terrain.workOrder.back")}
        </Link>
      </div>
    );
  }
  const started = wo.base_state === "IN_PROGRESS";
  const finished = wo.base_state === "COMPLETED";
  const locks = wo.loto_steps.filter((step) => step.phase === "LOCK");
  const unlocks = wo.loto_steps.filter((step) => step.phase === "UNLOCK");
  const startBlocker =
    wo.requires_loto && (locks.length === 0 || locks.some((step) => !step.done_at))
      ? t("terrain.workOrder.startBlockedLoto")
      : wo.requires_permit && !wo.permit_ok
        ? t("terrain.workOrder.startBlockedPermit")
        : null;
  const completeBlocker = wo.timerStartedAt
    ? t("terrain.workOrder.completeBlockedTimer")
    : wo.requires_loto && (unlocks.length === 0 || unlocks.some((step) => !step.done_at))
      ? t("terrain.workOrder.completeBlockedUnlock")
      : null;
  const entry = (kind: Parameters<typeof record>[0], payload: Record<string, unknown> = {}) =>
    void record(kind, wo.id, { work_order: wo.id, ...payload });

  return (
    <div className="grid gap-5">
      <div className="grid gap-1">
        <Link to="/terrain" className="flex items-center gap-1 text-sm text-muted-foreground">
          <ArrowLeft className="size-4" aria-hidden />
          {t("terrain.workOrder.back")}
        </Link>
        <h1 className="text-xl font-semibold">
          {wo.code} · {wo.title}
        </h1>
        {wo.asset && (
          <p className="text-sm">
            {wo.asset.code} — {wo.asset.name}
          </p>
        )}
        {wo.place && <p className="text-xs text-muted-foreground">{wo.place}</p>}
        <p className="text-sm">{t(`terrain.states.${wo.base_state}`)}</p>
        {wo.description && <p className="text-sm text-muted-foreground">{wo.description}</p>}
        {online && (
          <Link
            to="/work-orders/$workOrderId"
            params={{ workOrderId: wo.id }}
            className="text-xs underline"
          >
            {t("terrain.workOrder.fullSheet")}
          </Link>
        )}
      </div>

      {!wo.can_execute && (
        <p className="text-sm text-destructive">{t("terrain.workOrder.notAllowed")}</p>
      )}

      <section
        aria-label={t("terrain.workOrder.chrono")}
        className="grid gap-2 rounded-lg border p-3"
      >
        <p className="text-center font-mono text-4xl tabular-nums" role="timer">
          {wo.timerStartedAt ? elapsed(wo.timerStartedAt, now) : "00:00:00"}
        </p>
        {wo.timerStartedAt ? (
          <Button size="lg" variant="secondary" onClick={() => entry("timer.stop")}>
            <Pause aria-hidden />
            {t("terrain.workOrder.timerStop")}
          </Button>
        ) : (
          <Button
            size="lg"
            disabled={!started || !wo.can_execute}
            onClick={() => entry("timer.start")}
          >
            <Play aria-hidden />
            {t("terrain.workOrder.timerStart")}
          </Button>
        )}
        {!started && !finished && (
          <p className="text-center text-xs text-muted-foreground">
            {t("terrain.workOrder.timerNeedsStart")}
          </p>
        )}
      </section>

      {!started && !finished && wo.can_start && (
        <div className="grid gap-1">
          <Button
            size="lg"
            disabled={Boolean(startBlocker)}
            onClick={() => entry("work_order.start")}
          >
            {t("terrain.workOrder.start")}
          </Button>
          {startBlocker && <p className="text-xs text-amber-700">{startBlocker}</p>}
        </div>
      )}

      <SafetySection wo={wo} entry={entry} />
      <TasksSection wo={wo} entry={entry} />
      <PartsSection wo={wo} entry={entry} />
      <PhotosSection wo={wo} />
      <ClosureSection key={JSON.stringify(wo.closure)} wo={wo} entry={entry} />

      {started && wo.can_complete && (
        <div className="grid gap-1">
          <Button
            size="lg"
            disabled={Boolean(completeBlocker)}
            onClick={() => entry("work_order.complete")}
          >
            {t("terrain.workOrder.complete")}
          </Button>
          {completeBlocker && <p className="text-xs text-amber-700">{completeBlocker}</p>}
        </div>
      )}
    </div>
  );
}
