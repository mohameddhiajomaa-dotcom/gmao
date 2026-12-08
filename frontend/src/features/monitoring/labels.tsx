import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

const TONE: Record<string, string> = {
  NORMAL: "bg-emerald-100 text-emerald-900",
  WARNING: "bg-amber-100 text-amber-900",
  ALARM: "bg-red-100 text-red-900",
};

/** État d'un point ou niveau d'une alerte : normal, alerte, alarme. */
export function StatusBadge({ status }: { status: string | null | undefined }) {
  const { t } = useTranslation();
  if (!status) return <span className="text-muted-foreground">—</span>;
  return (
    <Badge variant="outline" className={cn("border-transparent", TONE[status])}>
      {t(`monitoring.status.${status}`)}
    </Badge>
  );
}
