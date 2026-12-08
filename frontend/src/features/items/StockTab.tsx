import { useTranslation } from "react-i18next";
import { formatAmount } from "@/features/kpis/format";
import { formatDay } from "@/lib/format";
import { useStock } from "@/features/stock/api";

/** Onglet « Stock » d'un article : soldes par magasin, dernier et prochain comptage, lots et
 * péremptions ; les mouvements ont leur onglet (bloc 5.2, E65). */
export function StockTab({ itemId }: { itemId: string }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: lines } = useStock({ item: itemId });
  const rows = lines?.results ?? [];
  const lots = rows.flatMap((line) =>
    line.lots.map((lot) => ({ ...lot, warehouse: line.warehouse_code })),
  );
  return (
    <div className="grid gap-6">
      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("stock.byWarehouse")}</h2>
        {rows.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("stock.empty")}</p>
        ) : (
          <table className="w-full text-sm" aria-label={t("stock.byWarehouse")}>
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="py-1 pr-3 font-medium">{t("stock.warehouse")}</th>
                <th className="py-1 pr-3 text-right font-medium">{t("stock.onHand")}</th>
                <th className="py-1 pr-3 text-right font-medium">{t("stock.reserved")}</th>
                <th className="py-1 pr-3 text-right font-medium">{t("stock.available")}</th>
                <th className="py-1 pr-3 text-right font-medium">{t("stock.onOrder")}</th>
                <th className="py-1 pr-3 text-right font-medium">{t("stock.inRepair")}</th>
                <th className="py-1 pr-3 text-right font-medium">{t("stock.averageCost")}</th>
                <th className="py-1 pr-3 text-right font-medium">{t("stock.value")}</th>
                <th className="py-1 pr-3 font-medium">{t("counts.lastCounted")}</th>
                <th className="py-1 font-medium">{t("counts.nextCount")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((line) => (
                <tr key={line.id} className="border-b tabular-nums">
                  <td className="py-1 pr-3">
                    {line.warehouse_code}
                    {line.default_bin_code ? ` · ${line.default_bin_code}` : ""}
                  </td>
                  <td className="py-1 pr-3 text-right">
                    {formatAmount(line.qty_on_hand, language)}
                  </td>
                  <td className="py-1 pr-3 text-right">
                    {formatAmount(line.qty_reserved, language)}
                  </td>
                  <td className="py-1 pr-3 text-right">
                    {formatAmount(line.qty_available, language)}
                  </td>
                  <td className="py-1 pr-3 text-right">
                    {formatAmount(line.qty_on_order, language)}
                  </td>
                  <td className="py-1 pr-3 text-right tabular-nums">
                    {formatAmount(line.qty_in_repair, language)}
                  </td>
                  <td className="py-1 pr-3 text-right">
                    {formatAmount(line.average_cost, language)}
                  </td>
                  <td className="py-1 pr-3 text-right">{formatAmount(line.value, language)}</td>
                  <td className="py-1 pr-3">
                    {line.last_counted_on
                      ? formatDay(line.last_counted_on, language)
                      : t("counts.never")}
                  </td>
                  <td className="py-1">
                    {line.next_count_on ? formatDay(line.next_count_on, language) : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      {lots.length > 0 && (
        <section className="grid gap-2">
          <h2 className="text-lg font-semibold">{t("stock.lots")}</h2>
          <ul className="grid gap-1 text-sm" aria-label={t("stock.lots")}>
            {lots.map((lot) => (
              <li
                key={`${lot.warehouse}-${lot.lot}`}
                className={lot.expired ? "text-destructive" : ""}
              >
                {t("stock.lot")} <span className="font-mono">{lot.number}</span> ·{" "}
                {formatAmount(lot.quantity, language)} · {lot.warehouse}
                {lot.expires_on ? ` · ${t("stock.expiresOnShort", { date: lot.expires_on })}` : ""}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
