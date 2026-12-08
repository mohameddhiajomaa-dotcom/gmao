import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useWeibullAnalyses } from "./api";
import { analysisTitle } from "./format";

/** Carte « Fiabilité (Weibull) » de l'onglet Santé (lot 29.2) : dernière analyse de la machine,
 *  sinon de son type ; masquée sans la lecture des analyses (la HSE voit l'onglet Santé). */
export function WeibullCard({ assetId, siteId }: { assetId: string; siteId?: string | null }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const canView = hasPerm(me, "reliability.view_weibullanalysis", siteId);
  const { data, isPending } = useWeibullAnalyses({ for_asset: assetId }, canView);
  if (!canView) return null;
  const latest = data?.[0];
  const language = i18n.language;
  return (
    <section aria-labelledby="weibull-card" className="grid gap-2 rounded-xl border p-4">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <h3 id="weibull-card" className="font-semibold">
          {t("weibull.card.title")}
        </h3>
        <Link
          to="/reliability/weibull"
          search={{ asset: assetId }}
          className="text-sm text-primary hover:underline"
        >
          {t("weibull.card.analyse")}
        </Link>
      </header>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : latest ? (
        <div className="grid gap-1 text-sm">
          <p>
            <span className="font-medium">{analysisTitle(latest)}</span>
            {" · "}
            {t("weibull.card.summary", {
              beta: latest.beta.toLocaleString(language, { maximumFractionDigits: 2 }),
              band: t(`weibull.bands.${latest.interpretation}`),
            })}
          </p>
          <p>
            {latest.recommended_interval_hours !== null &&
            latest.recommended_interval_hours !== undefined
              ? t("weibull.card.interval", {
                  hours: Math.round(latest.recommended_interval_hours).toLocaleString(language),
                  days: Math.round(latest.interval_days ?? 0).toLocaleString(language),
                })
              : t("weibull.card.noInterval")}
          </p>
          <p className="text-xs text-muted-foreground">
            {t("weibull.card.computed", {
              date: new Date(latest.computed_at).toLocaleDateString(language),
              count: latest.failure_count,
            })}
          </p>
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">{t("weibull.card.none")}</p>
      )}
    </section>
  );
}
