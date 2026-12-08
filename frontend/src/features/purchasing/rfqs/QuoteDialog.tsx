import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { formatAmount } from "@/features/kpis/format";
import { ItemPicker, type ItemOption } from "@/features/items/ItemPicker";
import { useMe } from "@/lib/auth/session";
import { toDecimal } from "@/lib/format";
import { errorMessage } from "../messages";
import { useRfqAction, type QuoteLineInput, type Rfq, type RfqSupplier } from "./api";

type LineDraft = {
  price: string;
  quantity: string;
  leadTime: string;
  comment: string;
  equivalent: ItemOption | null;
  showEquivalent: boolean;
};

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

/** Saisie (ou ressaisie) de l'offre d'un fournisseur consulté. Une ligne sans prix n'est pas
 * cotée. Hors devise de l'organisation, le taux vide est proposé par le serveur d'après le dernier
 * BC envoyé dans la devise. */
export function QuoteDialog({
  rfq,
  row,
  onClose,
}: {
  rfq: Rfq;
  row: RfqSupplier;
  onClose: () => void;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: me } = useMe();
  const localCurrency = me?.organisation.currency ?? "TND";
  const actions = useRfqAction(rfq.id);
  const quote = row.quote;
  const [header, setHeader] = useState({
    reference: quote?.reference ?? "",
    receivedOn: quote?.received_on ?? today(),
    validUntil: quote?.valid_until ?? "",
    currency: quote?.currency ?? row.supplier_currency ?? localCurrency,
    rate: quote?.exchange_rate ?? "",
    incoterm: quote?.incoterm ?? "",
    paymentTerms: quote?.payment_terms ?? "",
    shippingFee: quote?.shipping_fee ?? "",
    leadTime: quote?.lead_time_days != null ? String(quote.lead_time_days) : "",
    notes: quote?.notes ?? "",
  });
  const [lines, setLines] = useState<Record<string, LineDraft>>(() =>
    Object.fromEntries(
      rfq.lines.map((line) => {
        const existing = quote?.lines.find((row) => row.rfq_line === line.id);
        return [
          line.id,
          {
            price: existing?.unit_price ?? "",
            quantity: existing?.quantity ?? "",
            leadTime: existing?.lead_time_days != null ? String(existing.lead_time_days) : "",
            comment: existing?.comment ?? "",
            equivalent: existing?.offered_item
              ? {
                  id: existing.offered_item,
                  code: existing.offered_item_code ?? "",
                  name: existing.offered_item_name ?? "",
                }
              : null,
            showEquivalent: Boolean(existing?.offered_item),
          },
        ];
      }),
    ),
  );
  const [error, setError] = useState<string | null>(null);
  const foreign = header.currency.toUpperCase() !== localCurrency;

  function setLine(id: string, patch: Partial<LineDraft>) {
    setLines((current) => ({ ...current, [id]: { ...current[id], ...patch } }));
  }

  async function submit() {
    setError(null);
    const quoted: QuoteLineInput[] = rfq.lines
      .filter((line) => lines[line.id].price.trim() !== "")
      .map((line) => {
        const draft = lines[line.id];
        return {
          rfq_line: line.id,
          unit_price: toDecimal(draft.price),
          quantity: draft.quantity.trim() ? toDecimal(draft.quantity) : null,
          lead_time_days: draft.leadTime.trim() ? Number(draft.leadTime) : null,
          offered_item: draft.equivalent?.id ?? null,
          comment: draft.comment,
        };
      });
    if (quoted.length === 0) {
      setError(t("purchasing.rfqs.needPrice"));
      return;
    }
    try {
      await actions.recordQuote.mutateAsync({
        rfq_supplier: row.id,
        reference: header.reference,
        received_on: header.receivedOn || null,
        valid_until: header.validUntil || null,
        currency: header.currency.toUpperCase(),
        exchange_rate: foreign && header.rate.trim() ? toDecimal(header.rate) : null,
        incoterm: header.incoterm.toUpperCase(),
        payment_terms: header.paymentTerms,
        shipping_fee: header.shippingFee.trim() ? toDecimal(header.shippingFee) : null,
        lead_time_days: header.leadTime.trim() ? Number(header.leadTime) : null,
        notes: header.notes,
        lines: quoted,
      });
      toast.success(t("purchasing.rfqs.quoteSaved"));
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  const text = (key: keyof typeof header) => ({
    value: header[key],
    onChange: (event: { target: { value: string } }) =>
      setHeader((current) => ({ ...current, [key]: event.target.value })),
  });

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-5xl">
        <DialogHeader>
          <DialogTitle>
            {t("purchasing.rfqs.quoteTitle", { name: row.supplier_name, code: rfq.code })}
          </DialogTitle>
        </DialogHeader>
        <div className="grid gap-3 sm:grid-cols-4">
          <Field id="quote-reference" label={t("purchasing.rfqs.quoteReference")}>
            <Input id="quote-reference" {...text("reference")} />
          </Field>
          <Field id="quote-received" label={t("purchasing.rfqs.receivedOn")}>
            <Input id="quote-received" type="date" {...text("receivedOn")} />
          </Field>
          <Field id="quote-valid" label={t("purchasing.rfqs.validUntil")}>
            <Input id="quote-valid" type="date" {...text("validUntil")} />
          </Field>
          <Field id="quote-lead" label={t("purchasing.rfqs.leadTime")}>
            <Input id="quote-lead" type="number" min="0" {...text("leadTime")} />
          </Field>
          <Field id="quote-currency" label={t("purchasing.orders.currency")}>
            <Input id="quote-currency" maxLength={3} {...text("currency")} />
          </Field>
          {foreign && (
            <Field
              id="quote-rate"
              label={t("purchasing.orders.exchangeRate")}
              hint={t("purchasing.rfqs.rateHint", { currency: localCurrency })}
            >
              <Input id="quote-rate" inputMode="decimal" {...text("rate")} />
            </Field>
          )}
          <Field id="quote-incoterm" label={t("purchasing.orders.incoterm")}>
            <Input id="quote-incoterm" maxLength={3} {...text("incoterm")} />
          </Field>
          <Field id="quote-payment" label={t("purchasing.orders.paymentTerms")}>
            <Input id="quote-payment" {...text("paymentTerms")} />
          </Field>
          <Field id="quote-shipping" label={t("purchasing.orders.shippingFee")}>
            <Input id="quote-shipping" inputMode="decimal" {...text("shippingFee")} />
          </Field>
        </div>
        <table className="w-full text-sm" aria-label={t("purchasing.rfqs.quoteLines")}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-2 pr-2 font-medium">{t("purchasing.rfqs.item")}</th>
              <th className="py-2 pr-2 font-medium">
                {t("purchasing.rfqs.unitPriceIn", { currency: header.currency.toUpperCase() })}
              </th>
              <th className="py-2 pr-2 font-medium">{t("purchasing.rfqs.offeredQuantity")}</th>
              <th className="py-2 pr-2 font-medium">{t("purchasing.rfqs.leadTime")}</th>
              <th className="py-2 font-medium">{t("purchasing.rfqs.comment")}</th>
            </tr>
          </thead>
          <tbody>
            {rfq.lines.map((line) => {
              const draft = lines[line.id];
              const name = line.item_code
                ? `${line.item_code} ${line.item_name}`
                : line.description;
              return (
                <tr key={line.id} className="border-b align-top">
                  <td className="py-2 pr-2">
                    <div>{name}</div>
                    <div className="text-xs text-muted-foreground tabular-nums">
                      {formatAmount(line.quantity, language)} {line.unit_code ?? ""}
                    </div>
                    {line.item && !draft.showEquivalent && (
                      <Button
                        type="button"
                        size="sm"
                        variant="link"
                        className="h-auto p-0 text-xs"
                        onClick={() => setLine(line.id, { showEquivalent: true })}
                      >
                        {t("purchasing.rfqs.offerEquivalent")}
                      </Button>
                    )}
                    {draft.showEquivalent && (
                      <ItemPicker
                        id={`quote-equivalent-${line.position}`}
                        label={t("purchasing.rfqs.equivalent")}
                        value={draft.equivalent}
                        excludeId={line.item ?? undefined}
                        onChange={(item) => setLine(line.id, { equivalent: item })}
                      />
                    )}
                  </td>
                  <td className="py-2 pr-2">
                    <Input
                      aria-label={t("purchasing.rfqs.priceOf", { name })}
                      inputMode="decimal"
                      className="w-28"
                      placeholder={t("purchasing.rfqs.notQuoted")}
                      value={draft.price}
                      onChange={(event) => setLine(line.id, { price: event.target.value })}
                    />
                  </td>
                  <td className="py-2 pr-2">
                    <Input
                      aria-label={t("purchasing.rfqs.quantityOf", { name })}
                      inputMode="decimal"
                      className="w-24"
                      placeholder={formatAmount(line.quantity, language)}
                      value={draft.quantity}
                      onChange={(event) => setLine(line.id, { quantity: event.target.value })}
                    />
                  </td>
                  <td className="py-2 pr-2">
                    <Input
                      aria-label={t("purchasing.rfqs.leadTimeOf", { name })}
                      type="number"
                      min="0"
                      className="w-20"
                      value={draft.leadTime}
                      onChange={(event) => setLine(line.id, { leadTime: event.target.value })}
                    />
                  </td>
                  <td className="py-2">
                    <Input
                      aria-label={t("purchasing.rfqs.commentOf", { name })}
                      value={draft.comment}
                      onChange={(event) => setLine(line.id, { comment: event.target.value })}
                    />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <Field id="quote-notes" label={t("purchasing.rfqs.notes")}>
          <Textarea id="quote-notes" rows={2} {...text("notes")} />
        </Field>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button disabled={actions.recordQuote.isPending} onClick={() => void submit()}>
            {t("purchasing.rfqs.saveQuote")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
