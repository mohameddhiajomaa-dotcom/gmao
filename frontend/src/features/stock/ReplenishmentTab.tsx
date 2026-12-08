import { Link } from "@tanstack/react-router";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { formatTimestamp } from "@/features/audit/format";
import { formatAmount } from "@/features/kpis/format";
import { errorMessage } from "@/features/purchasing/messages";
import { formatDay } from "@/lib/format";
import { useMe } from "@/lib/auth/session";
import { useStock } from "./api";
import {
  useReplenishment,
  useReplenishmentAction,
  type ForceValues,
  type Replenishment,
} from "./replenishment-api";

type Field = "safety_stock" | "reorder_point" | "order_up_to" | "max_qty";
const FIELDS: Field[] = ["safety_stock", "reorder_point", "order_up_to", "max_qty"];
const QTY_RULES = ["EOQ", "FIXED", "UP_TO_MAX"] as const;
type QtyRule = (typeof QTY_RULES)[number];

/** Fiche article, onglet « Réapprovisionnement » : politique de l'article ; par magasin, valeurs
 * appliquées et proposées, explication du calcul, appliquer ou forcer ; prochains besoins des
 * OT en juste-à-temps et à la demande. */
export function ReplenishmentTab({
  itemId,
  onShowPolicy,
}: {
  itemId: string;
  onShowPolicy?: () => void;
}) {
  const { t } = useTranslation();
  const { data: lines, isPending } = useStock({ item: itemId });
  const rows = lines?.results ?? [];
  if (isPending) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("replenishment.noStockLine")}</p>;
  }
  return (
    <div className="grid gap-4">
      {rows.map((line) => (
        <ReplenishmentPanel key={line.id} lineId={line.id} onShowPolicy={onShowPolicy} />
      ))}
    </div>
  );
}

function ReplenishmentPanel({
  lineId,
  onShowPolicy,
}: {
  lineId: string;
  onShowPolicy?: () => void;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: me } = useMe();
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const headingId = useId();
  const { data } = useReplenishment(lineId);
  const action = useReplenishmentAction(lineId);
  const [forcing, setForcing] = useState(false);
  if (!data) return null;
  const proposal = data.proposal;
  const usesThresholds = data.policy === "REORDER_POINT" || data.policy === "CALENDAR";
  const run = (kind: "recompute" | "apply") =>
    action.mutate(
      { kind },
      {
        onSuccess: () =>
          toast.success(
            kind === "apply" ? t("replenishment.applied") : t("replenishment.recomputed"),
          ),
        onError: (error) => toast.error(errorMessage(error, t("replenishment.actionFailed"))),
      },
    );
  return (
    <section aria-labelledby={headingId} className="grid gap-3 rounded-md border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id={headingId} className="text-lg font-semibold">
          {t("replenishment.warehouse", { code: data.warehouse_code })}
        </h2>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="outline">{t(`classification.policies.${data.policy}`)}</Badge>
          {data.is_manual && <Badge variant="secondary">{t("replenishment.forced")}</Badge>}
          {proposal && (
            <Badge variant="outline">{t(`replenishment.models.${proposal.model}`)}</Badge>
          )}
        </div>
      </div>
      <p className="text-sm text-muted-foreground">
        <Link
          to="/stock/replenishment/settings"
          className="float-right underline-offset-4 hover:underline"
        >
          {t("replenishment.settingsLink")}
        </Link>
        {t("replenishment.policyHint")}{" "}
        {onShowPolicy && (
          <button type="button" className="underline underline-offset-4" onClick={onShowPolicy}>
            {t("replenishment.changePolicy")}
          </button>
        )}
      </p>
      {usesThresholds || data.applied.safety_stock !== null ? (
        <table className="w-full text-sm" aria-label={t("replenishment.thresholds")}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-1 pr-3 font-medium">{t("replenishment.threshold")}</th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("replenishment.appliedValue")}
              </th>
              <th className="py-1 text-right font-medium">{t("replenishment.proposedValue")}</th>
            </tr>
          </thead>
          <tbody>
            {FIELDS.map((field) => (
              <tr key={field} className="border-b tabular-nums">
                <td className="py-1 pr-3">{t(`replenishment.fields.${field}`)}</td>
                <td className="py-1 pr-3 text-right">
                  {formatAmount(data.applied[field], language)}
                </td>
                <td className="py-1 text-right">{formatAmount(proposal?.[field], language)}</td>
              </tr>
            ))}
            <tr className="border-b tabular-nums">
              <td className="py-1 pr-3">{t("replenishment.fields.eoq")}</td>
              <td className="py-1 pr-3 text-right">{formatAmount(data.applied.eoq, language)}</td>
              <td className="py-1 text-right">{formatAmount(proposal?.eoq, language)}</td>
            </tr>
          </tbody>
        </table>
      ) : null}
      {proposal ? (
        <div className="grid gap-1 text-sm">
          <p>{proposal.explanation}</p>
          {data.computed_at && (
            <p className="text-muted-foreground">
              {t("replenishment.computedAt", {
                date: formatTimestamp(data.computed_at, language, timeZone),
              })}
            </p>
          )}
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">{t("replenishment.notComputed")}</p>
      )}
      {data.applied_at && (
        <p className="text-sm text-muted-foreground">
          {t(data.is_manual ? "replenishment.forcedBy" : "replenishment.appliedBy", {
            name: data.applied_by_name ?? "",
            date: formatTimestamp(data.applied_at, language, timeZone),
          })}
        </p>
      )}
      {data.can_change && (
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" disabled={action.isPending} onClick={() => run("recompute")}>
            {t("replenishment.recompute")}
          </Button>
          <Button disabled={action.isPending || !proposal} onClick={() => run("apply")}>
            {t("replenishment.apply")}
          </Button>
          <Button variant="outline" onClick={() => setForcing((value) => !value)}>
            {t("replenishment.force")}
          </Button>
        </div>
      )}
      {forcing && data.can_change && (
        <ForceForm data={data} lineId={lineId} onDone={() => setForcing(false)} />
      )}
      <PackagingTable data={data} />
      {(data.policy === "JUST_IN_TIME" || data.policy === "ON_DEMAND") && (
        <NeedsTable data={data} />
      )}
    </section>
  );
}

/** Conditionnement du fournisseur principal : la quantité d'une DA est arrondie au nombre
 * entier de conditionnements, au moins le minimum de commande. */
function PackagingTable({ data }: { data: Replenishment }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: lines } = useStock({ item: data.item });
  const stockUnit = lines?.results.find((row) => row.id === data.item_stock)?.stock_unit ?? "";
  const packing = data.packaging;
  const qty = (value: string | null | undefined) =>
    formatAmount(value ?? null, language).replace(/,000$/, "");
  if (!packing) {
    return <p className="text-sm text-muted-foreground">{t("replenishment.noSupplier")}</p>;
  }
  const rows: [string, string][] = [
    [t("replenishment.packing.supplier"), packing.supplier_name],
    [
      t("replenishment.packing.pack"),
      `${qty(packing.pack_quantity)} ${packing.purchase_unit} = ${qty(packing.pack_stock_qty)} ${stockUnit}`,
    ],
    [
      t("replenishment.packing.minimum"),
      `${qty(packing.min_order_qty)} ${packing.purchase_unit} = ${qty(packing.min_stock_qty)} ${stockUnit}`,
    ],
  ];
  if (data.next_order_qty) {
    rows.push([t("replenishment.packing.nextOrder"), `${qty(data.next_order_qty)} ${stockUnit}`]);
  }
  return (
    <table className="w-full text-sm" aria-label={t("replenishment.packing.title")}>
      <caption className="pb-1 text-left font-medium">{t("replenishment.packing.title")}</caption>
      <tbody>
        {rows.map(([label, value]) => (
          <tr key={label} className="border-b last:border-0">
            <td className="py-1 pr-3 text-muted-foreground">{label}</td>
            <td className="py-1 tabular-nums">{value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function NeedsTable({ data }: { data: Replenishment }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  if (data.needs.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("replenishment.noNeeds")}</p>;
  }
  return (
    <table className="w-full text-sm" aria-label={t("replenishment.needs")}>
      <thead>
        <tr className="border-b text-left text-muted-foreground">
          <th className="py-1 pr-3 font-medium">{t("replenishment.workOrder")}</th>
          <th className="py-1 pr-3 font-medium">{t("replenishment.neededBy")}</th>
          <th className="py-1 pr-3 text-right font-medium">{t("replenishment.quantityNeeded")}</th>
          <th className="py-1 pr-3 font-medium">{t("replenishment.orderBy")}</th>
          <th className="py-1 font-medium">{t("replenishment.openRequest")}</th>
        </tr>
      </thead>
      <tbody>
        {data.needs.map((need) => (
          <tr key={need.work_order_part} className="border-b tabular-nums">
            <td className="py-1 pr-3">
              <Link
                to="/work-orders/$workOrderId"
                params={{ workOrderId: need.work_order }}
                className="font-mono underline-offset-4 hover:underline"
              >
                {need.work_order_code}
              </Link>
            </td>
            <td className="py-1 pr-3">
              {need.needed_by ? formatDay(need.needed_by, language) : ""}
            </td>
            <td className="py-1 pr-3 text-right">{formatAmount(need.quantity_needed, language)}</td>
            <td className="py-1 pr-3">{need.order_by ? formatDay(need.order_by, language) : ""}</td>
            <td className="py-1">
              {need.open_request ? (
                <Link
                  to="/purchasing/requests/$requestId"
                  params={{ requestId: need.open_request.id }}
                  className="font-mono underline-offset-4 hover:underline"
                >
                  {need.open_request.code}
                </Link>
              ) : (
                ""
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const toNumber = (value: string) => (value.trim() === "" ? null : Number(value.replace(",", ".")));

function ForceForm({
  data,
  lineId,
  onDone,
}: {
  data: Replenishment;
  lineId: string;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const action = useReplenishmentAction(lineId);
  const initial = (value: string | null) => (value === null ? "" : String(Number(value)));
  const [values, setValues] = useState<Record<Field, string>>({
    safety_stock: initial(data.applied.safety_stock),
    reorder_point: initial(data.applied.reorder_point),
    order_up_to: initial(data.applied.order_up_to),
    max_qty: initial(data.applied.max_qty),
  });
  const [period, setPeriod] = useState(
    data.applied.review_period_days ? String(data.applied.review_period_days) : "",
  );
  const [rule, setRule] = useState<QtyRule>(data.applied.order_qty_rule);
  const [fixed, setFixed] = useState(initial(data.applied.fixed_order_qty));
  const [error, setError] = useState<string | null>(null);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    const numbers = Object.fromEntries(
      FIELDS.map((field) => [field, toNumber(values[field])]),
    ) as Record<Field, number | null>;
    if (FIELDS.some((field) => numbers[field] !== null && Number.isNaN(numbers[field]))) {
      setError(t("replenishment.errors.number"));
      return;
    }
    if (FIELDS.some((field) => (numbers[field] ?? 0) < 0)) {
      setError(t("replenishment.errors.negative"));
      return;
    }
    const { safety_stock: safety, reorder_point: point, max_qty: maximum } = numbers;
    if (safety !== null && point !== null && point < safety) {
      setError(t("replenishment.errors.pointBelowSafety"));
      return;
    }
    if (maximum !== null && point !== null && maximum < point) {
      setError(t("replenishment.errors.maxBelowPoint"));
      return;
    }
    setError(null);
    const body: ForceValues = {
      safety_stock: numbers.safety_stock === null ? null : String(numbers.safety_stock),
      reorder_point: numbers.reorder_point === null ? null : String(numbers.reorder_point),
      order_up_to: numbers.order_up_to === null ? null : String(numbers.order_up_to),
      max_qty: numbers.max_qty === null ? null : String(numbers.max_qty),
      min_qty: numbers.safety_stock === null ? null : String(numbers.safety_stock),
      review_period_days: period.trim() === "" ? null : Number(period),
      order_qty_rule: rule,
      fixed_order_qty: rule === "FIXED" && fixed.trim() !== "" ? fixed : null,
    };
    action.mutate(
      { kind: "force", values: body },
      {
        onSuccess: () => {
          toast.success(t("replenishment.forcedSaved"));
          onDone();
        },
        onError: (failure) => setError(errorMessage(failure, t("replenishment.actionFailed"))),
      },
    );
  };

  return (
    <form className="grid gap-3 rounded-md bg-muted/40 p-3" onSubmit={submit} noValidate>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {FIELDS.map((field) => (
          <div key={field} className="grid gap-1">
            <Label htmlFor={`${lineId}-${field}`}>{t(`replenishment.fields.${field}`)}</Label>
            <Input
              id={`${lineId}-${field}`}
              inputMode="decimal"
              value={values[field]}
              onChange={(event) => setValues({ ...values, [field]: event.target.value })}
            />
          </div>
        ))}
        <div className="grid gap-1">
          <Label htmlFor={`${lineId}-period`}>{t("replenishment.fields.review_period_days")}</Label>
          <Input
            id={`${lineId}-period`}
            inputMode="numeric"
            value={period}
            onChange={(event) => setPeriod(event.target.value)}
          />
        </div>
        <div className="grid gap-1">
          <Label htmlFor={`${lineId}-rule`}>{t("replenishment.fields.order_qty_rule")}</Label>
          <NativeSelect
            id={`${lineId}-rule`}
            value={rule}
            onChange={(event) => setRule(event.target.value as QtyRule)}
          >
            {QTY_RULES.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`replenishment.rules.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        {rule === "FIXED" && (
          <div className="grid gap-1">
            <Label htmlFor={`${lineId}-fixed`}>{t("replenishment.fields.fixed_order_qty")}</Label>
            <Input
              id={`${lineId}-fixed`}
              inputMode="decimal"
              value={fixed}
              onChange={(event) => setFixed(event.target.value)}
            />
          </div>
        )}
      </div>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" disabled={action.isPending}>
          {t("replenishment.saveForced")}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          {t("common.cancel")}
        </Button>
      </div>
    </form>
  );
}
