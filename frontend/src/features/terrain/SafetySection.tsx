import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import type { ViewWorkOrder } from "./offline/overlay";
import { clock } from "./format";
import type { Entry } from "./types";

/** Sécurité : consignation avant de démarrer, déconsignation avant de terminer, permis. */
export function SafetySection({ wo, entry }: { wo: ViewWorkOrder; entry: Entry }) {
  const { t, i18n } = useTranslation();
  if (!wo.requires_loto && !wo.requires_permit) return null;
  const locks = wo.loto_steps.filter((step) => step.phase === "LOCK");
  const unlocks = wo.loto_steps.filter((step) => step.phase === "UNLOCK");
  const locked = locks.length > 0 && locks.every((step) => step.done_at);
  const canUnlock = wo.base_state === "IN_PROGRESS" && locked;
  const finished = wo.base_state === "COMPLETED";
  const rows = (steps: typeof locks, enabled: boolean) =>
    steps.map((step) => (
      <li key={step.id} className="flex items-center gap-2 rounded-md border p-2 text-sm">
        <div className="min-w-0 flex-1">
          <p className="font-medium">{step.isolation_point}</p>
          {step.instruction && <p className="text-xs text-muted-foreground">{step.instruction}</p>}
        </div>
        {step.done_at ? (
          <span className="text-xs text-emerald-700">
            {t("terrain.safety.doneAt", { time: clock(step.done_at, i18n.language) })}
          </span>
        ) : (
          <Button
            size="sm"
            disabled={!enabled || !wo.can_execute || finished}
            aria-label={`${t("terrain.safety.done")} : ${step.isolation_point} (${step.phase === "LOCK" ? t("terrain.safety.lock") : t("terrain.safety.unlock")})`}
            onClick={() => entry("loto.complete", { step: step.id })}
          >
            {t("terrain.safety.done")}
          </Button>
        )}
      </li>
    ));
  return (
    <section aria-label={t("terrain.safety.title")} className="grid gap-2">
      <h2 className="font-semibold">{t("terrain.safety.title")}</h2>
      {wo.requires_permit && (
        <p className={wo.permit_ok ? "text-sm text-emerald-700" : "text-sm text-amber-700"}>
          {t("terrain.safety.permit")} :{" "}
          {wo.permit_ok ? t("terrain.safety.permitOk") : t("terrain.safety.permitMissing")}
        </p>
      )}
      {locks.length > 0 && (
        <>
          <h3 className="text-sm font-medium">{t("terrain.safety.lock")}</h3>
          <ul className="grid gap-1.5">{rows(locks, !finished)}</ul>
        </>
      )}
      {unlocks.length > 0 && (
        <>
          <h3 className="text-sm font-medium">{t("terrain.safety.unlock")}</h3>
          {!canUnlock && !finished && (
            <p className="text-xs text-muted-foreground">{t("terrain.safety.unlockLater")}</p>
          )}
          <ul className="grid gap-1.5">{rows(unlocks, canUnlock)}</ul>
        </>
      )}
    </section>
  );
}
