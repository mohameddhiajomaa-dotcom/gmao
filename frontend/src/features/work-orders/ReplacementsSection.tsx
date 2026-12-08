import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { formatCost } from "@/lib/format";
import type { WorkOrder } from "./api";
import { useReplaceableComponents, useReplacements } from "./components-api";
import { ReplaceComponentDialog } from "./ReplaceComponentDialog";

/** Composants remplacés par l'OT (règle 5) et bouton « Remplacer un composant » (OT en cours,
 * pour qui peut sortir les pièces de l'OT). */
export function ReplacementsSection({ workOrder }: { workOrder: WorkOrder }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: me } = useMe();
  const canReplace =
    workOrder.base_state === "IN_PROGRESS" &&
    (workOrder.can_execute || hasPerm(me, "inventory.issue_stock", workOrder.site));
  const { data: rows = [] } = useReplacements(workOrder.id);
  const { data: nodes = [] } = useReplaceableComponents(workOrder.id, canReplace);
  const [open, setOpen] = useState(false);
  const date = new Intl.DateTimeFormat(language, {
    dateStyle: "short",
    timeStyle: "short",
    timeZone: me?.organisation?.timezone ?? "Africa/Tunis",
  });

  return (
    <>
      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("workOrders.replacement.none")}</p>
      ) : (
        <table className="w-full text-sm">
          <thead className="text-left text-muted-foreground">
            <tr>
              <th className="py-1 font-medium">{t("workOrders.replacement.component")}</th>
              <th className="py-1 font-medium">{t("workOrders.replacement.removed")}</th>
              <th className="py-1 font-medium">{t("workOrders.replacement.mounted")}</th>
              <th className="py-1 font-medium">{t("workOrders.replacement.on")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="border-t align-top">
                <td className="py-1.5">
                  <span className="font-mono">{row.asset_code}</span>
                  <div className="text-muted-foreground">{row.asset_name}</div>
                </td>
                <td className="py-1.5">
                  {row.replaced?.removal_reason_label ?? "—"}
                  {row.replaced?.removal_comment && (
                    <div className="text-muted-foreground">{row.replaced.removal_comment}</div>
                  )}
                </td>
                <td className="py-1.5">
                  <span className="font-mono">{row.item_code}</span> · {row.item_name} ×{" "}
                  {Number(row.quantity)}
                  {row.part_cost != null && (
                    <div className="text-muted-foreground">
                      {formatCost(row.part_cost, language)} {me?.organisation?.currency ?? "TND"}
                    </div>
                  )}
                </td>
                <td className="py-1.5">
                  {row.mounted_at ? date.format(new Date(row.mounted_at)) : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {canReplace && nodes.length > 0 && (
        <div>
          <Button variant="outline" size="sm" onClick={() => setOpen(true)}>
            {t("workOrders.replacement.action")}
          </Button>
        </div>
      )}
      {open && (
        <ReplaceComponentDialog
          workOrder={workOrder}
          nodes={nodes}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}
