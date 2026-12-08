import { Link } from "@tanstack/react-router";
import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { DataTable } from "@/components/data-table/DataTable";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { machineTemplateStatusEnumValues } from "@/lib/api/schema";
import { useOrgPermission } from "@/lib/auth/permissions";
import { useTemplates, type MachineTemplate, type TemplateStatus } from "./api";
import { Composition, TemplateStatusBadge } from "./labels";
import { TemplateCreateDialog } from "./TemplateCreateDialog";

/** Modèles de machine (SPEC 2.2) : toutes les versions, filtrées par statut. */
export function TemplatesPage() {
  const { t } = useTranslation();
  const [status, setStatus] = useState<TemplateStatus | "">("");
  const [creating, setCreating] = useState(false);
  const { data, isPending } = useTemplates(status || undefined);
  const canCreate = useOrgPermission("assets.add_machinetemplate");

  const columns: ColumnDef<MachineTemplate>[] = [
    {
      accessorKey: "code",
      header: t("templates.code"),
      cell: (info) => <span className="font-mono">{info.getValue<string>()}</span>,
    },
    {
      accessorKey: "version",
      header: t("templates.version"),
      cell: (info) => `v${info.getValue<number>()}`,
    },
    {
      accessorKey: "name",
      header: t("templates.name"),
      cell: ({ row }) => (
        <Link
          to="/machine-templates/$templateId"
          params={{ templateId: row.original.id }}
          className="font-medium underline-offset-4 hover:underline"
        >
          {row.original.name}
        </Link>
      ),
    },
    {
      accessorKey: "status",
      header: t("templates.status"),
      cell: ({ row }) => <TemplateStatusBadge status={row.original.status} />,
    },
    { accessorKey: "asset_class_name", header: t("templates.family") },
    { accessorKey: "manufacturer_name", header: t("templates.manufacturer") },
    {
      id: "composition",
      header: t("templates.composition"),
      cell: ({ row }) => <Composition template={row.original} />,
    },
    { accessorKey: "machine_count", header: t("templates.machineCount") },
  ];

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("templates.title")}</h1>
        {canCreate && <Button onClick={() => setCreating(true)}>{t("templates.new")}</Button>}
      </div>
      <div className="max-w-xs">
        <Field id="templates-status" label={t("templates.status")}>
          <NativeSelect
            id="templates-status"
            className="w-full"
            value={status}
            onChange={(event) => setStatus(event.target.value as TemplateStatus | "")}
          >
            <NativeSelectOption value="">{t("templates.allStatuses")}</NativeSelectOption>
            {machineTemplateStatusEnumValues.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`templates.statuses.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
      </div>
      <DataTable
        columns={columns}
        data={data}
        isPending={isPending}
        emptyLabel={t("templates.empty")}
      />
      {creating && <TemplateCreateDialog onOpenChange={setCreating} />}
    </div>
  );
}
