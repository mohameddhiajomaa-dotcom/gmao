import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import type { SerialState } from "./api";

const STATE_TONE: Record<SerialState, string> = {
  IN_STOCK: "bg-emerald-100 text-emerald-900",
  MOUNTED: "bg-sky-100 text-sky-900",
  REMOVED: "bg-amber-100 text-amber-900",
  IN_REPAIR: "bg-violet-100 text-violet-900",
  MISSING: "bg-red-100 text-red-900",
  RETURNED: "bg-slate-100 text-slate-800",
  SCRAPPED: "bg-slate-200 text-slate-700",
};

export function SerialStateBadge({ state, label }: { state: SerialState; label?: string }) {
  const { t } = useTranslation();
  return (
    <Badge variant="outline" className={`border-transparent ${STATE_TONE[state]}`}>
      {label ?? t(`serials.states.${state}`)}
    </Badge>
  );
}
