import { useTranslation } from "react-i18next";
import { cn } from "@/lib/utils";
import type { WorkOrder } from "./api";

const PRIORITY_CLASSES: Record<number, string> = {
  1: "bg-red-600 text-white",
  2: "bg-orange-600 text-white",
  3: "bg-amber-500 text-white",
  4: "bg-blue-600 text-white",
  5: "bg-slate-500 text-white",
};

export function PriorityBadge({ priority }: { priority: number }) {
  const { t } = useTranslation();
  return (
    <span
      title={t(`workOrders.priorities.${priority}`)}
      className={cn(
        "inline-flex min-w-8 justify-center rounded-md px-1.5 text-xs font-semibold",
        PRIORITY_CLASSES[priority],
      )}
    >
      P{priority}
    </span>
  );
}

/** Statut à sa couleur (configurée dans le workflow). */
export function StatusBadge({ status }: { status: WorkOrder["status"] }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-sm">
      <span
        aria-hidden
        className="size-2.5 rounded-full"
        style={{ backgroundColor: status.color || "#9ca3af" }}
      />
      {status.label}
    </span>
  );
}
