import { zodResolver } from "@hookform/resolvers/zod";
import type { TFunction } from "i18next";
import { Link } from "@tanstack/react-router";
import { ChartLine, Pencil, Trash2 } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { toast } from "sonner";
import { z } from "zod";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useCompanyOptions } from "@/features/companies/api";
import { CompanyStatusBadge } from "@/features/companies/labels";
import { ItemPicker, type ItemOption } from "@/features/items/ItemPicker";
import { formatAmount } from "@/features/kpis/format";
import { applyFieldErrors, isApiError } from "@/lib/api/errors";
import { useOrgPermission } from "@/lib/auth/permissions";
import {
  useDeleteSupplierItem,
  usePriceHistory,
  useSaveSupplierItem,
  useSupplierItems,
  type SupplierItem,
} from "./api";
import { formatPrice } from "./format";
import { ItemRankingSection } from "./ItemRankingSection";

type Props = { itemId?: string; supplierId?: string };

/** Conditions d'achat d'un article (vu de l'article) ou d'un fournisseur (vu du fournisseur) :
 *  principal en tête, prix et devise, délai, conditionnement ; courbe des prix en dessous. */
export function SupplierItemsTab({ itemId, supplierId }: Props) {
  const { t } = useTranslation();
  const bySupplier = Boolean(supplierId);
  const { data: rows = [], isPending } = useSupplierItems({ item: itemId, supplier: supplierId });
  const canAdd = useOrgPermission("purchasing.add_supplieritem");
  const canChange = useOrgPermission("purchasing.change_supplieritem");
  const canDelete = useOrgPermission("purchasing.delete_supplieritem");
  const remove = useDeleteSupplierItem();
  const [editing, setEditing] = useState<SupplierItem | "new" | null>(null);
  const [deleting, setDeleting] = useState<SupplierItem | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const selected = rows.find((row) => row.id === selectedId) ?? rows[0] ?? null;
  const nameOf = (row: SupplierItem) =>
    bySupplier ? `${row.item_code} · ${row.item_name}` : row.supplier_name;
  const title = bySupplier
    ? t("purchasing.conditions.supplierTitle")
    : t("purchasing.conditions.title");

  async function handleDelete() {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success(t("purchasing.conditions.deleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <div className="grid gap-6">
      {itemId && <ItemRankingSection itemId={itemId} />}
      <section className="grid gap-2">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-lg font-semibold">{title}</h2>
          {canAdd && (
            <Button size="sm" onClick={() => setEditing("new")}>
              {bySupplier ? t("purchasing.conditions.addItem") : t("purchasing.conditions.add")}
            </Button>
          )}
        </div>
        {isPending ? (
          <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
        ) : rows.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("purchasing.conditions.empty")}</p>
        ) : (
          <div className="overflow-x-auto rounded-md border">
            <Table aria-label={title}>
              <TableHeader>
                <TableRow>
                  <TableHead>
                    {bySupplier
                      ? t("purchasing.conditions.item")
                      : t("purchasing.conditions.supplier")}
                  </TableHead>
                  <TableHead>{t("purchasing.conditions.supplierReference")}</TableHead>
                  <TableHead className="text-right">
                    {t("purchasing.conditions.unitPrice")}
                  </TableHead>
                  <TableHead className="text-right">
                    {t("purchasing.conditions.leadTime")}
                  </TableHead>
                  <TableHead className="text-right">{t("purchasing.conditions.pack")}</TableHead>
                  <TableHead className="text-right">
                    {t("purchasing.conditions.minOrder")}
                  </TableHead>
                  <TableHead>{t("purchasing.conditions.validUntil")}</TableHead>
                  <TableHead className="w-28" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((row) => (
                  <ConditionRow
                    key={row.id}
                    row={row}
                    name={nameOf(row)}
                    bySupplier={bySupplier}
                    selected={row.id === selected?.id}
                    canChange={canChange}
                    canDelete={canDelete}
                    onShowPrices={() => setSelectedId(row.id)}
                    onEdit={() => setEditing(row)}
                    onDelete={() => setDeleting(row)}
                  />
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </section>
      {selected && <PriceHistorySection condition={selected} name={nameOf(selected)} />}
      {editing && (
        <ConditionDialog
          itemId={itemId}
          supplierId={supplierId}
          condition={editing === "new" ? undefined : editing}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t("purchasing.conditions.deleteTitle", {
          name: deleting ? nameOf(deleting) : "",
        })}
        description={t("purchasing.conditions.deleteDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </div>
  );
}

type RowProps = {
  row: SupplierItem;
  name: string;
  bySupplier: boolean;
  selected: boolean;
  canChange: boolean;
  canDelete: boolean;
  onShowPrices: () => void;
  onEdit: () => void;
  onDelete: () => void;
};

function ConditionRow({
  row,
  name,
  bySupplier,
  selected,
  canChange,
  canDelete,
  ...actions
}: RowProps) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  return (
    <TableRow data-state={selected ? "selected" : undefined}>
      <TableCell>
        <div className="flex flex-wrap items-center gap-2">
          {/* Fiche du fournisseur (ou de l'article depuis la fiche du fournisseur). */}
          {bySupplier ? (
            <Link
              to="/items/$itemId"
              params={{ itemId: row.item }}
              className="underline-offset-4 hover:underline"
            >
              {name}
            </Link>
          ) : (
            <Link
              to="/companies/$companyId"
              params={{ companyId: row.supplier }}
              className="font-medium text-primary underline-offset-4 hover:underline"
            >
              {name}
            </Link>
          )}
          {row.is_main && <Badge>{t("purchasing.conditions.main")}</Badge>}
          {!row.is_active && <Badge variant="outline">{t("purchasing.conditions.inactive")}</Badge>}
          {row.supplier_status !== "APPROVED" && (
            <CompanyStatusBadge
              status={row.supplier_status as Parameters<typeof CompanyStatusBadge>[0]["status"]}
            />
          )}
        </div>
      </TableCell>
      <TableCell className="font-mono">{row.supplier_reference || "—"}</TableCell>
      <TableCell className="text-right tabular-nums">
        {formatPrice(row.unit_price, language, row.currency ?? "")}
      </TableCell>
      <TableCell className="text-right tabular-nums">
        {row.lead_time_days == null
          ? "—"
          : t("purchasing.conditions.days", { count: row.lead_time_days })}
      </TableCell>
      <TableCell className="text-right tabular-nums">
        {formatAmount(row.pack_quantity ?? null, language)} {row.purchase_unit_code ?? ""}
      </TableCell>
      <TableCell className="text-right tabular-nums">
        {formatAmount(row.min_order_qty ?? null, language)}
      </TableCell>
      <TableCell>{row.price_valid_until ?? "—"}</TableCell>
      <TableCell className="flex gap-1">
        <Button
          variant="ghost"
          size="icon"
          aria-label={t("purchasing.conditions.showPrices", { name })}
          onClick={actions.onShowPrices}
        >
          <ChartLine className="size-4" aria-hidden />
        </Button>
        {canChange && (
          <Button
            variant="ghost"
            size="icon"
            aria-label={t("purchasing.conditions.edit", { name })}
            onClick={actions.onEdit}
          >
            <Pencil className="size-4" aria-hidden />
          </Button>
        )}
        {canDelete && (
          <Button
            variant="ghost"
            size="icon"
            aria-label={t("purchasing.conditions.delete", { name })}
            onClick={actions.onDelete}
          >
            <Trash2 className="size-4" aria-hidden />
          </Button>
        )}
      </TableCell>
    </TableRow>
  );
}

/** Courbe des prix d'une condition d'achat, puis la même série en tableau. */
function PriceHistorySection({ condition, name }: { condition: SupplierItem; name: string }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: points = [] } = usePriceHistory(condition.id);
  const data = points.map((point) => ({
    date: point.effective_on,
    price: Number(point.unit_price),
  }));
  return (
    <section className="grid gap-2">
      <h2 className="text-lg font-semibold">{t("purchasing.conditions.pricesOf", { name })}</h2>
      {points.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("purchasing.conditions.noHistory")}</p>
      ) : (
        <>
          {points.length > 1 && (
            <div className="h-56 w-full" aria-hidden>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="date" fontSize={12} />
                  <YAxis fontSize={12} width={70} domain={["auto", "auto"]} />
                  <Tooltip
                    formatter={(value) =>
                      formatPrice(Number(value), language, condition.currency ?? "")
                    }
                  />
                  <Line
                    type="stepAfter"
                    dataKey="price"
                    name={t("purchasing.conditions.price")}
                    stroke="var(--chart-1)"
                    strokeWidth={2}
                    dot
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
          <table className="w-full text-sm" aria-label={t("purchasing.conditions.priceHistory")}>
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="py-1 pr-3 font-medium">{t("purchasing.conditions.date")}</th>
                <th className="py-1 pr-3 text-right font-medium">
                  {t("purchasing.conditions.price")}
                </th>
                <th className="py-1 font-medium">{t("purchasing.conditions.source")}</th>
              </tr>
            </thead>
            <tbody>
              {points.map((point) => (
                <tr key={point.id} className="border-b tabular-nums">
                  <td className="py-1 pr-3">{point.effective_on}</td>
                  <td className="py-1 pr-3 text-right">
                    {formatPrice(point.unit_price, language, point.currency)}
                  </td>
                  <td className="py-1">{t(`purchasing.conditions.sources.${point.source}`)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </section>
  );
}

const decimal = /^\d+([.,]\d+)?$/;

function makeSchema(t: TFunction) {
  const optionalNumber = z
    .string()
    .trim()
    .refine((value) => value === "" || decimal.test(value), t("validation.number"));
  return z.object({
    supplier: z.string().min(1, t("validation.required")),
    supplier_reference: z
      .string()
      .trim()
      .max(100, t("validation.maxLength", { max: 100 })),
    unit_price: z
      .string()
      .trim()
      .min(1, t("validation.required"))
      .refine((value) => decimal.test(value), t("validation.number")),
    currency: z
      .string()
      .trim()
      .refine((value) => value === "" || /^[A-Za-z]{3}$/.test(value), t("validation.currency")),
    lead_time_days: z
      .string()
      .trim()
      .refine((value) => value === "" || /^\d+$/.test(value), t("validation.number")),
    pack_quantity: optionalNumber,
    min_order_qty: optionalNumber,
    price_valid_until: z.string(),
    preference_rank: z.string().regex(/^\d+$/, t("validation.number")),
    is_active: z.boolean(),
  });
}

type FormValues = z.infer<ReturnType<typeof makeSchema>>;

const number = (value: string) => value.replace(",", ".");

function ConditionDialog({
  itemId,
  supplierId,
  condition,
  onOpenChange,
}: {
  itemId?: string;
  supplierId?: string;
  condition?: SupplierItem;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const save = useSaveSupplierItem();
  const { data: companies = [] } = useCompanyOptions();
  const [item, setItem] = useState<ItemOption | null>(
    condition ? { id: condition.item, code: condition.item_code, name: condition.item_name } : null,
  );
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t)),
    defaultValues: {
      supplier: condition?.supplier ?? supplierId ?? "",
      supplier_reference: condition?.supplier_reference ?? "",
      unit_price: condition?.unit_price ?? "",
      currency: condition?.currency ?? "",
      lead_time_days: condition?.lead_time_days?.toString() ?? "",
      pack_quantity: condition?.pack_quantity ?? "",
      min_order_qty: condition?.min_order_qty ?? "",
      price_valid_until: condition?.price_valid_until ?? "",
      preference_rank: String(condition?.preference_rank ?? 2),
      is_active: condition?.is_active ?? true,
    },
  });
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: FormValues) {
    setFormError(null);
    const target = itemId ?? item?.id;
    if (!target) {
      setFormError(t("validation.required"));
      return;
    }
    const body = {
      item: target,
      supplier: values.supplier,
      supplier_reference: values.supplier_reference,
      unit_price: number(values.unit_price),
      ...(values.currency ? { currency: values.currency.toUpperCase() } : {}),
      lead_time_days: values.lead_time_days === "" ? null : Number(values.lead_time_days),
      ...(values.pack_quantity ? { pack_quantity: number(values.pack_quantity) } : {}),
      ...(values.min_order_qty ? { min_order_qty: number(values.min_order_qty) } : {}),
      price_valid_until: values.price_valid_until || null,
      preference_rank: Number(values.preference_rank),
      is_active: values.is_active,
    };
    try {
      await save.mutateAsync({ id: condition?.id, body });
      toast.success(t("purchasing.conditions.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>
            {condition
              ? t("purchasing.conditions.editTitle")
              : supplierId
                ? t("purchasing.conditions.addItem")
                : t("purchasing.conditions.add")}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          {supplierId ? (
            <ItemPicker
              id="condition-item"
              label={t("purchasing.conditions.item")}
              value={item}
              onChange={setItem}
              disabled={Boolean(condition)}
            />
          ) : (
            <Field
              id="condition-supplier"
              label={t("purchasing.conditions.supplier")}
              error={errors.supplier?.message}
            >
              <NativeSelect
                id="condition-supplier"
                className="w-full"
                disabled={Boolean(condition)}
                {...register("supplier")}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {companies.map((company) => (
                  <NativeSelectOption key={company.id} value={company.id}>
                    {company.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
          )}
          <div className="grid gap-4 sm:grid-cols-3">
            <Field
              id="condition-reference"
              label={t("purchasing.conditions.supplierReference")}
              error={errors.supplier_reference?.message}
            >
              <Input id="condition-reference" {...register("supplier_reference")} />
            </Field>
            <Field
              id="condition-price"
              label={t("purchasing.conditions.unitPrice")}
              error={errors.unit_price?.message}
            >
              <Input id="condition-price" inputMode="decimal" {...register("unit_price")} />
            </Field>
            <Field
              id="condition-currency"
              label={t("purchasing.conditions.currency")}
              hint={t("purchasing.conditions.currencyHint")}
              error={errors.currency?.message}
            >
              <Input id="condition-currency" maxLength={3} {...register("currency")} />
            </Field>
            <Field
              id="condition-lead-time"
              label={t("purchasing.conditions.leadTime")}
              hint={t("purchasing.conditions.leadTimeHint")}
              error={errors.lead_time_days?.message}
            >
              <Input id="condition-lead-time" inputMode="numeric" {...register("lead_time_days")} />
            </Field>
            <Field
              id="condition-pack"
              label={t("purchasing.conditions.pack")}
              error={errors.pack_quantity?.message}
            >
              <Input id="condition-pack" inputMode="decimal" {...register("pack_quantity")} />
            </Field>
            <Field
              id="condition-min"
              label={t("purchasing.conditions.minOrder")}
              error={errors.min_order_qty?.message}
            >
              <Input id="condition-min" inputMode="decimal" {...register("min_order_qty")} />
            </Field>
            <Field id="condition-valid" label={t("purchasing.conditions.validUntil")}>
              <Input id="condition-valid" type="date" {...register("price_valid_until")} />
            </Field>
            <Field
              id="condition-rank"
              label={t("purchasing.conditions.rank")}
              hint={t("purchasing.conditions.rankHint")}
              error={errors.preference_rank?.message}
            >
              <Input id="condition-rank" inputMode="numeric" {...register("preference_rank")} />
            </Field>
            <label className="flex items-center gap-2 self-end pb-2 text-sm">
              <input type="checkbox" {...register("is_active")} />
              {t("purchasing.conditions.active")}
            </label>
          </div>
          {formError && (
            <p role="alert" className="text-sm text-destructive">
              {formError}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={isSubmitting}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
