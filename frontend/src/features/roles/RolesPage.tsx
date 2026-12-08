import { Link, useNavigate } from "@tanstack/react-router";
import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { DataTable } from "@/components/data-table/DataTable";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useOrgPermission } from "@/lib/auth/permissions";
import { useCreateRole, useRoles, type Role } from "./api";
import { RoleFormDialog } from "./RoleFormDialog";

export function RolesPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const { data, isPending } = useRoles(page);
  const createRole = useCreateRole();
  const canCreate = useOrgPermission("core.add_role");

  const columns: ColumnDef<Role>[] = [
    {
      accessorKey: "name",
      header: t("roles.name"),
      cell: ({ row }) => (
        <Link
          to="/administration/roles/$roleId"
          params={{ roleId: row.original.id }}
          className="font-medium underline-offset-4 hover:underline"
        >
          {row.original.name}
        </Link>
      ),
    },
    {
      accessorKey: "code",
      header: t("roles.code"),
      cell: (info) => <span className="font-mono">{info.getValue<string>()}</span>,
    },
    {
      accessorKey: "is_system",
      header: t("roles.kind"),
      cell: (info) => (
        <Badge variant={info.getValue<boolean>() ? "secondary" : "outline"}>
          {info.getValue<boolean>() ? t("roles.system") : t("roles.custom")}
        </Badge>
      ),
    },
    { accessorKey: "members_count", header: t("roles.members") },
  ];

  return (
    <div className="grid gap-4">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("roles.title")}</h1>
        {canCreate && <Button onClick={() => setCreating(true)}>{t("roles.new")}</Button>}
      </div>
      <DataTable
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("roles.empty")}
        pagination={{
          page,
          count: data?.count ?? 0,
          hasNext: Boolean(data?.next),
          hasPrevious: Boolean(data?.previous),
          onPageChange: setPage,
        }}
      />
      <RoleFormDialog
        open={creating}
        onOpenChange={setCreating}
        title={t("roles.createTitle")}
        submitLabel={t("common.create")}
        onSubmit={async (values) => {
          const role = await createRole.mutateAsync(values);
          await navigate({ to: "/administration/roles/$roleId", params: { roleId: role.id } });
        }}
      />
    </div>
  );
}
