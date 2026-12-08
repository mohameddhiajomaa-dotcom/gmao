import { Link, useNavigate } from "@tanstack/react-router";
import type { ColumnDef } from "@tanstack/react-table";
import { Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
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
import { Textarea } from "@/components/ui/textarea";
import { formatTimestamp } from "@/features/audit/format";
import { ItemPicker, type ItemOption } from "@/features/items/ItemPicker";
import { formatAmount } from "@/features/kpis/format";
import { useWarehouses } from "@/features/stock/api";
import { purchaseRequestStatusEnumValues, requestPriorityEnumValues } from "@/lib/api/schema";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import {
  usePurchaseRequests,
  useSavePurchaseRequest,
  type PurchaseRequest,
  type PurchaseRequestStatus,
} from "./api";
import { RequestStatusBadge } from "./labels";
import { errorMessage } from "./messages";

/** Demandes d'achat : liste filtrable, « À approuver par moi », nouvelle demande. */
export function PurchaseRequestsPage() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const canAdd = (me?.sites ?? []).some((site) =>
    hasPerm(me, "purchasing.add_purchaserequest", site.id),
  );
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState<PurchaseRequestStatus | "">("");
  const [toApprove, setToApprove] = useState(false);
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const { data, isPending } = usePurchaseRequests({ page, status, toApprove, search });

  const columns: ColumnDef<PurchaseRequest>[] = [
    {
      accessorKey: "code",
      header: t("purchasing.requests.code"),
      cell: ({ row }) => (
        <Link
          to="/purchasing/requests/$requestId"
          params={{ requestId: row.original.id }}
          className="font-mono underline-offset-4 hover:underline"
        >
          {row.original.code}
        </Link>
      ),
    },
    { accessorKey: "site_code", header: t("purchasing.requests.site") },
    {
      accessorKey: "origin",
      header: t("purchasing.requests.origin"),
      cell: ({ row }) => (
        <span>
          {t(`purchasing.requests.origins.${row.original.origin}`)}
          {row.original.work_order_code ? ` · ${row.original.work_order_code}` : ""}
        </span>
      ),
    },
    {
      accessorKey: "status",
      header: t("purchasing.requests.status"),
      cell: ({ row }) => <RequestStatusBadge status={row.original.status} />,
    },
    {
      accessorKey: "priority",
      header: t("purchasing.requests.priority"),
      cell: ({ row }) => t(`purchasing.requests.priorities.${row.original.priority ?? "NORMAL"}`),
    },
    { accessorKey: "requested_by_name", header: t("purchasing.requests.requestedBy") },
    {
      accessorKey: "estimated_total",
      header: t("purchasing.requests.total"),
      cell: ({ row }) => formatAmount(row.original.estimated_total, language),
    },
    {
      accessorKey: "created_at",
      header: t("purchasing.requests.createdAt"),
      cell: ({ row }) => formatTimestamp(row.original.created_at, language, timeZone),
    },
  ];

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-1">
          <h1 className="text-2xl font-semibold">{t("purchasing.requests.title")}</h1>
          <p className="text-sm text-muted-foreground">{t("purchasing.requests.subtitle")}</p>
        </div>
        {canAdd && (
          <Button onClick={() => setCreating(true)}>{t("purchasing.requests.add")}</Button>
        )}
      </div>
      <div className="flex flex-wrap items-end gap-4">
        <div className="grid gap-1">
          <Label htmlFor="requests-status">{t("purchasing.requests.status")}</Label>
          <NativeSelect
            id="requests-status"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value as PurchaseRequestStatus | "");
              setPage(1);
            }}
          >
            <NativeSelectOption value="">{t("purchasing.requests.allStatuses")}</NativeSelectOption>
            {purchaseRequestStatusEnumValues.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`purchasing.requests.statuses.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        <div className="grid gap-1">
          <Label htmlFor="requests-search">{t("common.search")}</Label>
          <Input
            id="requests-search"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
          />
        </div>
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input
            type="checkbox"
            checked={toApprove}
            onChange={(event) => {
              setToApprove(event.target.checked);
              setPage(1);
            }}
          />
          {t("purchasing.requests.toApprove")}
        </label>
      </div>
      <DataTable
        label={t("purchasing.requests.title")}
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("purchasing.requests.empty")}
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
        <RequestFormDialog
          onOpenChange={setCreating}
          onSaved={(saved) =>
            void navigate({
              to: "/purchasing/requests/$requestId",
              params: { requestId: saved.id },
            })
          }
        />
      )}
    </div>
  );
}

type LineDraft = {
  key: number;
  item: ItemOption | null;
  description: string;
  quantity: string;
  /** Prix déjà connu d'une ligne existante (conservé) ; le demandeur ne le saisit plus (bloc 5.2). */
  price: string;
  warehouse: string;
};

const decimal = (value: string) => value.trim().replace(",", ".");
let nextKey = 1;
const emptyLine = (): LineDraft => ({
  key: nextKey++,
  item: null,
  description: "",
  quantity: "",
  price: "",
  warehouse: "",
});

/** Nouvelle demande, ou modification d'un brouillon : en-tête et lignes. */
export function RequestFormDialog({
  request,
  onOpenChange,
  onSaved,
}: {
  request?: PurchaseRequest;
  onOpenChange: (open: boolean) => void;
  onSaved?: (request: PurchaseRequest) => void;
}) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const save = useSavePurchaseRequest();
  const sites = (me?.sites ?? []).filter((site) =>
    hasPerm(me, "purchasing.add_purchaserequest", site.id),
  );
  const [site, setSite] = useState(request?.site ?? sites[0]?.id ?? "");
  const [priority, setPriority] = useState(request?.priority ?? "NORMAL");
  const [neededBy, setNeededBy] = useState(request?.needed_by ?? "");
  const [justification, setJustification] = useState(request?.justification ?? "");
  const [lines, setLines] = useState<LineDraft[]>(
    request
      ? request.lines.map((line) => ({
          key: nextKey++,
          item: line.item
            ? { id: line.item, code: line.item_code ?? "", name: line.item_name ?? "" }
            : null,
          description: line.description ?? "",
          quantity: String(Number(line.quantity)),
          price: line.estimated_unit_price ? String(Number(line.estimated_unit_price)) : "",
          warehouse: line.warehouse ?? "",
        }))
      : [emptyLine()],
  );
  const { data: warehouses = [] } = useWarehouses(site || null);
  const [error, setError] = useState<string | null>(null);

  const change = (key: number, patch: Partial<LineDraft>) =>
    setLines((rows) => rows.map((row) => (row.key === key ? { ...row, ...patch } : row)));

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    const filled = lines.filter((line) => line.item || line.description.trim());
    if (filled.length === 0 || filled.some((line) => !line.quantity.trim())) {
      setError(t("validation.required"));
      return;
    }
    const body = {
      site,
      priority,
      needed_by: neededBy || null,
      justification,
      lines: filled.map((line) => ({
        item: line.item?.id ?? null,
        description: line.item ? "" : line.description.trim(),
        quantity: decimal(line.quantity),
        estimated_unit_price: line.price.trim() ? decimal(line.price) : null,
        warehouse: line.warehouse || null,
      })),
    };
    try {
      const saved = await save.mutateAsync({ id: request?.id, body });
      toast.success(t("purchasing.requests.saved"));
      onOpenChange(false);
      onSaved?.(saved);
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>
            {request
              ? t("purchasing.requests.editTitle", { code: request.code })
              : t("purchasing.requests.add")}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <div className="grid gap-4 sm:grid-cols-3">
            <Field id="request-site" label={t("purchasing.requests.site")}>
              <NativeSelect
                id="request-site"
                className="w-full"
                value={site}
                disabled={Boolean(request)}
                onChange={(event) => setSite(event.target.value)}
              >
                {(request ? (me?.sites ?? []) : sites).map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {row.code} · {row.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="request-priority" label={t("purchasing.requests.priority")}>
              <NativeSelect
                id="request-priority"
                className="w-full"
                value={priority}
                onChange={(event) => setPriority(event.target.value as typeof priority)}
              >
                {requestPriorityEnumValues.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`purchasing.requests.priorities.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="request-needed" label={t("purchasing.requests.neededBy")}>
              <Input
                id="request-needed"
                type="date"
                value={neededBy}
                onChange={(event) => setNeededBy(event.target.value)}
              />
            </Field>
          </div>
          <Field id="request-justification" label={t("purchasing.requests.justification")}>
            <Textarea
              id="request-justification"
              rows={2}
              value={justification}
              onChange={(event) => setJustification(event.target.value)}
            />
          </Field>
          <fieldset className="grid gap-3">
            <legend className="font-medium">{t("purchasing.requests.lines")}</legend>
            <p className="text-xs text-muted-foreground">{t("purchasing.requests.lineHint")}</p>
            {lines.map((line, index) => {
              const n = index + 1;
              return (
                <div
                  key={line.key}
                  className="grid items-end gap-2 rounded-md border p-2 sm:grid-cols-[2fr_2fr_1fr_1fr_auto]"
                >
                  <ItemPicker
                    id={`line-item-${line.key}`}
                    label={t("purchasing.requests.lineItem", { n })}
                    value={line.item}
                    onChange={(item) => change(line.key, { item })}
                  />
                  <Field
                    id={`line-description-${line.key}`}
                    label={t("purchasing.requests.lineDescription", { n })}
                  >
                    <Input
                      id={`line-description-${line.key}`}
                      value={line.description}
                      disabled={Boolean(line.item)}
                      onChange={(event) => change(line.key, { description: event.target.value })}
                    />
                  </Field>
                  <Field
                    id={`line-quantity-${line.key}`}
                    label={t("purchasing.requests.lineQuantity", { n })}
                  >
                    <Input
                      id={`line-quantity-${line.key}`}
                      inputMode="decimal"
                      value={line.quantity}
                      onChange={(event) => change(line.key, { quantity: event.target.value })}
                    />
                  </Field>
                  <Field
                    id={`line-warehouse-${line.key}`}
                    label={t("purchasing.requests.lineWarehouse", { n })}
                  >
                    <NativeSelect
                      id={`line-warehouse-${line.key}`}
                      className="w-full"
                      value={line.warehouse}
                      onChange={(event) => change(line.key, { warehouse: event.target.value })}
                    >
                      <NativeSelectOption value="">—</NativeSelectOption>
                      {warehouses.map((row) => (
                        <NativeSelectOption key={row.id} value={row.id}>
                          {row.code}
                        </NativeSelectOption>
                      ))}
                    </NativeSelect>
                  </Field>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    disabled={lines.length === 1}
                    aria-label={t("purchasing.requests.removeLine", { n })}
                    onClick={() => setLines((rows) => rows.filter((row) => row.key !== line.key))}
                  >
                    <Trash2 className="size-4" aria-hidden />
                  </Button>
                </div>
              );
            })}
            <div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setLines((rows) => [...rows, emptyLine()])}
              >
                {t("purchasing.requests.addLine")}
              </Button>
            </div>
          </fieldset>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={save.isPending}>
              {request ? t("common.save") : t("purchasing.requests.create")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
