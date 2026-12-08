import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import type { ActionStatus, Band, FmeaStatus } from "./api";
import { BAND_TONE } from "./format";

const STATUS_TONE: Record<FmeaStatus, string> = {
  DRAFT: "bg-slate-100 text-slate-800",
  VALIDATED: "bg-emerald-100 text-emerald-900",
  ARCHIVED: "bg-slate-200 text-slate-600",
};

const ACTION_TONE: Record<ActionStatus, string> = {
  TODO: "bg-amber-100 text-amber-900",
  IN_PROGRESS: "bg-sky-100 text-sky-900",
  DONE: "bg-emerald-100 text-emerald-900",
};

export function FmeaStatusBadge({ status }: { status: FmeaStatus }) {
  const { t } = useTranslation();
  return (
    <Badge variant="outline" className={`border-transparent ${STATUS_TONE[status]}`}>
      {t(`reliability.statuses.${status}`)}
    </Badge>
  );
}

export function ActionStatusBadge({ status }: { status: ActionStatus }) {
  const { t } = useTranslation();
  return (
    <Badge variant="outline" className={`border-transparent ${ACTION_TONE[status]}`}>
      {t(`reliability.actionStatuses.${status}`)}
    </Badge>
  );
}

/** Criticité colorée selon les seuils de la grille ; « — » tant que la ligne n'est pas notée. */
export function CriticalityPill({ value, band }: { value: number | null; band: string }) {
  const { t } = useTranslation();
  const tone = BAND_TONE[(band as Band) ?? ""] ?? BAND_TONE[""];
  return (
    <span
      className={`inline-flex min-w-9 justify-center rounded px-1.5 py-0.5 font-semibold tabular-nums ${tone}`}
      title={band ? t(`reliability.bands.${band}`) : undefined}
    >
      {value ?? "—"}
      {band && <span className="sr-only"> · {t(`reliability.bands.${band}`)}</span>}
    </span>
  );
}
