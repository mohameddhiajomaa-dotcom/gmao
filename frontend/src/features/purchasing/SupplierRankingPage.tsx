import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { usePermission } from "@/lib/auth/permissions";
import { formatRate, formatScore } from "./format";
import { useSupplierEvaluation } from "./quality-api";
import { useSupplierRankings, type RankingParams } from "./scoring-api";

/** Classement des fournisseurs : par article (principal et meilleur) et global (SPEC 11.7). */
export function SupplierRankingPage() {
  const { t } = useTranslation();
  const canSeeScoring = usePermission("purchasing.view_supplierscoring");
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold">{t("purchasing.ranking.title")}</h1>
          <p className="text-sm text-muted-foreground">{t("purchasing.ranking.subtitle")}</p>
        </div>
        {canSeeScoring && (
          <Link to="/purchasing/scoring" className="text-sm underline-offset-4 hover:underline">
            {t("purchasing.scoring.title")}
          </Link>
        )}
      </div>
      <Tabs defaultValue="items">
        <TabsList>
          <TabsTrigger value="items">{t("purchasing.ranking.byItem")}</TabsTrigger>
          {canSeeScoring && (
            <TabsTrigger value="global">{t("purchasing.ranking.global")}</TabsTrigger>
          )}
        </TabsList>
        <TabsContent value="items" className="pt-4">
          <ByItem />
        </TabsContent>
        {canSeeScoring && (
          <TabsContent value="global" className="pt-4">
            <Global />
          </TabsContent>
        )}
      </Tabs>
    </div>
  );
}

function ByItem() {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const [params, setParams] = useState<RankingParams>({ page: 1 });
  const { data } = useSupplierRankings(params);
  const rows = data?.results ?? [];
  const title = t("purchasing.ranking.byItemTable");
  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <Input
          className="w-64"
          aria-label={t("common.search")}
          placeholder={t("purchasing.ranking.searchHint")}
          value={params.search ?? ""}
          onChange={(event) => setParams({ ...params, search: event.target.value, page: 1 })}
        />
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={params.mismatch ?? false}
            onChange={(event) => setParams({ ...params, mismatch: event.target.checked, page: 1 })}
          />
          {t("purchasing.ranking.mismatch")}
        </label>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" aria-label={title}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-1 pr-3 font-medium">{t("purchasing.orders.item")}</th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.ranking.candidates")}
              </th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.ranking.main")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.ranking.best")}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={5} className="py-3 text-muted-foreground">
                  {t("purchasing.ranking.empty")}
                </td>
              </tr>
            )}
            {rows.map((row) => (
              <tr key={row.item} className="border-b tabular-nums">
                <td className="py-1 pr-3">
                  <Link
                    to="/items/$itemId"
                    params={{ itemId: row.item }}
                    className="font-mono underline-offset-4 hover:underline"
                  >
                    {row.item_code}
                  </Link>{" "}
                  {row.item_name}
                </td>
                <td className="py-1 pr-3 text-right">{row.candidates}</td>
                <td className="py-1 pr-3">
                  {row.main_supplier_name ?? "—"}
                  {row.main_total != null && (
                    <span className="ml-1 text-muted-foreground">
                      {formatScore(row.main_total, language)}
                    </span>
                  )}
                </td>
                <td className="py-1 pr-3">
                  {row.best_supplier_name}
                  <span className="ml-1 font-semibold">
                    {formatScore(row.best_total, language)}
                  </span>
                </td>
                <td className="py-1">
                  {!row.main_is_best && (
                    <Badge className="bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-100">
                      {t("purchasing.ranking.mismatch")}
                    </Badge>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {data && data.count > rows.length && (
        <div className="flex gap-2 text-sm">
          <Button
            variant="ghost"
            size="sm"
            disabled={!data.previous}
            onClick={() => setParams({ ...params, page: (params.page ?? 1) - 1 })}
          >
            {t("common.previous")}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            disabled={!data.next}
            onClick={() => setParams({ ...params, page: (params.page ?? 1) + 1 })}
          >
            {t("common.next")}
          </Button>
        </div>
      )}
    </div>
  );
}

function Global() {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: rows = [] } = useSupplierEvaluation({});
  const title = t("purchasing.ranking.globalTable");
  const rate = (value: number | null | undefined) => formatRate(value, language);
  return (
    <div className="grid gap-2">
      <p className="text-sm text-muted-foreground">{t("purchasing.ranking.globalHint")}</p>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" aria-label={title}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-1 pr-3 font-medium">{t("purchasing.ranking.rank")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.orders.supplier")}</th>
              <th className="py-1 pr-3 text-right font-medium">{t("purchasing.ranking.score")}</th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.evaluation.priceCompliance")}
              </th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.ranking.leadCompliance")}
              </th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.evaluation.onTime")}
              </th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.evaluation.conformity")}
              </th>
              <th className="py-1 text-right font-medium">{t("purchasing.evaluation.lines")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={8} className="py-3 text-muted-foreground">
                  {t("purchasing.ranking.empty")}
                </td>
              </tr>
            )}
            {rows.map((row) => (
              <tr key={row.supplier} className="border-b tabular-nums">
                <td className="py-1 pr-3">{row.rank}</td>
                <td className="py-1 pr-3">
                  <Link
                    to="/companies/$companyId"
                    params={{ companyId: row.supplier }}
                    className="underline-offset-4 hover:underline"
                  >
                    {row.supplier_name}
                  </Link>
                </td>
                <td className="py-1 pr-3 text-right font-semibold">
                  {formatScore(row.total, language)}
                </td>
                <td className="py-1 pr-3 text-right">{rate(row.price_compliance_rate)}</td>
                <td className="py-1 pr-3 text-right">{rate(row.lead_time_compliance_rate)}</td>
                <td className="py-1 pr-3 text-right">{rate(row.on_time_rate)}</td>
                <td className="py-1 pr-3 text-right">{rate(row.conformity_rate)}</td>
                <td className="py-1 text-right">{row.received_lines}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
