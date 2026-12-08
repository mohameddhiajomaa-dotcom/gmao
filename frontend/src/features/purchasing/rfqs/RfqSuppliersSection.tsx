import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useCompanyOptions } from "@/features/companies/api";
import { formatDay } from "@/lib/format";
import { errorMessage } from "../messages";
import { downloadRfqPdf, useRfqAction, useRfqSuggestions, type Rfq, type RfqSupplier } from "./api";
import { InvitationBadge, QuoteStatusBadge, SupplierStatusHint } from "./labels";
import { QuoteDialog } from "./QuoteDialog";
import { ReasonDialog } from "./ReasonDialog";

/** Fournisseurs consultés : état, envoi et relance, PDF, saisie de l'offre, déclin ; ajout depuis
 * les suggestions (conditions d'achat, rang du classement) ou n'importe quel tiers non bloqué. */
export function RfqSuppliersSection({ rfq, canChange }: { rfq: Rfq; canChange: boolean }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const actions = useRfqAction(rfq.id);
  const open = rfq.status === "DRAFT" || rfq.status === "SENT";
  const sent = rfq.status === "SENT";
  const { data: suggestions = [] } = useRfqSuggestions(canChange && open ? rfq.id : null);
  const { data: companies = [] } = useCompanyOptions();
  const [other, setOther] = useState("");
  const [quoting, setQuoting] = useState<RfqSupplier | null>(null);
  const [declining, setDeclining] = useState<RfqSupplier | null>(null);
  const consulted = new Set(rfq.suppliers.map((row) => row.supplier));
  const proposals = suggestions.filter((row) => !row.consulted && !consulted.has(row.supplier));
  const others = companies.filter(
    (company) => !consulted.has(company.id) && company.status !== "BLOCKED",
  );

  async function attempt(action: () => Promise<unknown>, done?: string) {
    try {
      await action();
      if (done) toast.success(done);
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <section className="grid gap-2">
      <h2 className="text-lg font-semibold">{t("purchasing.rfqs.suppliers")}</h2>
      {rfq.suppliers.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("purchasing.rfqs.noSupplier")}</p>
      ) : (
        <table className="w-full text-sm" aria-label={t("purchasing.rfqs.suppliers")}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-2 pr-3 font-medium">{t("purchasing.orders.supplier")}</th>
              <th className="py-2 pr-3 font-medium">{t("purchasing.rfqs.recipients")}</th>
              <th className="py-2 pr-3 font-medium">{t("purchasing.orders.status")}</th>
              <th className="py-2 pr-3 font-medium">{t("purchasing.rfqs.sentAt")}</th>
              <th className="py-2 pr-3 font-medium">{t("purchasing.rfqs.quote")}</th>
              <th className="py-2 font-medium">
                <span className="sr-only">{t("purchasing.rfqs.actions")}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rfq.suppliers.map((row) => {
              const awarded = row.quote?.lines.some((line) => line.awarded) ?? false;
              return (
                <tr key={row.id} className="border-b align-top">
                  <td className="py-2 pr-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        to="/companies/$companyId"
                        params={{ companyId: row.supplier }}
                        className="underline-offset-4 hover:underline"
                      >
                        {row.supplier_name}
                      </Link>
                      <SupplierStatusHint status={row.supplier_status} />
                    </div>
                  </td>
                  <td className="py-2 pr-3 text-muted-foreground">
                    {row.recipients.join(", ") || t("purchasing.rfqs.noAddress")}
                  </td>
                  <td className="py-2 pr-3">
                    <InvitationBadge status={row.status} />
                    {row.decline_reason && (
                      <p className="text-xs text-muted-foreground">{row.decline_reason}</p>
                    )}
                  </td>
                  <td className="py-2 pr-3 tabular-nums">
                    {row.sent_at ? formatDay(row.sent_at.slice(0, 10), language) : "—"}
                    {row.reminder_count > 0 &&
                      ` · ${t("purchasing.rfqs.reminders", { count: row.reminder_count })}`}
                  </td>
                  <td className="py-2 pr-3">
                    {row.quote ? (
                      <span className="flex flex-wrap items-center gap-2">
                        <QuoteStatusBadge status={row.quote.status} />
                        {row.quote.reference && (
                          <span className="font-mono text-xs">{row.quote.reference}</span>
                        )}
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="py-2 text-right">
                    <div className="flex flex-wrap justify-end gap-1">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() =>
                          void downloadRfqPdf(rfq, row.id).catch(() =>
                            toast.error(t("common.unexpectedError")),
                          )
                        }
                      >
                        {t("purchasing.rfqs.pdf")}
                      </Button>
                      {canChange && sent && row.status === "INVITED" && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() =>
                            void attempt(
                              () => actions.sendToSupplier.mutateAsync(row.id),
                              t("purchasing.rfqs.sentTo", { name: row.supplier_name }),
                            )
                          }
                        >
                          {row.sent_at ? t("purchasing.rfqs.remind") : t("purchasing.rfqs.send")}
                        </Button>
                      )}
                      {canChange && sent && !awarded && row.status !== "DECLINED" && (
                        <Button size="sm" variant="outline" onClick={() => setQuoting(row)}>
                          {row.quote
                            ? t("purchasing.rfqs.editQuote")
                            : t("purchasing.rfqs.enterQuote")}
                        </Button>
                      )}
                      {canChange && sent && !awarded && row.status !== "DECLINED" && (
                        <Button size="sm" variant="ghost" onClick={() => setDeclining(row)}>
                          {t("purchasing.rfqs.decline")}
                        </Button>
                      )}
                      {canChange && open && !row.sent_at && !row.quote && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() =>
                            void attempt(() => actions.removeSupplier.mutateAsync(row.id))
                          }
                        >
                          {t("purchasing.rfqs.remove")}
                        </Button>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      {canChange && open && (
        <div className="grid gap-2 rounded-md border p-3">
          <h3 className="text-sm font-medium">{t("purchasing.rfqs.addSuppliers")}</h3>
          {proposals.length > 0 ? (
            <ul className="grid gap-1 text-sm" aria-label={t("purchasing.rfqs.suggestions")}>
              {proposals.map((row) => (
                <li key={row.supplier} className="flex flex-wrap items-center gap-2">
                  <span>{row.supplier_name}</span>
                  <SupplierStatusHint status={row.status} />
                  <span className="text-muted-foreground">
                    {t("purchasing.rfqs.suggestionDetail", {
                      count: row.items,
                      rank: row.best_rank,
                    })}
                    {row.is_main ? ` · ${t("purchasing.rfqs.main")}` : ""}
                  </span>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() =>
                      void attempt(() => actions.addSupplier.mutateAsync(row.supplier))
                    }
                  >
                    {t("purchasing.rfqs.consult")}
                  </Button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">{t("purchasing.rfqs.noSuggestion")}</p>
          )}
          <div className="flex flex-wrap items-end gap-2">
            <NativeSelect
              aria-label={t("purchasing.rfqs.otherSupplier")}
              value={other}
              onChange={(event) => setOther(event.target.value)}
            >
              <NativeSelectOption value="">{t("purchasing.rfqs.otherSupplier")}</NativeSelectOption>
              {others.map((company) => (
                <NativeSelectOption key={company.id} value={company.id}>
                  {company.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
            <Button
              size="sm"
              variant="outline"
              disabled={!other}
              onClick={() =>
                void attempt(async () => {
                  await actions.addSupplier.mutateAsync(other);
                  setOther("");
                })
              }
            >
              {t("purchasing.rfqs.consult")}
            </Button>
          </div>
        </div>
      )}
      {quoting && <QuoteDialog rfq={rfq} row={quoting} onClose={() => setQuoting(null)} />}
      {declining && (
        <ReasonDialog
          title={t("purchasing.rfqs.declineTitle", { name: declining.supplier_name })}
          label={t("purchasing.rfqs.declineReason")}
          confirmLabel={t("purchasing.rfqs.decline")}
          onClose={() => setDeclining(null)}
          onConfirm={(reason) => actions.decline.mutateAsync({ rowId: declining.id, reason })}
        />
      )}
    </section>
  );
}
