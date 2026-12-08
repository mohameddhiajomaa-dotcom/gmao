import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { DataTable } from "@/components/data-table/DataTable";
import { ExportMenu } from "@/components/ExportMenu";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { isApiError } from "@/lib/api/errors";
import { useOrgPermission } from "@/lib/auth/permissions";
import { useUserAction, useUsers, type User, type UserAction } from "./api";
import { UserFormDialog } from "./UserFormDialog";

export function UsersPage() {
  const { t } = useTranslation();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [dialog, setDialog] = useState<{ open: boolean; userId?: string }>({ open: false });
  const [toDeactivate, setToDeactivate] = useState<User | null>(null);
  const { data, isPending } = useUsers({ page, search });
  const userAction = useUserAction();
  // Les comptes sont communs à l'organisation : les modifier exige un rôle sur tous les sites.
  const canCreate = useOrgPermission("core.add_user");
  const canEdit = useOrgPermission("core.change_user");
  const canEditAccess = useOrgPermission("core.add_sitemembership");
  // La fiche ouverte suit la liste : ses accès se mettent à jour après chaque attribution.
  const editedUser = data?.results.find((user) => user.id === dialog.userId);

  async function run(user: User, action: UserAction, successKey: string) {
    try {
      await userAction.mutateAsync({ id: user.id, action });
      toast.success(t(successKey, { name: user.full_name }));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  const columns: ColumnDef<User>[] = [
    { accessorKey: "full_name", header: t("users.name") },
    { accessorKey: "email", header: t("users.email") },
    {
      id: "roles",
      header: t("users.roles"),
      cell: ({ row }) => (
        <div className="flex flex-wrap gap-1">
          {row.original.memberships.map((membership) => (
            <Badge key={membership.id} variant="outline">
              {membership.role.name} ({membership.site?.code ?? t("users.allSites")})
            </Badge>
          ))}
        </div>
      ),
    },
    {
      accessorKey: "is_active",
      header: t("users.status"),
      cell: (info) => (
        <Badge variant={info.getValue<boolean>() ? "default" : "secondary"}>
          {info.getValue<boolean>() ? t("users.active") : t("users.inactive")}
        </Badge>
      ),
    },
    {
      id: "actions",
      header: "",
      cell: ({ row }) =>
        canEdit && (
          <div className="flex justify-end gap-2">
            <Button
              size="sm"
              variant="outline"
              onClick={() => setDialog({ open: true, userId: row.original.id })}
            >
              {t("common.edit")}
            </Button>
            {row.original.is_active ? (
              <Button size="sm" variant="ghost" onClick={() => setToDeactivate(row.original)}>
                {t("users.deactivate")}
              </Button>
            ) : (
              <Button
                size="sm"
                variant="ghost"
                onClick={() => void run(row.original, "reactivate", "users.reactivated")}
              >
                {t("users.reactivate")}
              </Button>
            )}
            <Button
              size="sm"
              variant="ghost"
              onClick={() => void run(row.original, "send-password-reset", "users.resetSent")}
            >
              {t("users.sendReset")}
            </Button>
          </div>
        ),
    },
  ];

  return (
    <div className="grid gap-4">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("users.title")}</h1>
        <div className="flex gap-2">
          <ExportMenu path="/api/v1/users/export/" name="users" params={{ search }} />
          {canCreate && <Button onClick={() => setDialog({ open: true })}>{t("users.new")}</Button>}
        </div>
      </div>
      <Input
        type="search"
        aria-label={t("common.search")}
        placeholder={`${t("common.search")}…`}
        value={search}
        onChange={(event) => {
          setSearch(event.target.value);
          setPage(1);
        }}
        className="max-w-sm"
      />
      <DataTable
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("users.empty")}
        pagination={{
          page,
          count: data?.count ?? 0,
          hasNext: Boolean(data?.next),
          hasPrevious: Boolean(data?.previous),
          onPageChange: setPage,
        }}
      />
      <UserFormDialog
        open={dialog.open}
        user={editedUser}
        canEditAccess={canEditAccess}
        onOpenChange={(open) => setDialog((current) => ({ ...current, open }))}
      />
      <ConfirmDialog
        open={toDeactivate !== null}
        onOpenChange={(open) => !open && setToDeactivate(null)}
        title={t("users.deactivateTitle", { name: toDeactivate?.full_name ?? "" })}
        description={t("users.deactivateDescription")}
        confirmLabel={t("users.deactivate")}
        destructive
        onConfirm={() =>
          toDeactivate ? run(toDeactivate, "deactivate", "users.deactivated") : undefined
        }
      />
    </div>
  );
}
