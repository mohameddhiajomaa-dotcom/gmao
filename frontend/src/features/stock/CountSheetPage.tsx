import { Link } from "@tanstack/react-router";
import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { formatAmount, formatMoney } from "@/features/kpis/format";
import { isApiError } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { formatDay } from "@/lib/format";
import { type ScanResult } from "./api";
import { CountStatusBadge } from "./CountsPage";
import {
  isOpen,
  useCountAction,
  useRecordCount,
  useRecount,
  useStockCount,
  type StockCountLine,
} from "./counts-api";
import { ScanField } from "./ScanField";
import { SerialNumbersInput } from "@/features/serials/SerialNumbersInput";

/** « 8.000 » → « 8 » ; « 12.500 » → « 12.5 » (saisie). */
function plain(value: string | null) {
  return value === null ? "" : String(Number(value));
}

function matches(line: StockCountLine, scan: ScanResult) {
  if (scan.kind === "bin") return line.bin_code === scan.code;
  if (scan.kind === "lot") return line.lot === scan.id;
  if (scan.kind === "item") return line.item === (scan.item ?? scan.id);
  if (scan.kind === "serial") return line.item === scan.item;
  return false;
}

/** Ligne d'un article sérialisé : on liste les n° présents, puis « Enregistrer » (lot 20.1). */
function SerialCountCell({
  line,
  disabled,
  onSave,
}: {
  line: StockCountLine;
  disabled: boolean;
  onSave: (serials: string[]) => Promise<void>;
}) {
  const { t } = useTranslation();
  const [serials, setSerials] = useState<string[]>(line.counted_serials ?? []);
  const saved = JSON.stringify(line.counted_serials ?? null) === JSON.stringify(serials);
  if (disabled) {
    return <span className="font-mono text-xs">{(line.counted_serials ?? []).join(", ")}</span>;
  }
  return (
    <div className="grid min-w-64 gap-1">
      <SerialNumbersInput
        id={`count-serials-${line.id}`}
        label={t("counts.countedFor", { code: line.item_code })}
        value={serials}
        onChange={setSerials}
      />
      <Button
        type="button"
        size="sm"
        variant={saved ? "ghost" : "default"}
        disabled={saved}
        onClick={() => void onSave(serials)}
      >
        {saved ? t("serials.countSaved") : t("serials.saveCount")}
      </Button>
    </div>
  );
}

/** Feuille de comptage (utilisable sur téléphone) : comptage à l'aveugle, scan, enregistrement à
 * la sortie du champ ; pour qui peut valider : attendu, écart, valeur, recompter, valider. */
export function CountSheetPage({ countId }: { countId: string }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: me } = useMe();
  const currency = me?.organisation?.currency ?? "TND";
  const { data: count, isPending } = useStockCount(countId);
  const record = useRecordCount(countId);
  const recount = useRecount(countId);
  const action = useCountAction(countId);
  const [pinned, setPinned] = useState<string[]>([]);
  const [confirming, setConfirming] = useState<"validate" | "cancel" | null>(null);
  const inputs = useRef(new Map<string, HTMLInputElement>());

  if (isPending || !count) return <p className="text-muted-foreground">{t("common.loading")}</p>;

  const current = count;
  const site = count.site;
  const canCount = hasPerm(me, "inventory.change_stockcount", site);
  const counting = count.status === "DRAFT" || count.status === "IN_PROGRESS";
  const validator = count.can_validate;
  const lines = [...count.lines].sort((a, b) => {
    const rank = (line: StockCountLine) => {
      const index = pinned.indexOf(line.id);
      return index === -1 ? Number.MAX_SAFE_INTEGER : index;
    };
    return rank(a) - rank(b);
  });
  const qty = (value: string | null) =>
    value === null ? "" : formatAmount(value, language).replace(/,000$/, "");

  function onScan(scan: ScanResult) {
    const found = current.lines.filter((line) => matches(line, scan)).map((line) => line.id);
    if (found.length === 0) {
      toast.error(t("counts.notInCount", { code: scan.code }));
      return;
    }
    setPinned([...found, ...pinned.filter((id) => !found.includes(id))]);
    // Le champ de la ligne reçoit le focus une fois la ligne remontée en tête.
    window.setTimeout(() => inputs.current.get(found[0])?.focus(), 0);
  }

  async function save(line: StockCountLine, value: string) {
    const text = value.trim().replace(",", ".");
    if (text === "" || text === plain(line.counted_qty)) return;
    try {
      await record.mutateAsync({ line: line.id, counted_qty: text });
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  async function saveSerials(line: StockCountLine, serials: string[]) {
    try {
      await record.mutateAsync({ line: line.id, counted_serials: serials });
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  async function run(kind: "finish" | "validate" | "cancel") {
    try {
      await action.mutateAsync({ action: kind });
      toast.success(t(`counts.done.${kind}`));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  async function resetLine(line: StockCountLine) {
    try {
      await recount.mutateAsync(line.id);
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  const total = count.variance_value;

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-1">
          <Link
            to="/stock/counts"
            className="text-sm text-primary underline-offset-4 hover:underline"
          >
            {t("counts.back")}
          </Link>
          <h1 className="flex flex-wrap items-center gap-2 text-2xl font-semibold">
            <span className="font-mono">{count.code}</span>
            <CountStatusBadge status={count.status} />
          </h1>
          <p className="text-sm text-muted-foreground">
            {t(`counts.modes.${count.mode}`)} · {count.warehouse_code} · {count.warehouse_name}
            {count.planned_on
              ? ` · ${t("counts.plannedOnShort", { date: formatDay(count.planned_on, language) })}`
              : ""}
          </p>
          <p className="text-sm font-medium">
            {t("counts.progress", { counted: count.counted_lines, total: count.lines_count })}
          </p>
          {validator && total !== null && count.counted_lines > 0 && (
            <p className="text-sm">
              {t("counts.totalVariance", { value: formatMoney(total, language, currency) })}
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          {canCount && counting && (
            <Button onClick={() => void run("finish")} disabled={action.isPending}>
              {t("counts.finish")}
            </Button>
          )}
          {validator && count.status === "COUNTED" && (
            <Button onClick={() => setConfirming("validate")}>{t("counts.validate")}</Button>
          )}
          {(canCount || validator) && isOpen(count.status) && (
            <Button variant="outline" onClick={() => setConfirming("cancel")}>
              {t("counts.cancel")}
            </Button>
          )}
        </div>
      </div>
      {canCount && counting && (
        <div className="max-w-sm">
          <ScanField id="count-scan" onResolved={onScan} />
        </div>
      )}
      <div className="overflow-x-auto">
        <table className="w-full text-sm" aria-label={t("counts.sheet")}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-2 pr-3 font-medium">{t("stock.item")}</th>
              <th className="py-2 pr-3 font-medium">{t("counts.bin")}</th>
              <th className="py-2 pr-3 font-medium">{t("stock.lot")}</th>
              <th className="py-2 pr-3 font-medium">{t("counts.counted")}</th>
              {validator && (
                <>
                  <th className="py-2 pr-3 text-right font-medium">{t("counts.expected")}</th>
                  <th className="py-2 pr-3 text-right font-medium">{t("counts.variance")}</th>
                  <th className="py-2 pr-3 text-right font-medium">{t("counts.varianceValue")}</th>
                  <th className="py-2 font-medium">
                    <span className="sr-only">{t("counts.actions")}</span>
                  </th>
                </>
              )}
            </tr>
          </thead>
          <tbody>
            {lines.map((line) => {
              const differs = line.variance !== null && Number(line.variance) !== 0;
              return (
                <tr key={line.id} className="border-b align-middle">
                  <td className="py-2 pr-3">
                    <span className="font-mono">{line.item_code}</span>
                    <div>{line.item_name}</div>
                  </td>
                  <td className="py-2 pr-3 font-mono">{line.bin_code ?? ""}</td>
                  <td className="py-2 pr-3">
                    {line.lot_number ?? ""}
                    {line.lot_expires_on ? ` · ${formatDay(line.lot_expires_on, language)}` : ""}
                  </td>
                  <td className="py-2 pr-3">
                    {line.tracking === "SERIAL" ? (
                      <SerialCountCell
                        key={`${line.id}-${(line.counted_serials ?? []).join(",")}`}
                        line={line}
                        disabled={!canCount || !counting}
                        onSave={(serials) => saveSerials(line, serials)}
                      />
                    ) : (
                      <div className="flex items-center gap-2">
                        <Input
                          key={`${line.id}-${line.counted_qty ?? ""}`}
                          ref={(node) => {
                            if (node) inputs.current.set(line.id, node);
                            else inputs.current.delete(line.id);
                          }}
                          aria-label={t("counts.countedFor", { code: line.item_code })}
                          className="w-28 tabular-nums"
                          inputMode="decimal"
                          defaultValue={plain(line.counted_qty)}
                          disabled={!canCount || !counting}
                          onBlur={(event) => void save(line, event.target.value)}
                          onKeyDown={(event) => {
                            if (event.key === "Enter") event.currentTarget.blur();
                          }}
                        />
                        <span className="text-muted-foreground">{line.stock_unit}</span>
                      </div>
                    )}
                  </td>
                  {validator && (
                    <>
                      <td className="py-2 pr-3 text-right tabular-nums">
                        {qty(line.expected_qty)}
                      </td>
                      <td
                        className={`py-2 pr-3 text-right tabular-nums ${differs ? "font-medium text-destructive" : ""}`}
                      >
                        {qty(line.variance)}
                      </td>
                      <td className="py-2 pr-3 text-right tabular-nums">
                        {line.variance_value === null
                          ? ""
                          : formatMoney(line.variance_value, language, currency)}
                      </td>
                      <td className="py-2">
                        {line.counted_qty !== null &&
                          (count.status === "IN_PROGRESS" || count.status === "COUNTED") && (
                            <Button variant="ghost" size="sm" onClick={() => void resetLine(line)}>
                              {t("counts.recount")}
                            </Button>
                          )}
                      </td>
                    </>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <ConfirmDialog
        open={confirming === "validate"}
        onOpenChange={(open) => !open && setConfirming(null)}
        title={t("counts.validateTitle", { code: count.code })}
        description={t("counts.validateDescription", {
          lines: count.variance_lines ?? 0,
          value: formatMoney(total ?? "0", language, currency),
        })}
        confirmLabel={t("counts.validateConfirm")}
        onConfirm={() => run("validate")}
      />
      <ConfirmDialog
        open={confirming === "cancel"}
        onOpenChange={(open) => !open && setConfirming(null)}
        title={t("counts.cancelTitle", { code: count.code })}
        description={t("counts.cancelDescription")}
        confirmLabel={t("counts.cancel")}
        destructive
        onConfirm={() => run("cancel")}
      />
    </div>
  );
}
