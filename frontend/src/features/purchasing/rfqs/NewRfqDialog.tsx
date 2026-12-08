import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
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
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { formatAmount } from "@/features/kpis/format";
import { ItemPicker, type ItemOption } from "@/features/items/ItemPicker";
import { api } from "@/lib/api/client";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { usePurchaseRequests } from "../api";
import { errorMessage } from "../messages";
import { useCreateRfq, type Rfq } from "./api";

type DirectLine = { key: number; item: ItemOption | null; quantity: string };

function inDays(days: number): string {
  const day = new Date();
  day.setDate(day.getDate() + days);
  return day.toISOString().slice(0, 10);
}

/** Article proposé d'office (lien « Demande de prix » de la page des risques). */
function useItemOption(id?: string) {
  return useQuery({
    queryKey: ["items", "option", id ?? ""],
    enabled: Boolean(id),
    queryFn: async (): Promise<ItemOption> => {
      const { data, error } = await api.GET("/api/v1/items/{id}/", {
        params: { path: { id: id as string } },
      });
      if (error || !data) throw error ?? new Error("Article indisponible");
      return { id: data.id, code: data.code ?? "", name: data.name ?? "" };
    },
  });
}

/** Nouvelle demande de prix : lignes de DA approuvées libres et/ou articles du catalogue. Les
 * fournisseurs se consultent ensuite sur la fiche (suggestions d'après les conditions d'achat). */
export function NewRfqDialog({
  initialItem,
  initialLines = [],
  onClose,
  onCreated,
}: {
  initialItem?: string;
  initialLines?: string[];
  onClose: () => void;
  onCreated: (rfq: Rfq) => void;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: me } = useMe();
  const create = useCreateRfq();
  const sites = (me?.sites ?? []).filter((site) => hasPerm(me, "purchasing.add_rfq", site.id));
  const { data: requests } = usePurchaseRequests({ status: "APPROVED", pageSize: 100 });
  const free = useMemo(
    () =>
      (requests?.results ?? []).flatMap((request) =>
        request.lines
          .filter((line) => !line.ordered && !line.open_rfq)
          .map((line) => ({ ...line, request })),
      ),
    [requests],
  );
  const [siteId, setSiteId] = useState<string>("");
  const [selected, setSelected] = useState<string[]>(initialLines);
  // `null` tant que l'acheteur n'a rien changé : l'article proposé (page des risques) s'affiche.
  const [edited, setEdited] = useState<DirectLine[] | null>(null);
  const [due, setDue] = useState(inDays(7));
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const prefilled = useItemOption(initialItem);
  const direct: DirectLine[] =
    edited ?? (prefilled.data ? [{ key: 0, item: prefilled.data, quantity: "1" }] : []);
  const setDirect = (change: (rows: DirectLine[]) => DirectLine[]) => setEdited(change(direct));

  const firstSelected = free.find((line) => selected.includes(line.id));
  const site = siteId || firstSelected?.request.site || sites[0]?.id || "";
  const lines = free.filter((line) => line.request.site === site);

  function toggle(id: string, checked: boolean) {
    setSelected((ids) => (checked ? [...ids, id] : ids.filter((value) => value !== id)));
  }

  function updateDirect(key: number, patch: Partial<DirectLine>) {
    setDirect((rows) => rows.map((row) => (row.key === key ? { ...row, ...patch } : row)));
  }

  async function submit() {
    setError(null);
    const requestLines = selected.filter((id) => lines.some((line) => line.id === id));
    const items = direct
      .filter((row) => row.item && Number(row.quantity) > 0)
      .map((row) => ({ item: (row.item as ItemOption).id, quantity: row.quantity }));
    if (!site || (requestLines.length === 0 && items.length === 0)) {
      setError(t("purchasing.rfqs.needLines"));
      return;
    }
    try {
      const rfq = await create.mutateAsync({
        site,
        request_line_ids: requestLines,
        items,
        response_due_on: due || null,
        notes,
      });
      onCreated(rfq);
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>{t("purchasing.rfqs.newTitle")}</DialogTitle>
        </DialogHeader>
        <p className="text-sm text-muted-foreground">{t("purchasing.rfqs.newHint")}</p>
        <Field id="rfq-site" label={t("purchasing.orders.site")}>
          <NativeSelect
            id="rfq-site"
            className="w-full"
            value={site}
            onChange={(event) => setSiteId(event.target.value)}
          >
            {sites.map((option) => (
              <NativeSelectOption key={option.id} value={option.id}>
                {option.code} · {option.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <fieldset className="grid gap-1">
          <legend className="mb-1 text-sm font-medium">{t("purchasing.rfqs.requestLines")}</legend>
          {lines.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("purchasing.rfqs.noFreeLines")}</p>
          ) : (
            <ul className="grid gap-1 text-sm">
              {lines.map((line) => {
                const label = `${line.request.code} · ${
                  line.item_code ? `${line.item_code} ${line.item_name}` : line.description
                }`;
                return (
                  <li key={line.id}>
                    <label className="flex flex-wrap items-center gap-2">
                      <input
                        type="checkbox"
                        aria-label={label}
                        checked={selected.includes(line.id)}
                        onChange={(event) => toggle(line.id, event.target.checked)}
                      />
                      <span>{label}</span>
                      <span className="text-muted-foreground tabular-nums">
                        · {formatAmount(line.quantity, language)} {line.unit_code ?? ""}
                      </span>
                    </label>
                  </li>
                );
              })}
            </ul>
          )}
        </fieldset>
        <fieldset className="grid gap-2">
          <legend className="mb-1 text-sm font-medium">{t("purchasing.rfqs.directLines")}</legend>
          {direct.map((row, index) => (
            <div key={row.key} className="flex flex-wrap items-end gap-2">
              <div className="min-w-64 flex-1">
                <ItemPicker
                  id={`rfq-item-${index}`}
                  label={t("purchasing.rfqs.item")}
                  value={row.item}
                  onChange={(item) => updateDirect(row.key, { item })}
                />
              </div>
              <Field id={`rfq-quantity-${index}`} label={t("purchasing.rfqs.quantity")}>
                <Input
                  id={`rfq-quantity-${index}`}
                  className="w-28"
                  type="number"
                  min="0"
                  step="any"
                  value={row.quantity}
                  onChange={(event) => updateDirect(row.key, { quantity: event.target.value })}
                />
              </Field>
              <Button
                type="button"
                variant="ghost"
                onClick={() => setDirect((rows) => rows.filter((other) => other.key !== row.key))}
              >
                {t("purchasing.rfqs.remove")}
              </Button>
            </div>
          ))}
          <div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() =>
                setDirect((rows) => [...rows, { key: Date.now(), item: null, quantity: "1" }])
              }
            >
              {t("purchasing.rfqs.addItem")}
            </Button>
          </div>
        </fieldset>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field id="rfq-due" label={t("purchasing.rfqs.responseDue")}>
            <Input
              id="rfq-due"
              type="date"
              value={due}
              onChange={(event) => setDue(event.target.value)}
            />
          </Field>
          <Field id="rfq-notes" label={t("purchasing.rfqs.notes")}>
            <Textarea
              id="rfq-notes"
              rows={2}
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
            />
          </Field>
        </div>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button disabled={create.isPending} onClick={() => void submit()}>
            {t("purchasing.rfqs.createSubmit")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
