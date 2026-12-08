import { Link } from "@tanstack/react-router";
import type { ColumnDef } from "@tanstack/react-table";
import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";
import { DataTable } from "@/components/data-table/DataTable";
import { ExportMenu } from "@/components/ExportMenu";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useDepartments, useJobTitles, useTrades } from "@/features/people-settings/api";
import { FilterBar } from "@/features/filters/FilterBar";
import { useListFilter, whereOf } from "@/features/filters/list-filter";
import type { ConditionTree } from "@/features/filters/types";
import { SavedViewMenu } from "@/features/saved-views/SavedViewMenu";
import { api } from "@/lib/api/client";
import { useTeams } from "@/features/teams/api";
import { contractTypeEnumValues } from "@/lib/api/schema";
import { usePermission } from "@/lib/auth/permissions";
import { useCurrentSite } from "@/lib/current-site";
import {
  listQuery,
  useEmployees,
  type ContractType,
  type Employee,
  type EmployeeListParams,
} from "./api";
import { EmployeeCreateDialog } from "./EmployeeCreateDialog";
import { EmployeeStatusBadge, ExternalChip } from "./labels";

type StatusFilter = "ACTIVE" | "INACTIVE" | "";

/** Personnel de maintenance, internes et intervenants externes (SPEC 9.1). */
export function EmployeesPage() {
  const { t } = useTranslation();
  const [site] = useCurrentSite();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [team, setTeam] = useState("");
  const [department, setDepartment] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [trade, setTrade] = useState("");
  const [contractType, setContractType] = useState<ContractType | "">("");
  const [status, setStatus] = useState<StatusFilter>("ACTIVE");
  const [external, setExternal] = useState<"" | "true" | "false">("");
  const [creating, setCreating] = useState(false);
  const filter = useListFilter("employees", site);
  const params: EmployeeListParams = {
    page,
    where: filter.where,
    search,
    site: site ?? undefined,
    team: team || undefined,
    department: department || undefined,
    jobTitle: jobTitle || undefined,
    trade: trade || undefined,
    contractType: contractType || undefined,
    status: status || undefined,
    external: external === "" ? undefined : external === "true",
  };
  const { data, isPending } = useEmployees(params);
  const { data: teams = [] } = useTeams(site);
  const { data: departments = [] } = useDepartments();
  const { data: jobTitles = [] } = useJobTitles();
  const { data: trades = [] } = useTrades();
  const canCreate = usePermission("people.add_employee");
  const current = Object.fromEntries(
    Object.entries({
      search,
      team,
      department,
      jobTitle,
      trade,
      contractType,
      status,
      external,
    }).filter(([, value]) => value),
  );
  const { fromView } = filter;
  const applyView = useCallback(
    (filters: Record<string, unknown>) => {
      fromView(filters);
      setSearch((filters.search as string) ?? "");
      setTeam((filters.team as string) ?? "");
      setDepartment((filters.department as string) ?? "");
      setJobTitle((filters.jobTitle as string) ?? "");
      setTrade((filters.trade as string) ?? "");
      setContractType((filters.contractType as ContractType) ?? "");
      setStatus((filters.status as StatusFilter) ?? "ACTIVE");
      setExternal((filters.external as "" | "true" | "false") ?? "");
      setPage(1);
    },
    [fromView],
  );
  const exportParams = Object.fromEntries(
    Object.entries(listQuery({ ...params, page: 1 }))
      .filter(([key]) => key !== "page")
      .map(([key, value]) => [key, value === undefined ? undefined : String(value)]),
  );
  const reset =
    <T,>(setter: (value: T) => void) =>
    (value: T) => {
      setter(value);
      setPage(1);
    };

  const columns: ColumnDef<Employee>[] = [
    {
      accessorKey: "employee_number",
      header: t("employees.number"),
      cell: (info) => <span className="font-mono">{info.getValue<string>()}</span>,
    },
    {
      accessorKey: "full_name",
      header: t("employees.name"),
      cell: ({ row }) => (
        <Link
          to="/employees/$employeeId"
          params={{ employeeId: row.original.id }}
          className="font-medium underline-offset-4 hover:underline"
        >
          {row.original.full_name}
        </Link>
      ),
    },
    { accessorKey: "job_title_name", header: t("employees.jobTitle") },
    { accessorKey: "team_name", header: t("employees.team") },
    {
      id: "contract",
      header: t("employees.contract"),
      cell: ({ row }) =>
        row.original.is_external ? (
          <ExternalChip employee={row.original} />
        ) : (
          t(`employees.contracts.${row.original.contract_type ?? "PERMANENT"}`)
        ),
    },
    { accessorKey: "site_code", header: t("employees.site") },
    {
      accessorKey: "status",
      header: t("employees.status"),
      cell: ({ row }) => (
        <EmployeeStatusBadge status={row.original.status} absent={row.original.is_absent} />
      ),
    },
  ];

  const select = (
    id: string,
    label: string,
    value: string,
    onChange: (value: string) => void,
    options: { value: string; label: string }[],
    allLabel: string,
  ) => (
    <Field id={id} label={label}>
      <NativeSelect
        id={id}
        className="w-full"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        <NativeSelectOption value="">{allLabel}</NativeSelectOption>
        {options.map((option) => (
          <NativeSelectOption key={option.value} value={option.value}>
            {option.label}
          </NativeSelectOption>
        ))}
      </NativeSelect>
    </Field>
  );

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("employees.title")}</h1>
        <div className="flex flex-wrap gap-2">
          <ExportMenu path="/api/v1/employees/export/" name="personnel" params={exportParams} />
          {canCreate && <Button onClick={() => setCreating(true)}>{t("employees.new")}</Button>}
        </div>
      </div>
      <SavedViewMenu
        resource="employees"
        current={filter.where ? { ...current, where: filter.tree } : current}
        onApply={applyView}
      />
      <FilterBar
        resource="employees"
        source={filter.source}
        tree={filter.tree}
        onChange={(tree) => {
          filter.setTree(tree);
          setPage(1);
        }}
        quickFields={["team", "trade"]}
        count={t("filters.results", { count: data?.count ?? 0 })}
        preview={async (tree: ConditionTree) => {
          const { data: rows } = await api.GET("/api/v1/employees/", {
            params: { query: listQuery({ ...params, page: 1, where: whereOf(tree) }) },
          });
          return rows?.count ?? 0;
        }}
        applyDefault={false}
      />
      <div className="grid max-w-6xl items-end gap-4 sm:grid-cols-4 lg:grid-cols-8">
        <Input
          type="search"
          aria-label={t("common.search")}
          placeholder={`${t("common.search")}…`}
          value={search}
          onChange={(event) => reset(setSearch)(event.target.value)}
        />
        {select(
          "employees-team",
          t("employees.team"),
          team,
          reset(setTeam),
          teams.map((row) => ({ value: row.id, label: row.name })),
          t("employees.all"),
        )}
        {select(
          "employees-department",
          t("employees.department"),
          department,
          reset(setDepartment),
          departments.map((row) => ({ value: row.id, label: row.name })),
          t("employees.all"),
        )}
        {select(
          "employees-job-title",
          t("employees.jobTitle"),
          jobTitle,
          reset(setJobTitle),
          jobTitles.map((row) => ({ value: row.id, label: row.name })),
          t("employees.all"),
        )}
        {select(
          "employees-trade",
          t("employees.trade"),
          trade,
          reset(setTrade),
          trades.map((row) => ({ value: row.id, label: row.name })),
          t("employees.all"),
        )}
        {select(
          "employees-contract",
          t("employees.contract"),
          contractType,
          (value) => reset(setContractType)(value as ContractType | ""),
          contractTypeEnumValues.map((value) => ({
            value,
            label: t(`employees.contracts.${value}`),
          })),
          t("employees.all"),
        )}
        {select(
          "employees-status",
          t("employees.status"),
          status,
          (value) => reset(setStatus)(value as StatusFilter),
          [
            { value: "ACTIVE", label: t("employees.statuses.ACTIVE") },
            { value: "INACTIVE", label: t("employees.statuses.INACTIVE") },
          ],
          t("employees.all"),
        )}
        {select(
          "employees-external",
          t("employees.internalExternal"),
          external,
          (value) => reset(setExternal)(value as "" | "true" | "false"),
          [
            { value: "false", label: t("employees.internals") },
            { value: "true", label: t("employees.externals") },
          ],
          t("employees.all"),
        )}
      </div>
      <DataTable
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("employees.empty")}
        pagination={
          data && {
            page,
            count: data.count,
            hasNext: Boolean(data.next),
            hasPrevious: Boolean(data.previous),
            onPageChange: setPage,
          }
        }
      />
      {creating && <EmployeeCreateDialog onOpenChange={setCreating} />}
    </div>
  );
}
