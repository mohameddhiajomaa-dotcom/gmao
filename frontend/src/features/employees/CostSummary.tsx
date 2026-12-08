import { useTranslation } from "react-i18next";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { formatCost } from "@/lib/format";
import type { Employee } from "./api";

/** Coût standard du jour (métier principal × catégorie), pour qui lit les coûts horaires. */
export function CostSummary({ employee }: { employee: Employee }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  if (!hasPerm(me, "people.view_laborrate")) return null;
  const primary = employee.trades.find((row) => row.is_primary);
  const basis = [
    primary?.trade_name,
    employee.category && t(`employees.categories.${employee.category}`),
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <p className="text-sm text-muted-foreground">
      {employee.standard_cost
        ? t("employees.cost.applicable", {
            amount: formatCost(employee.standard_cost, i18n.resolvedLanguage ?? "fr"),
            basis,
          })
        : t("employees.cost.undefined")}
    </p>
  );
}
