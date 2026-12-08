import { Pencil, Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { isApiError } from "@/lib/api/errors";
import { useOrgPermission } from "@/lib/auth/permissions";
import {
  useDeleteDepartment,
  useDeleteJobTitle,
  useDeleteTrade,
  useDepartments,
  useJobTitles,
  useTrades,
  type Department,
  type JobTitle,
  type Trade,
} from "./api";
import { CertificationTypesTab } from "@/features/certifications/CertificationTypesTab";
import { SkillsReferenceTab } from "@/features/skills/SkillsReferenceTab";
import { DepartmentDialog, JobTitleDialog, TradeDialog } from "./ReferenceDialogs";

/** Administration › Organisation du personnel : services, fonctions et métiers. */
export function PeopleSettingsPage() {
  const { t } = useTranslation();
  return (
    <div className="grid gap-4">
      <h1 className="text-2xl font-semibold">{t("peopleSettings.title")}</h1>
      <Tabs defaultValue="departments">
        <TabsList>
          <TabsTrigger value="departments">{t("peopleSettings.departments")}</TabsTrigger>
          <TabsTrigger value="job-titles">{t("peopleSettings.jobTitles")}</TabsTrigger>
          <TabsTrigger value="trades">{t("peopleSettings.trades")}</TabsTrigger>
          <TabsTrigger value="skills">{t("peopleSettings.skills")}</TabsTrigger>
          <TabsTrigger value="certifications">{t("peopleSettings.certifications")}</TabsTrigger>
        </TabsList>
        <TabsContent value="departments" className="pt-4">
          <DepartmentsTab />
        </TabsContent>
        <TabsContent value="job-titles" className="pt-4">
          <JobTitlesTab />
        </TabsContent>
        <TabsContent value="trades" className="pt-4">
          <TradesTab />
        </TabsContent>
        <TabsContent value="skills" className="pt-4">
          <SkillsReferenceTab />
        </TabsContent>
        <TabsContent value="certifications" className="pt-4">
          <CertificationTypesTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}

function useRemove(remove: (id: string) => Promise<unknown>) {
  const { t } = useTranslation();
  return async (id: string) => {
    try {
      await remove(id);
      toast.success(t("peopleSettings.deleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  };
}

function RowActions({
  label,
  canEdit,
  canDelete,
  onEdit,
  onDelete,
}: {
  label: string;
  canEdit: boolean;
  canDelete: boolean;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const { t } = useTranslation();
  return (
    <span className="flex gap-1">
      {canEdit && (
        <Button
          variant="ghost"
          size="icon"
          aria-label={t("peopleSettings.editLabel", { name: label })}
          onClick={onEdit}
        >
          <Pencil className="size-4" aria-hidden />
        </Button>
      )}
      {canDelete && (
        <Button
          variant="ghost"
          size="icon"
          aria-label={t("peopleSettings.deleteLabel", { name: label })}
          onClick={onDelete}
        >
          <Trash2 className="size-4" aria-hidden />
        </Button>
      )}
    </span>
  );
}

type Row = { item: Department; depth: number };

/** Services en arbre (service › sous-services), à partir de la liste à plat. */
function toRows(items: Department[]): Row[] {
  const rows: Row[] = [];
  const known = new Set(items.map((item) => item.id));
  const visit = (parent: string | null, depth: number) => {
    for (const item of items.filter((candidate) =>
      parent === null
        ? !candidate.parent || !known.has(candidate.parent)
        : candidate.parent === parent,
    )) {
      rows.push({ item, depth });
      visit(item.id, depth + 1);
    }
  };
  visit(null, 0);
  return rows;
}

function DepartmentsTab() {
  const { t } = useTranslation();
  const { data = [], isPending } = useDepartments();
  const canAdd = useOrgPermission("people.add_department");
  const canEdit = useOrgPermission("people.change_department");
  const canDelete = useOrgPermission("people.delete_department");
  const remove = useDeleteDepartment();
  const handleDelete = useRemove((id) => remove.mutateAsync(id));
  const [editing, setEditing] = useState<Department | "new" | null>(null);
  const [deleting, setDeleting] = useState<Department | null>(null);

  return (
    <section className="grid gap-3">
      {canAdd && (
        <div>
          <Button onClick={() => setEditing("new")}>{t("peopleSettings.newDepartment")}</Button>
        </div>
      )}
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : data.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("peopleSettings.empty")}</p>
      ) : (
        <ul className="grid max-w-3xl gap-1 text-sm">
          {toRows(data).map(({ item, depth }) => (
            <li
              key={item.id}
              className="flex items-center justify-between gap-3 rounded-md border px-3 py-2"
              style={{ marginLeft: `${depth * 1.5}rem` }}
            >
              <span className="grid">
                <span className="font-medium">{`${item.code} · ${item.name}`}</span>
                <span className="text-xs text-muted-foreground">
                  {[
                    item.site_code ?? t("peopleSettings.allSites"),
                    item.head_name,
                    t("peopleSettings.headcount", { count: item.employee_count }),
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </span>
              <RowActions
                label={item.name}
                canEdit={canEdit}
                canDelete={canDelete}
                onEdit={() => setEditing(item)}
                onDelete={() => setDeleting(item)}
              />
            </li>
          ))}
        </ul>
      )}
      {editing && (
        <DepartmentDialog
          department={editing === "new" ? undefined : editing}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t("peopleSettings.deleteTitle", { name: deleting?.name ?? "" })}
        description={t("peopleSettings.deleteDepartmentDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={() => (deleting ? handleDelete(deleting.id) : undefined)}
      />
    </section>
  );
}

function SimpleTable<T extends { id: string; code: string; name: string }>({
  rows,
  extra,
  extraHeader,
  canEdit,
  canDelete,
  onEdit,
  onDelete,
}: {
  rows: T[];
  extra?: (row: T) => string;
  extraHeader?: string;
  canEdit: boolean;
  canDelete: boolean;
  onEdit: (row: T) => void;
  onDelete: (row: T) => void;
}) {
  const { t } = useTranslation();
  return (
    <div className="max-w-3xl rounded-md border">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>{t("peopleSettings.code")}</TableHead>
            <TableHead>{t("peopleSettings.name")}</TableHead>
            {extra && <TableHead>{extraHeader}</TableHead>}
            {(canEdit || canDelete) && <TableHead className="w-24" />}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => (
            <TableRow key={row.id}>
              <TableCell className="font-mono">{row.code}</TableCell>
              <TableCell>{row.name}</TableCell>
              {extra && <TableCell>{extra(row)}</TableCell>}
              {(canEdit || canDelete) && (
                <TableCell>
                  <RowActions
                    label={row.name}
                    canEdit={canEdit}
                    canDelete={canDelete}
                    onEdit={() => onEdit(row)}
                    onDelete={() => onDelete(row)}
                  />
                </TableCell>
              )}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

function JobTitlesTab() {
  const { t } = useTranslation();
  const { data = [] } = useJobTitles();
  const canAdd = useOrgPermission("people.add_jobtitle");
  const canEdit = useOrgPermission("people.change_jobtitle");
  const canDelete = useOrgPermission("people.delete_jobtitle");
  const remove = useDeleteJobTitle();
  const handleDelete = useRemove((id) => remove.mutateAsync(id));
  const [editing, setEditing] = useState<JobTitle | "new" | null>(null);
  const [deleting, setDeleting] = useState<JobTitle | null>(null);
  return (
    <section className="grid gap-3">
      {canAdd && (
        <div>
          <Button onClick={() => setEditing("new")}>{t("peopleSettings.newJobTitle")}</Button>
        </div>
      )}
      <SimpleTable
        rows={data}
        extraHeader={t("peopleSettings.defaultCategory")}
        extra={(row) => t(`employees.categories.${row.default_category ?? "TECHNICIAN"}`)}
        canEdit={canEdit}
        canDelete={canDelete}
        onEdit={setEditing}
        onDelete={setDeleting}
      />
      {editing && (
        <JobTitleDialog
          jobTitle={editing === "new" ? undefined : editing}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t("peopleSettings.deleteTitle", { name: deleting?.name ?? "" })}
        description={t("peopleSettings.deleteUsedDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={() => (deleting ? handleDelete(deleting.id) : undefined)}
      />
    </section>
  );
}

function TradesTab() {
  const { t } = useTranslation();
  const { data = [] } = useTrades();
  const canAdd = useOrgPermission("people.add_trade");
  const canEdit = useOrgPermission("people.change_trade");
  const canDelete = useOrgPermission("people.delete_trade");
  const remove = useDeleteTrade();
  const handleDelete = useRemove((id) => remove.mutateAsync(id));
  const [editing, setEditing] = useState<Trade | "new" | null>(null);
  const [deleting, setDeleting] = useState<Trade | null>(null);
  return (
    <section className="grid gap-3">
      {canAdd && (
        <div>
          <Button onClick={() => setEditing("new")}>{t("peopleSettings.newTrade")}</Button>
        </div>
      )}
      <SimpleTable
        rows={data}
        canEdit={canEdit}
        canDelete={canDelete}
        onEdit={setEditing}
        onDelete={setDeleting}
      />
      {editing && (
        <TradeDialog
          trade={editing === "new" ? undefined : editing}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t("peopleSettings.deleteTitle", { name: deleting?.name ?? "" })}
        description={t("peopleSettings.deleteUsedDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={() => (deleting ? handleDelete(deleting.id) : undefined)}
      />
    </section>
  );
}
