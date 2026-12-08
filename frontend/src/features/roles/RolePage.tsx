import { Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { isApiError } from "@/lib/api/errors";
import { useOrgPermission } from "@/lib/auth/permissions";
import {
  useDeleteRole,
  useDuplicateRole,
  usePermissionCatalog,
  useRole,
  useSaveRolePermissions,
  type PermissionCatalog,
  type Role,
} from "./api";
import { PermissionMatrix } from "./PermissionMatrix";
import { RoleFormDialog } from "./RoleFormDialog";

export function RolePage({ roleId }: { roleId: string }) {
  const { t } = useTranslation();
  const { data: role } = useRole(roleId);
  const { data: catalog } = usePermissionCatalog();
  if (!role || !catalog) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  // `key` : la saisie repart des permissions enregistrées quand on change de rôle.
  return <RoleEditor key={role.id} role={role} catalog={catalog} />;
}

function RoleEditor({ role, catalog }: { role: Role; catalog: PermissionCatalog }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [selected, setSelected] = useState<string[]>(role.permissions ?? []);
  const [duplicating, setDuplicating] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const save = useSaveRolePermissions();
  const duplicate = useDuplicateRole();
  const remove = useDeleteRole();
  const canDuplicate = useOrgPermission("core.add_role");
  const canEdit = useOrgPermission("core.change_role") && !role.is_system;
  const canDelete = useOrgPermission("core.delete_role") && !role.is_system;

  function reportError(error: unknown) {
    toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
  }

  async function handleSave() {
    try {
      await save.mutateAsync({ id: role.id, permissions: selected });
      toast.success(t("roles.saved"));
    } catch (error) {
      reportError(error);
    }
  }

  async function handleDelete() {
    try {
      await remove.mutateAsync(role.id);
      toast.success(t("roles.deleted"));
      await navigate({ to: "/administration/roles" });
    } catch (error) {
      reportError(error);
    }
  }

  return (
    <div className="grid gap-4">
      <Link to="/administration/roles" className="text-sm text-muted-foreground hover:underline">
        ‹ {t("roles.title")}
      </Link>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <h1 className="text-2xl font-semibold">{role.name}</h1>
          <span className="font-mono text-sm text-muted-foreground">{role.code}</span>
          {role.is_system && <Badge variant="secondary">{t("roles.system")}</Badge>}
        </div>
        <div className="flex gap-2">
          {canDuplicate && (
            <Button variant="outline" onClick={() => setDuplicating(true)}>
              {t("roles.duplicate")}
            </Button>
          )}
          {canDelete && (
            <Button variant="ghost" onClick={() => setDeleting(true)}>
              {t("common.delete")}
            </Button>
          )}
          {canEdit && (
            <Button disabled={save.isPending} onClick={() => void handleSave()}>
              {t("common.save")}
            </Button>
          )}
        </div>
      </div>
      {role.is_system && <p className="text-sm text-muted-foreground">{t("roles.systemHint")}</p>}
      <PermissionMatrix
        catalog={catalog}
        value={selected}
        readOnly={!canEdit}
        onChange={setSelected}
      />
      <RoleFormDialog
        open={duplicating}
        onOpenChange={setDuplicating}
        title={t("roles.duplicateTitle")}
        submitLabel={t("roles.duplicate")}
        onSubmit={async (values) => {
          const copy = await duplicate.mutateAsync({ id: role.id, body: values });
          await navigate({ to: "/administration/roles/$roleId", params: { roleId: copy.id } });
        }}
      />
      <ConfirmDialog
        open={deleting}
        onOpenChange={setDeleting}
        title={t("roles.deleteTitle", { name: role.name })}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </div>
  );
}
