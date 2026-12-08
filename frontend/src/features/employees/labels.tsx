import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { Employee } from "./api";

/** Statut de la fiche ; « Absent » est calculé (une absence couvre l'instant présent, lot 13.1). */
export function EmployeeStatusBadge({
  status,
  absent = false,
}: {
  status: Employee["status"];
  absent?: boolean;
}) {
  const { t } = useTranslation();
  const value = status ?? "ACTIVE";
  const shown = value === "ACTIVE" && absent ? "ABSENT" : value;
  return (
    <Badge
      className={cn(
        "border-transparent",
        shown === "ACTIVE" && "bg-green-600 text-white",
        shown === "ABSENT" && "bg-amber-500 text-white",
        shown === "INACTIVE" && "bg-gray-400 text-white",
      )}
    >
      {t(`employees.statuses.${shown}`)}
    </Badge>
  );
}

/** « Sous-traitant · <société> » pour un intervenant externe. */
export function ExternalChip({ employee }: { employee: Employee }) {
  const { t } = useTranslation();
  if (!employee.is_external) return null;
  return (
    <Badge variant="outline">
      {[t("employees.contracts.SUBCONTRACTOR"), employee.employer_company_name]
        .filter(Boolean)
        .join(" · ")}
    </Badge>
  );
}
