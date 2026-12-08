import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useOrgPermission } from "@/lib/auth/permissions";
import { formatPrice, formatRate, formatScore } from "./format";
import { errorMessage } from "./messages";
import { CRITERIA, useItemRanking, useMakeMain, type RankingRow } from "./scoring-api";

/** Classement des fournisseurs d'un article (AHP + somme pondérée), en tête de l'onglet
 * « Fournisseurs et prix » ; « Nommer principal » sur le premier s'il ne l'est pas. */
export function ItemRankingSection({ itemId }: { itemId: string }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data } = useItemRanking(itemId);
  const canChange = useOrgPermission("purchasing.change_supplieritem");
  const makeMain = useMakeMain();
  const title = t("purchasing.ranking.itemTitle");
  if (!data || data.rows.length === 0) return null;
  const criterion = (code: string) => t(`purchasing.scoring.criteria.${code}`);
  const detail = (row: RankingRow) =>
    CRITERIA.map(
      (code) => `${criterion(code)} ${formatScore(row.scores[code] ?? 0, language)}`,
    ).join(" · ");

  return (
    <section className="grid gap-2">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold">{title}</h2>
        <p className="text-xs text-muted-foreground">
          {t("purchasing.ranking.weights")}{" "}
          {CRITERIA.map(
            (code) => `${criterion(code)} ${formatRate(data.weights[code], language)}`,
          ).join(" · ")}{" "}
          ·{" "}
          <Link to="/purchasing/scoring" className="underline-offset-4 hover:underline">
            {t("purchasing.scoring.title")}
          </Link>
        </p>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" aria-label={title}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-1 pr-3 font-medium">{t("purchasing.ranking.rank")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.orders.supplier")}</th>
              <th className="py-1 pr-3 text-right font-medium">{t("purchasing.ranking.score")}</th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.ranking.priceTnd")}
              </th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.ranking.leadTime")}
              </th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.evaluation.onTime")}
              </th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.evaluation.conformity")}
              </th>
              <th />
            </tr>
          </thead>
          <tbody>
            {data.rows.map((row) => (
              <tr key={row.supplier_item} className="border-b align-top tabular-nums">
                <td className="py-1 pr-3">{row.rank}</td>
                <td className="py-1 pr-3">
                  <Link
                    to="/companies/$companyId"
                    params={{ companyId: row.supplier }}
                    className="font-medium text-primary underline-offset-4 hover:underline"
                  >
                    {row.supplier_name}
                  </Link>
                  <span className="mt-1 flex flex-wrap gap-1">
                    {row.is_main && <Badge>{t("purchasing.conditions.main")}</Badge>}
                    {row.no_history && (
                      <Badge className="bg-muted text-muted-foreground">
                        {t("purchasing.ranking.noHistory")}
                      </Badge>
                    )}
                    {row.estimated.length > 0 && (
                      <Badge
                        className="bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-100"
                        title={row.estimated.map(criterion).join(", ")}
                      >
                        {t("purchasing.ranking.estimated")}
                      </Badge>
                    )}
                  </span>
                </td>
                <td className="py-1 pr-3 text-right font-semibold" title={detail(row)}>
                  {formatScore(row.total, language)}
                </td>
                <td className="py-1 pr-3 text-right">
                  {formatPrice(row.price_tnd, language, "TND")}
                  {row.currency !== "TND" && (
                    <span className="block text-xs text-muted-foreground">
                      {formatPrice(row.unit_price, language, row.currency)}
                    </span>
                  )}
                </td>
                <td className="py-1 pr-3 text-right">
                  {row.lead_time_days == null
                    ? "—"
                    : t("purchasing.evaluation.days", {
                        value: new Intl.NumberFormat(language, { maximumFractionDigits: 1 }).format(
                          row.lead_time_days,
                        ),
                      })}
                  {row.lead_time_source === "ANNOUNCED" && (
                    <span className="block text-xs text-muted-foreground">
                      {t("purchasing.ranking.announced")}
                    </span>
                  )}
                </td>
                <td className="py-1 pr-3 text-right">{formatRate(row.on_time_rate, language)}</td>
                <td className="py-1 pr-3 text-right">
                  {formatRate(row.conformity_rate, language)}
                </td>
                <td className="py-1 text-right">
                  {canChange && row.rank === 1 && !row.is_main && (
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={makeMain.isPending}
                      onClick={() =>
                        makeMain
                          .mutateAsync(row.supplier_item)
                          .then(() => toast.success(t("purchasing.ranking.madeMain")))
                          .catch((error) =>
                            toast.error(errorMessage(error, t("common.unexpectedError"))),
                          )
                      }
                    >
                      {t("purchasing.ranking.makeMain")}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
