import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { ExportMenu } from "@/components/ExportMenu";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useTrades } from "@/features/people-settings/api";
import { isApiError } from "@/lib/api/errors";
import { employeeCategoryEnumValues } from "@/lib/api/schema";
import { useOrgPermission } from "@/lib/auth/permissions";
import { formatCost, formatDay } from "@/lib/format";
import { useDeleteLaborRate, useLaborRates, type LaborRate } from "./api";
import { LaborRateDialog } from "./LaborRateDialog";

type Category = LaborRate["category"];
type Cell = { trade: string; tradeName: string; category: Category };

/** Coûts horaires standard par métier et catégorie (D25) : ils valorisent les heures des OT. */
export function LaborRatesPage() {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: rows = [], isPending } = useLaborRates();
  const { data: trades = [] } = useTrades();
  const canAdd = useOrgPermission("people.add_laborrate");
  const [history, setHistory] = useState<Cell | null>(null);
  const [editing, setEditing] = useState<LaborRate | "new" | null>(null);
  // Métiers du référentiel, plus ceux qui ne restent que dans l'historique des taux.
  const tradeRows = [
    ...trades.map((trade) => ({ id: trade.id, name: trade.name })),
    ...rows
      .filter((row) => !trades.some((trade) => trade.id === row.trade))
      .map((row) => ({ id: row.trade, name: row.trade_name }))
      .filter((row, index, all) => all.findIndex((other) => other.id === row.id) === index),
  ];
  const categoryLabel = (category: Category) => t(`employees.categories.${category}`);

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">{t("laborRates.title")}</h1>
          <p className="text-sm text-muted-foreground">{t("laborRates.description")}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <ExportMenu path="/api/v1/labor-rates/export/" name="couts-horaires" />
          {canAdd && <Button onClick={() => setEditing("new")}>{t("laborRates.new")}</Button>}
        </div>
      </div>
      {isPending ? (
        <p className="text-muted-foreground">{t("common.loading")}</p>
      ) : (
        <div className="overflow-x-auto rounded-md border">
          <table className="w-full text-sm">
            <thead className="bg-muted/50 text-left">
              <tr>
                <th className="px-3 py-2 font-medium">{t("laborRates.trade")}</th>
                {employeeCategoryEnumValues.map((category) => (
                  <th key={category} className="px-3 py-2 font-medium">
                    {categoryLabel(category)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {tradeRows.map((trade) => (
                <tr key={trade.id} className="border-t">
                  <th scope="row" className="px-3 py-2 text-left font-medium">
                    {trade.name}
                  </th>
                  {employeeCategoryEnumValues.map((category) => {
                    const periods = rows.filter(
                      (row) => row.trade === trade.id && row.category === category,
                    );
                    const current = periods.find((row) => row.is_current);
                    return (
                      <td key={category} className="px-1 py-1 align-top">
                        {periods.length === 0 ? (
                          <span className="px-2 text-muted-foreground">—</span>
                        ) : (
                          <button
                            type="button"
                            aria-label={t("laborRates.historyOf", {
                              name: `${trade.name} · ${categoryLabel(category)}`,
                            })}
                            className="grid w-full gap-0.5 rounded-md px-2 py-1 text-left hover:bg-muted"
                            onClick={() =>
                              setHistory({ trade: trade.id, tradeName: trade.name, category })
                            }
                          >
                            {current ? (
                              <>
                                <span className="font-mono font-medium">
                                  {formatCost(current.hourly_cost, language)}
                                </span>
                                <span className="text-xs text-muted-foreground">
                                  {t("laborRates.since", {
                                    date: formatDay(current.valid_from, language),
                                  })}{" "}
                                  · {t(`laborRates.sources.${current.source}`)}
                                </span>
                              </>
                            ) : (
                              <span className="text-muted-foreground">
                                {t("laborRates.noCurrent")}
                              </span>
                            )}
                          </button>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {history && (
        <HistoryDialog
          cell={history}
          periods={rows.filter(
            (row) => row.trade === history.trade && row.category === history.category,
          )}
          onEdit={(rate) => {
            setHistory(null);
            setEditing(rate);
          }}
          onOpenChange={(open) => !open && setHistory(null)}
        />
      )}
      {editing && (
        <LaborRateDialog
          rate={editing === "new" ? undefined : editing}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
    </div>
  );
}

function HistoryDialog({
  cell,
  periods,
  onEdit,
  onOpenChange,
}: {
  cell: Cell;
  periods: LaborRate[];
  onEdit: (rate: LaborRate) => void;
  onOpenChange: (open: boolean) => void;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const canChange = useOrgPermission("people.change_laborrate");
  const canDelete = useOrgPermission("people.delete_laborrate");
  const remove = useDeleteLaborRate();
  const [deleting, setDeleting] = useState<LaborRate | null>(null);
  const sorted = [...periods].sort((a, b) => b.valid_from.localeCompare(a.valid_from));

  async function handleDelete() {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success(t("laborRates.deleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>
            {`${cell.tradeName} · ${t(`employees.categories.${cell.category}`)}`}
          </DialogTitle>
        </DialogHeader>
        <table className="w-full text-sm">
          <thead className="text-left text-muted-foreground">
            <tr>
              <th className="py-1 font-medium">{t("laborRates.period")}</th>
              <th className="py-1 font-medium">{t("laborRates.cost")}</th>
              <th className="py-1 font-medium">{t("laborRates.source")}</th>
              <th className="py-1 font-medium">{t("laborRates.externalRef")}</th>
              <th className="py-1" />
            </tr>
          </thead>
          <tbody>
            {sorted.map((rate) => (
              <tr key={rate.id} className="border-t">
                <td className="py-2">
                  {rate.valid_to
                    ? t("laborRates.fromTo", {
                        from: formatDay(rate.valid_from, language),
                        to: formatDay(rate.valid_to, language),
                      })
                    : t("laborRates.fromOpen", { from: formatDay(rate.valid_from, language) })}{" "}
                  {rate.is_current && <Badge variant="secondary">{t("laborRates.current")}</Badge>}
                </td>
                <td className="py-2 font-mono">{formatCost(rate.hourly_cost, language)}</td>
                <td className="py-2">{t(`laborRates.sources.${rate.source}`)}</td>
                <td className="py-2">{rate.external_ref}</td>
                <td className="py-2 text-right">
                  {canChange && (
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={t("laborRates.editPeriod", {
                        date: formatDay(rate.valid_from, language),
                      })}
                      onClick={() => onEdit(rate)}
                    >
                      {t("common.edit")}
                    </Button>
                  )}
                  {canDelete && (
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={t("laborRates.deletePeriod", {
                        date: formatDay(rate.valid_from, language),
                      })}
                      onClick={() => setDeleting(rate)}
                    >
                      {t("common.delete")}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <ConfirmDialog
          open={deleting !== null}
          onOpenChange={(open) => !open && setDeleting(null)}
          title={t("laborRates.deleteTitle", {
            date: deleting ? formatDay(deleting.valid_from, language) : "",
          })}
          description={t("laborRates.deleteDescription")}
          confirmLabel={t("common.delete")}
          destructive
          onConfirm={handleDelete}
        />
      </DialogContent>
    </Dialog>
  );
}
