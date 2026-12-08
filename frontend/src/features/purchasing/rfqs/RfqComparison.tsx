import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { formatAmount } from "@/features/kpis/format";
import { formatCost, formatDay } from "@/lib/format";
import { formatPrice } from "../format";
import { errorMessage } from "../messages";
import {
  useRfqComparison,
  useSelectQuote,
  type ComparisonCell,
  type ComparisonSupplier,
  type InvitationStatus,
  type Rfq,
  type SelectResult,
} from "./api";
import { InvitationBadge, SupplierStatusHint } from "./labels";

/** Tableau comparatif (maquette 04 § 3.10) : lignes × fournisseurs consultés, prix en devise et
 * en TND, délais, conditions, note du classement ; « Retenir » par fournisseur. */
export function RfqComparison({ rfq, canChange }: { rfq: Rfq; canChange: boolean }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data, isPending, isError } = useRfqComparison(rfq.id);
  const [selecting, setSelecting] = useState<ComparisonSupplier | null>(null);
  if (isPending) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  if (isError || !data) return <p role="alert">{t("common.unexpectedError")}</p>;
  if (data.suppliers.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("purchasing.rfqs.noSupplier")}</p>;
  }
  const local = data.currency;
  const canSelect = canChange && rfq.status === "SENT";
  const free = (index: number) =>
    data.lines.filter((line) => line.cells[index] && !line.awarded_quote).length;

  return (
    <div className="grid gap-3">
      <div className="overflow-x-auto">
        <table
          className="w-full min-w-[48rem] text-sm"
          aria-label={t("purchasing.rfqs.comparison")}
        >
          <thead>
            <tr className="border-b align-bottom">
              <th className="py-2 pr-3 text-left font-medium text-muted-foreground">
                {t("purchasing.rfqs.item")}
              </th>
              {data.suppliers.map((column) => (
                <th
                  key={column.rfq_supplier}
                  scope="col"
                  className="py-2 pr-3 text-left font-medium"
                >
                  <div className="flex flex-wrap items-center gap-1">
                    <span>{column.supplier_name}</span>
                    <SupplierStatusHint status={column.supplier_status} />
                  </div>
                  <InvitationBadge status={column.invitation_status as InvitationStatus} />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.lines.map((line) => (
              <tr key={line.rfq_line} className="border-b align-top">
                <th scope="row" className="py-2 pr-3 text-left font-normal">
                  <div>
                    {line.item_code ? (
                      <>
                        <span className="font-mono">{line.item_code}</span> {line.item_name}
                      </>
                    ) : (
                      line.description
                    )}
                  </div>
                  <div className="text-xs text-muted-foreground tabular-nums">
                    × {formatAmount(line.quantity, language)} {line.unit_code ?? ""}
                    {line.estimated_unit_price != null &&
                      ` · ${t("purchasing.rfqs.estimate")} ${formatCost(line.estimated_unit_price, language)} ${local}`}
                  </div>
                </th>
                {line.cells.map((cell, index) => (
                  <PriceCell
                    key={data.suppliers[index].rfq_supplier}
                    cell={cell}
                    currency={data.suppliers[index].quote?.currency ?? local}
                    local={local}
                  />
                ))}
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="border-b align-top">
              <th scope="row" className="py-2 pr-3 text-left font-medium">
                {t("purchasing.orders.shippingFee")}
              </th>
              {data.suppliers.map((column) => (
                <td key={column.rfq_supplier} className="py-2 pr-3 tabular-nums">
                  {column.quote
                    ? formatPrice(column.quote.shipping_fee, language, column.quote.currency)
                    : "—"}
                </td>
              ))}
            </tr>
            <tr className="border-b align-top">
              <th scope="row" className="py-2 pr-3 text-left font-medium">
                {t("purchasing.rfqs.totalTnd", { currency: local })}
              </th>
              {data.suppliers.map((column) => (
                <td
                  key={column.rfq_supplier}
                  className={`py-2 pr-3 tabular-nums ${column.best_total ? "bg-emerald-50 font-semibold" : ""}`}
                >
                  <TotalCell column={column} local={local} />
                </td>
              ))}
            </tr>
            <tr className="border-b align-top">
              <th scope="row" className="py-2 pr-3 text-left font-medium">
                {t("purchasing.rfqs.terms")}
              </th>
              {data.suppliers.map((column) => (
                <td key={column.rfq_supplier} className="py-2 pr-3">
                  {column.quote ? (
                    <div className="grid gap-0.5 text-xs">
                      <span>
                        {[column.quote.payment_terms, column.quote.incoterm]
                          .filter(Boolean)
                          .join(" / ") || "—"}
                      </span>
                      {column.quote.lead_time_days != null && (
                        <span>
                          {t("purchasing.rfqs.days", { count: column.quote.lead_time_days })}
                        </span>
                      )}
                      {column.quote.valid_until && (
                        <span className={column.quote.expired ? "text-destructive" : undefined}>
                          {column.quote.expired
                            ? t("purchasing.rfqs.expired")
                            : t("purchasing.rfqs.validUntilShort", {
                                date: formatDay(column.quote.valid_until, language),
                              })}
                        </span>
                      )}
                    </div>
                  ) : (
                    "—"
                  )}
                </td>
              ))}
            </tr>
            <tr className="border-b align-top">
              <th scope="row" className="py-2 pr-3 text-left font-medium">
                {t("purchasing.rfqs.supplierScore")}
              </th>
              {data.suppliers.map((column) => (
                <td key={column.rfq_supplier} className="py-2 pr-3 text-xs">
                  {column.no_history
                    ? t("purchasing.rfqs.noHistory")
                    : t("purchasing.rfqs.scoreRank", { score: column.score, rank: column.rank })}
                </td>
              ))}
            </tr>
            {canSelect && (
              <tr>
                <td />
                {data.suppliers.map((column, index) => (
                  <td key={column.rfq_supplier} className="py-2 pr-3">
                    {column.quote && free(index) > 0 && (
                      <Button size="sm" onClick={() => setSelecting(column)}>
                        {t("purchasing.rfqs.select")}
                      </Button>
                    )}
                  </td>
                ))}
              </tr>
            )}
          </tfoot>
        </table>
      </div>
      {selecting && (
        <SelectQuoteDialog
          rfq={rfq}
          column={selecting}
          lines={data.lines
            .filter((line) => {
              const index = data.suppliers.findIndex(
                (column) => column.rfq_supplier === selecting.rfq_supplier,
              );
              return index >= 0 && line.cells[index] && !line.awarded_quote;
            })
            .map((line) => ({
              id: line.rfq_line,
              label: line.item_code ? `${line.item_code} ${line.item_name}` : line.description,
            }))}
          onClose={() => setSelecting(null)}
        />
      )}
    </div>
  );
}

function PriceCell({
  cell,
  currency,
  local,
}: {
  cell: ComparisonCell | null;
  currency: string;
  local: string;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  if (!cell) {
    return (
      <td className="py-2 pr-3 text-muted-foreground">{t("purchasing.rfqs.notQuotedCell")}</td>
    );
  }
  const gap = cell.gap_percent != null ? Number(cell.gap_percent) : null;
  return (
    <td className={`py-2 pr-3 ${cell.best_price ? "bg-emerald-50" : ""}`}>
      <div className="tabular-nums">
        {formatPrice(cell.unit_price, language, currency)}
        {cell.best_price && <span className="sr-only"> · {t("purchasing.rfqs.bestPrice")}</span>}
        {cell.awarded && (
          <span className="ml-1 font-medium text-emerald-700">
            ✓ {t("purchasing.rfqs.awarded")}
          </span>
        )}
      </div>
      {currency !== local && (
        <div className="text-xs text-muted-foreground tabular-nums">
          {cell.unit_price_tnd != null
            ? formatPrice(cell.unit_price_tnd, language, local)
            : t("purchasing.rfqs.missingRate")}
        </div>
      )}
      <div className="text-xs text-muted-foreground">
        {cell.lead_time_days != null && t("purchasing.rfqs.days", { count: cell.lead_time_days })}
        {gap != null && (
          <span className={gap > 0 ? "text-amber-700" : "text-emerald-700"}>
            {` · ${gap > 0 ? "+" : ""}${formatAmount(gap, language)} %`}
          </span>
        )}
      </div>
      {cell.offered_item_code && (
        <div className="text-xs">
          {t("purchasing.rfqs.equivalentShort", { code: cell.offered_item_code })}
        </div>
      )}
      {cell.comment && <div className="text-xs text-muted-foreground">{cell.comment}</div>}
    </td>
  );
}

function TotalCell({ column, local }: { column: ComparisonSupplier; local: string }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  if (!column.quote || column.total == null) return <>—</>;
  const prefix = column.complete ? "" : "≥ ";
  return (
    <div className="grid gap-0.5">
      <span>
        {column.total_tnd != null
          ? `${prefix}${formatCost(column.total_tnd, language)} ${local}`
          : t("purchasing.rfqs.missingRate")}
        {column.best_total && <span className="sr-only"> · {t("purchasing.rfqs.bestTotal")}</span>}
      </span>
      {column.quote.currency !== local && (
        <span className="text-xs font-normal text-muted-foreground">
          {prefix}
          {formatPrice(column.total, language, column.quote.currency)}
        </span>
      )}
      {!column.complete && (
        <span className="text-xs font-normal text-muted-foreground">
          {t("purchasing.rfqs.partial", { count: column.quoted_lines })}
        </span>
      )}
    </div>
  );
}

function SelectQuoteDialog({
  rfq,
  column,
  lines,
  onClose,
}: {
  rfq: Rfq;
  column: ComparisonSupplier;
  lines: { id: string; label: string }[];
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const select = useSelectQuote();
  const [chosen, setChosen] = useState<string[]>(lines.map((line) => line.id));
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<SelectResult | null>(null);

  async function submit() {
    setError(null);
    if (chosen.length === 0 || !column.quote) {
      setError(t("purchasing.rfqs.needLine"));
      return;
    }
    try {
      setResult(await select.mutateAsync({ quoteId: column.quote.id, lineIds: chosen }));
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {t("purchasing.rfqs.selectTitle", { name: column.supplier_name, code: rfq.code })}
          </DialogTitle>
        </DialogHeader>
        {result ? (
          <div className="grid gap-2 text-sm">
            {result.purchase_order && result.purchase_order_code ? (
              <p>
                {t("purchasing.rfqs.orderCreated")}{" "}
                <Link
                  to="/purchasing/orders/$orderId"
                  params={{ orderId: result.purchase_order }}
                  className="font-mono underline underline-offset-4"
                >
                  {t("purchasing.rfqs.openOrder", { code: result.purchase_order_code })}
                </Link>
              </p>
            ) : null}
            {result.supplier_items.length > 0 && <p>{t("purchasing.rfqs.conditionsUpdated")}</p>}
            {result.rfq_status === "CLOSED" && <p>{t("purchasing.rfqs.nowClosed")}</p>}
          </div>
        ) : (
          <>
            <p className="text-sm text-muted-foreground">{t("purchasing.rfqs.selectHint")}</p>
            <ul className="grid gap-1 text-sm">
              {lines.map((line) => (
                <li key={line.id}>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      aria-label={line.label}
                      checked={chosen.includes(line.id)}
                      onChange={(event) =>
                        setChosen((ids) =>
                          event.target.checked
                            ? [...ids, line.id]
                            : ids.filter((value) => value !== line.id),
                        )
                      }
                    />
                    {line.label}
                  </label>
                </li>
              ))}
            </ul>
          </>
        )}
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            {result ? t("common.close") : t("common.cancel")}
          </Button>
          {!result && (
            <Button disabled={select.isPending} onClick={() => void submit()}>
              {t("purchasing.rfqs.selectConfirm")}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
