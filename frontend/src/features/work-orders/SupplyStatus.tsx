import { useTranslation } from "react-i18next";
import type { components } from "@/lib/api/schema";
import { formatDay } from "@/lib/format";
import { useParts } from "./resources-api";

type Supply = components["schemas"]["SupplyRef"];

/** Commande qui sert une pièce d'OT : BC, arrivée prévue (ou date promise) et retard. */
export function SupplyStatus({ supply }: { supply: Supply }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const date = supply.expected_on ?? supply.promised_on;
  return (
    <span className="block text-xs text-muted-foreground">
      {t("purchasing.tracking.supplyLine", {
        code: supply.order_code,
        date: date ? formatDay(date, language) : t("purchasing.tracking.noDate"),
      })}
      {supply.late_days > 0 && (
        <span className="font-medium text-destructive">
          {" · "}
          {t("purchasing.tracking.lateShort", { count: supply.late_days })}
        </span>
      )}
    </span>
  );
}

/** Bandeau d'un OT en attente de pièces : les pièces commandées et leur retard (SPEC 11.6). */
export function AwaitedPartsBanner({ workOrderId }: { workOrderId: string }) {
  const { t } = useTranslation();
  const { data: parts = [] } = useParts(workOrderId);
  const awaited = parts.filter((part) => part.supply);
  const title = t("purchasing.tracking.awaitedTitle");
  if (awaited.length === 0) return null;
  return (
    <section
      aria-label={title}
      className="grid gap-1 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-800 dark:bg-amber-950/40"
    >
      <h2 className="font-medium">{title}</h2>
      <ul className="grid gap-1">
        {awaited.map((part) => (
          <li key={part.id}>
            <span>{part.item_name ?? part.description}</span>
            {part.supply && <SupplyStatus supply={part.supply} />}
          </li>
        ))}
      </ul>
    </section>
  );
}
