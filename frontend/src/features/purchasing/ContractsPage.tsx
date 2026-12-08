import { zodResolver } from "@hookform/resolvers/zod";
import type { ColumnDef } from "@tanstack/react-table";
import type { TFunction } from "i18next";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { z } from "zod";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { DataTable } from "@/components/data-table/DataTable";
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
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useSiteAssets } from "@/features/assets/api";
import { DocumentsPanel } from "@/features/attachments/DocumentsPanel";
import { useCompanyOptions } from "@/features/companies/api";
import { formatAmount } from "@/features/kpis/format";
import { applyFieldErrors, isApiError } from "@/lib/api/errors";
import { purchaseContractTypeEnumValues } from "@/lib/api/schema";
import { hasPerm, usePermission } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import {
  isExpiringSoon,
  useContracts,
  useDeleteContract,
  useSaveContract,
  type Contract,
  type ContractType,
} from "./api";

const EXPIRING_WINDOW = 60;

/** Contrats de maintenance, de sous-traitance et garanties (SPEC 11.3). */
export function ContractsPage() {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const canAdd = usePermission("purchasing.add_contract");
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [contractType, setContractType] = useState<ContractType | "">("");
  const [company, setCompany] = useState("");
  const [expiring, setExpiring] = useState(false);
  const [editing, setEditing] = useState<Contract | "new" | null>(null);
  const { data: companies = [] } = useCompanyOptions();
  const { data, isPending } = useContracts({
    page,
    search,
    contractType,
    company,
    expiringWithin: expiring ? EXPIRING_WINDOW : undefined,
  });

  const columns: ColumnDef<Contract>[] = [
    {
      accessorKey: "code",
      header: t("purchasing.contracts.code"),
      cell: ({ row }) => (
        <button
          type="button"
          className="font-mono underline-offset-4 hover:underline"
          onClick={() => setEditing(row.original)}
        >
          {row.original.code}
        </button>
      ),
    },
    { accessorKey: "title", header: t("purchasing.contracts.titleField") },
    {
      accessorKey: "contract_type",
      header: t("purchasing.contracts.type"),
      cell: ({ row }) => t(`purchasing.contracts.types.${row.original.contract_type}`),
    },
    { accessorKey: "company_name", header: t("purchasing.contracts.company") },
    { accessorKey: "site_code", header: t("purchasing.contracts.site") },
    {
      accessorKey: "ends_on",
      header: t("purchasing.contracts.endsOn"),
      cell: ({ row }) => <EndsOn contract={row.original} />,
    },
    {
      accessorKey: "amount",
      header: t("purchasing.contracts.amount"),
      cell: ({ row }) => formatAmount(row.original.amount ?? null, language),
    },
    {
      accessorKey: "asset_codes",
      header: t("purchasing.contracts.assets"),
      cell: ({ row }) => row.original.asset_codes.join(", ") || "—",
    },
  ];

  const reset = () => setPage(1);
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-1">
          <h1 className="text-2xl font-semibold">{t("purchasing.contracts.title")}</h1>
          <p className="text-sm text-muted-foreground">{t("purchasing.contracts.subtitle")}</p>
        </div>
        {canAdd && (
          <Button onClick={() => setEditing("new")}>{t("purchasing.contracts.add")}</Button>
        )}
      </div>
      <div className="flex flex-wrap items-end gap-4">
        <div className="grid gap-1">
          <Label htmlFor="contracts-type">{t("purchasing.contracts.type")}</Label>
          <NativeSelect
            id="contracts-type"
            value={contractType}
            onChange={(event) => {
              setContractType(event.target.value as ContractType | "");
              reset();
            }}
          >
            <NativeSelectOption value="">{t("purchasing.contracts.allTypes")}</NativeSelectOption>
            {purchaseContractTypeEnumValues.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`purchasing.contracts.types.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        <div className="grid gap-1">
          <Label htmlFor="contracts-company">{t("purchasing.contracts.company")}</Label>
          <NativeSelect
            id="contracts-company"
            value={company}
            onChange={(event) => {
              setCompany(event.target.value);
              reset();
            }}
          >
            <NativeSelectOption value="">
              {t("purchasing.contracts.allSuppliers")}
            </NativeSelectOption>
            {companies.map((row) => (
              <NativeSelectOption key={row.id} value={row.id}>
                {row.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        <div className="grid gap-1">
          <Label htmlFor="contracts-search">{t("common.search")}</Label>
          <Input
            id="contracts-search"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              reset();
            }}
          />
        </div>
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input
            type="checkbox"
            checked={expiring}
            onChange={(event) => {
              setExpiring(event.target.checked);
              reset();
            }}
          />
          {t("purchasing.contracts.expiringFilter")}
        </label>
      </div>
      <DataTable
        label={t("purchasing.contracts.title")}
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("purchasing.contracts.empty")}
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
      {editing && (
        <ContractDialog
          contract={editing === "new" ? undefined : editing}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
    </div>
  );
}

function EndsOn({ contract }: { contract: Contract }) {
  const { t } = useTranslation();
  return (
    <span className="flex flex-wrap items-center gap-2">
      {contract.ends_on}
      {contract.days_left < 0 ? (
        <Badge variant="outline">{t("purchasing.contracts.expired")}</Badge>
      ) : (
        isExpiringSoon(contract) && (
          <Badge variant="destructive">{t("purchasing.contracts.expiringSoon")}</Badge>
        )
      )}
    </span>
  );
}

function makeSchema(t: TFunction) {
  return z
    .object({
      site: z.string().min(1, t("validation.required")),
      company: z.string().min(1, t("validation.required")),
      code: z
        .string()
        .trim()
        .min(1, t("validation.required"))
        .max(50, t("validation.maxLength", { max: 50 })),
      contract_type: z.enum(purchaseContractTypeEnumValues as [ContractType, ...ContractType[]]),
      title: z.string().trim().min(1, t("validation.required")),
      starts_on: z.string().min(1, t("validation.required")),
      ends_on: z.string().min(1, t("validation.required")),
      amount: z
        .string()
        .trim()
        .refine(
          (value) => value === "" || /^\d+([.,]\d{1,3})?$/.test(value),
          t("validation.amount"),
        ),
      notice_days: z.string().regex(/^\d+$/, t("validation.integer")),
      assets: z.array(z.string()),
    })
    .refine(
      (values) => !values.starts_on || !values.ends_on || values.ends_on >= values.starts_on,
      {
        path: ["ends_on"],
        message: t("purchasing.contracts.endsOn"),
      },
    );
}

type FormValues = z.infer<ReturnType<typeof makeSchema>>;

function ContractDialog({
  contract,
  onOpenChange,
}: {
  contract?: Contract;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const save = useSaveContract();
  const remove = useDeleteContract();
  const { data: companies = [] } = useCompanyOptions();
  const writableSites = (me?.sites ?? []).filter((site) =>
    hasPerm(me, contract ? "purchasing.change_contract" : "purchasing.add_contract", site.id),
  );
  const readOnly =
    contract !== undefined && !hasPerm(me, "purchasing.change_contract", contract.site);
  const canDelete =
    contract !== undefined && hasPerm(me, "purchasing.delete_contract", contract.site);
  const [formError, setFormError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t)),
    defaultValues: {
      site: contract?.site ?? writableSites[0]?.id ?? "",
      company: contract?.company ?? "",
      code: contract?.code ?? "",
      contract_type: contract?.contract_type ?? "MAINTENANCE",
      title: contract?.title ?? "",
      starts_on: contract?.starts_on ?? "",
      ends_on: contract?.ends_on ?? "",
      amount: contract?.amount ?? "",
      notice_days: String(contract?.notice_days ?? 30),
      assets: contract?.assets ?? [],
    },
  });
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;
  const site = useWatch({ control: form.control, name: "site" });
  const { data: assets = [] } = useSiteAssets(site);
  const machines = assets.filter((asset) => asset.node_type === "MACHINE");

  async function onSubmit(values: FormValues) {
    setFormError(null);
    const body = {
      ...values,
      amount: values.amount === "" ? null : values.amount.replace(",", "."),
      notice_days: Number(values.notice_days),
    };
    try {
      await save.mutateAsync({ id: contract?.id, body });
      toast.success(t("purchasing.contracts.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  async function handleDelete() {
    if (!contract) return;
    try {
      await remove.mutateAsync(contract.id);
      toast.success(t("purchasing.contracts.deleted"));
      onOpenChange(false);
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>
            {contract
              ? t("purchasing.contracts.editTitle", { code: contract.code })
              : t("purchasing.contracts.add")}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <fieldset disabled={readOnly} className="grid gap-4 sm:grid-cols-2">
            <Field
              id="contract-site"
              label={t("purchasing.contracts.site")}
              error={errors.site?.message}
            >
              <NativeSelect id="contract-site" className="w-full" {...register("site")}>
                {(contract ? (me?.sites ?? []) : writableSites).map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {row.code} · {row.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field
              id="contract-company"
              label={t("purchasing.contracts.company")}
              error={errors.company?.message}
            >
              <NativeSelect id="contract-company" className="w-full" {...register("company")}>
                <NativeSelectOption value="">—</NativeSelectOption>
                {companies.map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {row.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field
              id="contract-code"
              label={t("purchasing.contracts.code")}
              error={errors.code?.message}
            >
              <Input id="contract-code" {...register("code")} />
            </Field>
            <Field
              id="contract-type"
              label={t("purchasing.contracts.type")}
              error={errors.contract_type?.message}
            >
              <NativeSelect id="contract-type" className="w-full" {...register("contract_type")}>
                {purchaseContractTypeEnumValues.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`purchasing.contracts.types.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <div className="sm:col-span-2">
              <Field
                id="contract-title"
                label={t("purchasing.contracts.titleField")}
                error={errors.title?.message}
              >
                <Input id="contract-title" {...register("title")} />
              </Field>
            </div>
            <Field
              id="contract-starts"
              label={t("purchasing.contracts.startsOn")}
              error={errors.starts_on?.message}
            >
              <Input id="contract-starts" type="date" {...register("starts_on")} />
            </Field>
            <Field
              id="contract-ends"
              label={t("purchasing.contracts.endsOn")}
              error={errors.ends_on?.message}
            >
              <Input id="contract-ends" type="date" {...register("ends_on")} />
            </Field>
            <Field
              id="contract-amount"
              label={t("purchasing.contracts.amount")}
              error={errors.amount?.message}
            >
              <Input id="contract-amount" inputMode="decimal" {...register("amount")} />
            </Field>
            <Field
              id="contract-notice"
              label={t("purchasing.contracts.noticeDays")}
              hint={t("purchasing.contracts.noticeHint")}
              error={errors.notice_days?.message}
            >
              <Input id="contract-notice" inputMode="numeric" {...register("notice_days")} />
            </Field>
            <div className="sm:col-span-2">
              <Field
                id="contract-assets"
                label={t("purchasing.contracts.assets")}
                hint={t("purchasing.contracts.assetsHint")}
                error={errors.assets?.message}
              >
                <select
                  id="contract-assets"
                  multiple
                  className="min-h-28 w-full rounded-md border bg-transparent p-2 text-sm"
                  {...register("assets")}
                >
                  {machines.map((asset) => (
                    <option key={asset.id} value={asset.id}>
                      {asset.code} · {asset.name}
                    </option>
                  ))}
                </select>
              </Field>
            </div>
          </fieldset>
          {formError && (
            <p role="alert" className="text-sm text-destructive">
              {formError}
            </p>
          )}
          <DialogFooter className="flex-wrap">
            {canDelete && (
              <Button type="button" variant="ghost" onClick={() => setDeleting(true)}>
                {t("common.delete")}
              </Button>
            )}
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.close")}
            </Button>
            {!readOnly && (
              <Button type="submit" disabled={isSubmitting}>
                {t("common.save")}
              </Button>
            )}
          </DialogFooter>
        </form>
        <section className="grid gap-2 border-t pt-4">
          <h2 className="font-medium">{t("purchasing.contracts.attachments")}</h2>
          {contract ? (
            <DocumentsPanel target={`purchasing.contract:${contract.id}`} canEdit={!readOnly} />
          ) : (
            <p className="text-sm text-muted-foreground">
              {t("purchasing.contracts.attachmentsAfterSave")}
            </p>
          )}
        </section>
        <ConfirmDialog
          open={deleting}
          onOpenChange={setDeleting}
          title={t("purchasing.contracts.deleteTitle", { code: contract?.code ?? "" })}
          description={t("purchasing.contracts.deleteDescription")}
          confirmLabel={t("common.delete")}
          destructive
          onConfirm={handleDelete}
        />
      </DialogContent>
    </Dialog>
  );
}

/** Contrats d'un tiers (onglet de sa fiche) ; la fiche s'ouvre comme depuis la liste. */
export function CompanyContractsTab({ companyId }: { companyId: string }) {
  const { t } = useTranslation();
  const { data, isPending } = useContracts({ company: companyId });
  const [open, setOpen] = useState<Contract | null>(null);
  const rows = data?.results ?? [];
  if (isPending) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  if (rows.length === 0)
    return <p className="text-sm text-muted-foreground">{t("purchasing.contracts.empty")}</p>;
  return (
    <>
      <ul className="grid gap-2 text-sm" aria-label={t("purchasing.contracts.title")}>
        {rows.map((row) => (
          <li key={row.id} className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              className="font-mono underline-offset-4 hover:underline"
              onClick={() => setOpen(row)}
            >
              {row.code}
            </button>
            · {row.title} · {t(`purchasing.contracts.types.${row.contract_type}`)} ·{" "}
            <EndsOn contract={row} />
          </li>
        ))}
      </ul>
      {open && <ContractDialog contract={open} onOpenChange={(value) => !value && setOpen(null)} />}
    </>
  );
}
