import { Link, useNavigate } from "@tanstack/react-router";
import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { DataTable } from "@/components/data-table/DataTable";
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
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useCompanyOptions } from "@/features/companies/api";
import { formatAmount } from "@/features/kpis/format";
import { purchaseOrderStatusEnumValues } from "@/lib/api/schema";
import { hasPerm, usePermission } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import {
  useCreateOrder,
  usePurchaseOrders,
  usePurchaseRequests,
  useSupplierItems,
  type PurchaseOrder,
  type PurchaseOrderStatus,
} from "./api";
import { OrderStatusBadge } from "./labels";
import { errorMessage } from "./messages";

/** Bons de commande : liste filtrable ; « Créer le BC » depuis les lignes de DA approuvées. */
export function PurchaseOrdersPage() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const canCreate = (me?.sites ?? []).some((site) =>
    hasPerm(me, "purchasing.add_purchaseorder", site.id),
  );
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState<PurchaseOrderStatus | "">("");
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const { data, isPending } = usePurchaseOrders({ page, status, search });

  const columns: ColumnDef<PurchaseOrder>[] = [
    {
      accessorKey: "code",
      header: t("purchasing.orders.code"),
      cell: ({ row }) => (
        <Link
          to="/purchasing/orders/$orderId"
          params={{ orderId: row.original.id }}
          className="font-mono underline-offset-4 hover:underline"
        >
          {row.original.code}
        </Link>
      ),
    },
    { accessorKey: "supplier_name", header: t("purchasing.orders.supplier") },
    { accessorKey: "site_code", header: t("purchasing.orders.site") },
    {
      accessorKey: "status",
      header: t("purchasing.orders.status"),
      cell: ({ row }) => <OrderStatusBadge status={row.original.status} />,
    },
    {
      accessorKey: "ordered_on",
      header: t("purchasing.orders.orderedOn"),
      cell: ({ row }) => row.original.ordered_on ?? "—",
    },
    {
      accessorKey: "total_excl_tax",
      header: t("purchasing.orders.totalExclTax"),
      cell: ({ row }) =>
        `${formatAmount(row.original.total_excl_tax, language)} ${row.original.currency}`,
    },
    { accessorKey: "buyer_name", header: t("purchasing.orders.buyer") },
  ];

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-1">
          <h1 className="text-2xl font-semibold">{t("purchasing.orders.title")}</h1>
          <p className="text-sm text-muted-foreground">{t("purchasing.orders.subtitle")}</p>
        </div>
        {canCreate && (
          <Button onClick={() => setCreating(true)}>{t("purchasing.orders.create")}</Button>
        )}
      </div>
      <div className="flex flex-wrap items-end gap-4">
        <div className="grid gap-1">
          <Label htmlFor="orders-status">{t("purchasing.orders.status")}</Label>
          <NativeSelect
            id="orders-status"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value as PurchaseOrderStatus | "");
              setPage(1);
            }}
          >
            <NativeSelectOption value="">{t("purchasing.orders.allStatuses")}</NativeSelectOption>
            {purchaseOrderStatusEnumValues.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`purchasing.orders.statuses.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        <div className="grid gap-1">
          <Label htmlFor="orders-search">{t("common.search")}</Label>
          <Input
            id="orders-search"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
          />
        </div>
      </div>
      <DataTable
        label={t("purchasing.orders.title")}
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("purchasing.orders.empty")}
        pagination={
          data
            ? {
                page,
                count: data.count,
                hasNext: Boolean(data.next),
                hasPrevious: Boolean(data.previous),
                onPageChange: setPage,
              }
            : undefined
        }
      />
      {creating && (
        <CreateOrderDialog
          onOpenChange={setCreating}
          onCreated={(order) =>
            void navigate({ to: "/purchasing/orders/$orderId", params: { orderId: order.id } })
          }
        />
      )}
    </div>
  );
}

/** Lignes de DA approuvées pas encore commandées ; on en coche, on choisit le fournisseur. */
function CreateOrderDialog({
  onOpenChange,
  onCreated,
}: {
  onOpenChange: (open: boolean) => void;
  onCreated: (order: PurchaseOrder) => void;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const create = useCreateOrder();
  const { data: requests } = usePurchaseRequests({ status: "APPROVED", pageSize: 100 });
  const { data: companies = [] } = useCompanyOptions();
  const [selected, setSelected] = useState<string[]>([]);
  const [chosenSupplier, setChosenSupplier] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();
  const canRequestPrices = usePermission("purchasing.add_rfq");
  const lines = (requests?.results ?? []).flatMap((request) =>
    request.lines.filter((line) => !line.ordered).map((line) => ({ ...line, request })),
  );
  const firstItem =
    lines.find((line) => selected.includes(line.id) && line.item)?.item ?? undefined;
  const { data: conditions = [] } = useSupplierItems({ item: firstItem });
  const proposed = firstItem ? (conditions.find((row) => row.is_main)?.supplier ?? "") : "";
  const supplier = chosenSupplier ?? proposed;

  function toggle(id: string, checked: boolean) {
    setSelected((ids) => (checked ? [...ids, id] : ids.filter((value) => value !== id)));
  }

  async function submit() {
    setError(null);
    if (selected.length === 0 || !supplier) {
      setError(t("validation.required"));
      return;
    }
    try {
      const order = await create.mutateAsync({ line_ids: selected, supplier });
      toast.success(t("purchasing.orders.saved"));
      onOpenChange(false);
      onCreated(order);
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>{t("purchasing.orders.createTitle")}</DialogTitle>
        </DialogHeader>
        <p className="text-sm text-muted-foreground">{t("purchasing.orders.createHint")}</p>
        {lines.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("purchasing.orders.noApprovedLines")}</p>
        ) : (
          <ul className="grid gap-1 text-sm">
            {lines.map((line) => {
              const label = `${line.request.code} · ${
                line.item_code ? `${line.item_code} ${line.item_name}` : line.description
              }`;
              return (
                <li key={line.id}>
                  <label
                    className={`flex flex-wrap items-center gap-2 ${line.open_rfq ? "text-muted-foreground" : ""}`}
                  >
                    <input
                      type="checkbox"
                      aria-label={label}
                      disabled={Boolean(line.open_rfq)}
                      checked={selected.includes(line.id)}
                      onChange={(event) => toggle(line.id, event.target.checked)}
                    />
                    <span>{label}</span>
                    {line.open_rfq_code && (
                      <span className="text-xs text-sky-700">
                        {t("purchasing.orders.lineInRfq", { code: line.open_rfq_code })}
                      </span>
                    )}
                    <span className="text-muted-foreground tabular-nums">
                      · {formatAmount(line.quantity, language)} {line.unit_code ?? ""} ·{" "}
                      {line.request.site_code}
                      {line.warehouse_code ? ` · ${line.warehouse_code}` : ""}
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        )}
        <Field
          id="order-supplier"
          label={t("purchasing.orders.supplier")}
          hint={proposed ? t("purchasing.orders.mainSupplierHint") : undefined}
        >
          <NativeSelect
            id="order-supplier"
            className="w-full"
            value={supplier}
            onChange={(event) => setChosenSupplier(event.target.value)}
          >
            <NativeSelectOption value="">—</NativeSelectOption>
            {companies.map((company) => (
              <NativeSelectOption key={company.id} value={company.id}>
                {company.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            {t("common.cancel")}
          </Button>
          {canRequestPrices && (
            <Button
              type="button"
              variant="outline"
              disabled={selected.length === 0}
              onClick={() =>
                void navigate({
                  to: "/purchasing/rfqs",
                  search: { new: "1", lines: selected.join(",") },
                })
              }
            >
              {t("purchasing.orders.requestPrices")}
            </Button>
          )}
          <Button disabled={create.isPending} onClick={() => void submit()}>
            {t("purchasing.orders.createSubmit")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
