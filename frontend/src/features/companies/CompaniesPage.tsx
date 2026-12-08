import { Link } from "@tanstack/react-router";
import type { ColumnDef } from "@tanstack/react-table";
import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";
import { DataTable } from "@/components/data-table/DataTable";
import { ExportMenu } from "@/components/ExportMenu";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { companyStatusEnumValues, companyTypeEnumValues } from "@/lib/api/schema";
import { useOrgPermission } from "@/lib/auth/permissions";
import { countryName } from "@/lib/geo";
import { useCompanies, type Company, type CompanyStatus, type CompanyType } from "./api";
import { CompanyCreateDialog } from "./CompanyCreateDialog";
import { SavedViewMenu } from "@/features/saved-views/SavedViewMenu";
import { CompanyStatusBadge } from "./labels";

export function CompaniesPage() {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<CompanyStatus | "">("");
  const [type, setType] = useState<CompanyType | "">("");
  const [creating, setCreating] = useState(false);
  const { data, isPending } = useCompanies({
    page,
    search,
    status: status || undefined,
    type: type || undefined,
  });
  const canCreate = useOrgPermission("core.add_company");
  // Filtres courants (sans les valeurs vides), enregistrables en vue.
  const current = Object.fromEntries(
    Object.entries({ status, type, search }).filter(([, value]) => value),
  );
  const applyView = useCallback((filters: Record<string, unknown>) => {
    setStatus((filters.status as CompanyStatus) ?? "");
    setType((filters.type as CompanyType) ?? "");
    setSearch((filters.search as string) ?? "");
    setPage(1);
  }, []);

  const columns: ColumnDef<Company>[] = [
    {
      accessorKey: "code",
      header: t("companies.code"),
      cell: (info) => <span className="font-mono">{info.getValue<string>()}</span>,
    },
    {
      accessorKey: "name",
      header: t("companies.name"),
      cell: ({ row }) => (
        <Link
          to="/companies/$companyId"
          params={{ companyId: row.original.id }}
          className="font-medium underline-offset-4 hover:underline"
        >
          {row.original.name}
        </Link>
      ),
    },
    {
      accessorKey: "types",
      header: t("companies.typesLabel"),
      cell: ({ row }) => (
        <div className="flex flex-wrap gap-1">
          {row.original.types.map((value) => (
            <Badge key={value} variant="outline">
              {t(`companies.types.${value}`)}
            </Badge>
          ))}
        </div>
      ),
    },
    {
      accessorKey: "country",
      header: t("companies.country"),
      cell: (info) => countryName(info.getValue<string>(), language),
    },
    {
      accessorKey: "status",
      header: t("companies.status"),
      cell: (info) => <CompanyStatusBadge status={info.getValue<CompanyStatus>()} />,
    },
    {
      accessorKey: "total_lead_time_days",
      header: t("companies.totalLeadTime"),
      cell: (info) => t("companies.days", { count: info.getValue<number>() }),
    },
  ];

  return (
    <div className="grid gap-4">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("companies.title")}</h1>
        <div className="flex gap-2">
          <ExportMenu
            path="/api/v1/companies/export/"
            name="companies"
            params={{ status: status || undefined, types: type || undefined, search }}
          />
          {canCreate && <Button onClick={() => setCreating(true)}>{t("companies.new")}</Button>}
        </div>
      </div>
      <SavedViewMenu resource="companies" current={current} onApply={applyView} />
      <div className="grid max-w-3xl grid-cols-3 items-end gap-4">
        <Input
          type="search"
          aria-label={t("common.search")}
          placeholder={`${t("common.search")}…`}
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
            setPage(1);
          }}
        />
        <Field id="companies-status" label={t("companies.status")}>
          <NativeSelect
            id="companies-status"
            className="w-full"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value as CompanyStatus | "");
              setPage(1);
            }}
          >
            <NativeSelectOption value="">{t("companies.allStatuses")}</NativeSelectOption>
            {companyStatusEnumValues.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`companies.statuses.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field id="companies-type" label={t("companies.type")}>
          <NativeSelect
            id="companies-type"
            className="w-full"
            value={type}
            onChange={(event) => {
              setType(event.target.value as CompanyType | "");
              setPage(1);
            }}
          >
            <NativeSelectOption value="">{t("companies.allTypes")}</NativeSelectOption>
            {companyTypeEnumValues.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`companies.types.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
      </div>
      <DataTable
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("companies.empty")}
        pagination={{
          page,
          count: data?.count ?? 0,
          hasNext: Boolean(data?.next),
          hasPrevious: Boolean(data?.previous),
          onPageChange: setPage,
        }}
      />
      <CompanyCreateDialog open={creating} onOpenChange={setCreating} />
    </div>
  );
}
