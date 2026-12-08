import { Link, useNavigate } from "@tanstack/react-router";
import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { TargetPhoto } from "@/features/assets/media";
import { CommentsPanel } from "@/features/attachments/CommentsPanel";
import { DocumentsPanel } from "@/features/attachments/DocumentsPanel";
import { HistoryList } from "@/features/audit/HistoryList";
import { isApiError } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import {
  useDeleteEmployee,
  useEmployee,
  useEmployeeStatus,
  useLinkUser,
  type Employee,
} from "./api";
import { EmployeeCalendarTab } from "@/features/calendars/EmployeeCalendarTab";
import { EmployeeSkillsTab } from "@/features/skills/EmployeeSkillsTab";
import { EmployeeCertificationsTab } from "@/features/certifications/EmployeeCertificationsTab";
import { EmployeeSafetyTab } from "@/features/safety/EmployeeSafetyTab";
import { IndividualIndicators } from "@/features/timesheets/Indicators";
import { EmployeeTrainings } from "@/features/trainings/EmployeeTrainings";
import { ExternalProfileTab } from "@/features/safety/ExternalProfileTab";
import { EmployeeIncidents } from "@/features/safety/incidents/EmployeeIncidents";
import { AccessLogTab } from "./AccessLogTab";
import { ActivityTab } from "./ActivityTab";
import { EmployeeForm } from "./EmployeeForm";
import { EmployeeStatusBadge, ExternalChip } from "./labels";
import { LinkUserDialog } from "./LinkUserDialog";
import { SensitiveTab } from "./SensitiveTab";
import { OrganisationTab } from "./OrganisationTab";

/** Fiche du personnel (SPEC 9.1). */
export function EmployeePage({ employeeId }: { employeeId: string }) {
  const { t } = useTranslation();
  const { data: employee } = useEmployee(employeeId);
  if (!employee) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  return <EmployeeSheet employee={employee} />;
}

type Dialog = "status" | "link" | "unlink" | "delete" | null;

function EmployeeSheet({ employee }: { employee: Employee }) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const navigate = useNavigate();
  const status = useEmployeeStatus(employee.id);
  const link = useLinkUser(employee.id);
  const remove = useDeleteEmployee();
  const [dialog, setDialog] = useState<Dialog>(null);
  const canEdit = hasPerm(me, "people.change_employee", employee.site);
  const canDelete = hasPerm(me, "people.delete_employee", employee.site);
  const canLink = canEdit && hasPerm(me, "core.view_user");
  // Photo, documents et commentaires d'une fiche : `view_employee` sur son site (API, tâche 3) ;
  // le chef d'équipe et le technicien n'y ont pas accès.
  const canSeeAttachments = hasPerm(me, "people.view_employee", employee.site);
  // Données sensibles (lot 5.2) : contact d'urgence (responsable, RH), taux individuels (admin).
  const canSeeSensitive =
    hasPerm(me, "people.view_emergencycontact", employee.site) ||
    hasPerm(me, "people.view_employeerate", employee.site);
  const canSeeAccessLog = hasPerm(me, "people.view_personaldataaccesslog", employee.site);
  // OT et heures de la personne (lot 6.1) : lecteurs des OT de son site.
  const canSeeActivity = hasPerm(me, "work.view_workorder", employee.site);
  const canSeeSafety = hasPerm(me, "people.view_ppeissue", employee.site);
  const isExternal = employee.contract_type === "SUBCONTRACTOR";
  const canSeeExternal =
    isExternal && hasPerm(me, "people.view_externalworkerprofile", employee.site);
  const active = employee.status === "ACTIVE";
  const target = `people.employee:${employee.id}`;
  const close = (open: boolean) => {
    if (!open) setDialog(null);
  };
  const failed = (error: unknown) =>
    toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));

  async function changeStatus() {
    try {
      await status.mutateAsync(!active);
      toast.success(t(active ? "employees.deactivated" : "employees.reactivated"));
    } catch (error) {
      failed(error);
    }
  }

  async function unlink() {
    try {
      await link.mutateAsync(null);
      toast.success(t("employees.userUnlinked"));
    } catch (error) {
      failed(error);
    }
  }

  async function handleDelete() {
    try {
      await remove.mutateAsync(employee.id);
      toast.success(t("employees.deleted"));
      await navigate({ to: "/employees" });
    } catch (error) {
      failed(error);
    }
  }

  const facts: [string, ReactNode][] = [
    [t("employees.jobTitle"), employee.job_title_name],
    [t("employees.department"), employee.department_name],
    [
      t("employees.manager"),
      employee.manager && employee.manager_name ? (
        <Link
          to="/employees/$employeeId"
          params={{ employeeId: employee.manager }}
          className="font-medium hover:underline"
        >
          {employee.manager_name}
        </Link>
      ) : null,
    ],
    [t("employees.team"), employee.team_name],
    [
      t("employees.contract"),
      employee.is_external ? (
        <ExternalChip employee={employee} />
      ) : (
        t(`employees.contracts.${employee.contract_type ?? "PERMANENT"}`)
      ),
    ],
    [t("employees.site"), employee.site_code],
    [t("employees.account"), employee.user_email],
  ];

  return (
    <div className="grid gap-4">
      <Link to="/employees" className="text-sm text-muted-foreground hover:underline">
        ‹ {t("employees.title")}
      </Link>
      <section
        aria-labelledby="employee-title"
        className="flex flex-wrap items-start justify-between gap-4"
      >
        <div className="flex gap-4">
          {canSeeAttachments && <TargetPhoto target={target} alt={employee.full_name} />}
          <div className="grid gap-2">
            <div className="flex flex-wrap items-center gap-3">
              <h1 id="employee-title" className="text-2xl font-semibold">
                {employee.full_name}
              </h1>
              <span className="font-mono text-muted-foreground">{employee.employee_number}</span>
              <EmployeeStatusBadge status={employee.status} absent={employee.is_absent} />
            </div>
            <dl className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
              {facts
                .filter(([, value]) => value)
                .map(([label, value]) => (
                  <div key={label} className="flex gap-1">
                    <dt className="text-muted-foreground">{label} :</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
            </dl>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {canEdit && (
            <Button variant="outline" onClick={() => setDialog("status")}>
              {t(active ? "employees.deactivate" : "employees.reactivate")}
            </Button>
          )}
          {canLink && (
            <Button variant="outline" onClick={() => setDialog(employee.user ? "unlink" : "link")}>
              {t(employee.user ? "employees.unlinkUser" : "employees.linkUser")}
            </Button>
          )}
          {canDelete && (
            <Button variant="ghost" onClick={() => setDialog("delete")}>
              {t("common.delete")}
            </Button>
          )}
        </div>
      </section>
      <Tabs defaultValue="general">
        <TabsList className="flex-wrap">
          <TabsTrigger value="general">{t("employees.tabs.general")}</TabsTrigger>
          <TabsTrigger value="organisation">{t("employees.tabs.organisation")}</TabsTrigger>
          <TabsTrigger value="calendar">{t("employees.tabs.calendar")}</TabsTrigger>
          <TabsTrigger value="skills">{t("employees.tabs.skills")}</TabsTrigger>
          <TabsTrigger value="certifications">{t("employees.tabs.certifications")}</TabsTrigger>
          {canSeeSafety && <TabsTrigger value="safety">{t("employees.tabs.safety")}</TabsTrigger>}
          {canSeeExternal && (
            <TabsTrigger value="external">{t("employees.tabs.external")}</TabsTrigger>
          )}
          {canSeeAttachments && (
            <>
              <TabsTrigger value="documents">{t("employees.tabs.documents")}</TabsTrigger>
              <TabsTrigger value="comments">{t("employees.tabs.comments")}</TabsTrigger>
            </>
          )}
          {canSeeSensitive && (
            <TabsTrigger value="sensitive">{t("employees.tabs.sensitive")}</TabsTrigger>
          )}
          {canSeeAccessLog && (
            <TabsTrigger value="access">{t("employees.tabs.access")}</TabsTrigger>
          )}
          {canSeeActivity && (
            <TabsTrigger value="activity">{t("employees.tabs.activity")}</TabsTrigger>
          )}
          <TabsTrigger value="history">{t("employees.tabs.history")}</TabsTrigger>
        </TabsList>
        <TabsContent value="general" className="pt-4">
          <EmployeeForm key={employee.updated_at} employee={employee} canEdit={canEdit} />
        </TabsContent>
        <TabsContent value="organisation" className="pt-4">
          <OrganisationTab employeeId={employee.id} />
        </TabsContent>
        <TabsContent value="certifications" className="pt-4">
          <EmployeeCertificationsTab employee={employee} />
        </TabsContent>
        {canSeeSafety && (
          <TabsContent value="safety" className="pt-4">
            <EmployeeSafetyTab employee={employee}>
              <EmployeeIncidents employeeId={employee.id} site={employee.site} />
            </EmployeeSafetyTab>
          </TabsContent>
        )}
        {canSeeExternal && (
          <TabsContent value="external" className="pt-4">
            <ExternalProfileTab employee={employee} />
          </TabsContent>
        )}
        <TabsContent value="skills" className="pt-4">
          <div className="grid gap-6">
            <EmployeeSkillsTab employee={employee} />
            <EmployeeTrainings employeeId={employee.id} />
          </div>
        </TabsContent>
        <TabsContent value="calendar" className="pt-4">
          <EmployeeCalendarTab employeeId={employee.id} siteId={employee.site} />
        </TabsContent>
        {canSeeAttachments && (
          <>
            <TabsContent value="documents" className="pt-4">
              <DocumentsPanel target={target} canEdit={canEdit} />
            </TabsContent>
            <TabsContent value="comments" className="pt-4">
              <CommentsPanel target={target} />
            </TabsContent>
          </>
        )}
        {canSeeSensitive && (
          <TabsContent value="sensitive" className="pt-4">
            <SensitiveTab employee={employee} />
          </TabsContent>
        )}
        {canSeeAccessLog && (
          <TabsContent value="access" className="pt-4">
            <AccessLogTab employee={employee} />
          </TabsContent>
        )}
        {canSeeActivity && (
          <TabsContent value="activity" className="pt-4">
            <div className="grid gap-6">
              <IndividualIndicators employeeId={employee.id} siteId={employee.site} />
              <ActivityTab employeeId={employee.id} />
            </div>
          </TabsContent>
        )}
        <TabsContent value="history" className="pt-4">
          <HistoryList resource="employees" id={employee.id} />
        </TabsContent>
      </Tabs>
      {dialog === "link" && <LinkUserDialog employee={employee} onOpenChange={close} />}
      <ConfirmDialog
        open={dialog === "status"}
        onOpenChange={close}
        title={t(active ? "employees.deactivateTitle" : "employees.reactivateTitle", {
          name: employee.full_name,
        })}
        description={t(
          active ? "employees.deactivateDescription" : "employees.reactivateDescription",
        )}
        confirmLabel={t(active ? "employees.deactivate" : "employees.reactivate")}
        destructive={active}
        onConfirm={changeStatus}
      />
      <ConfirmDialog
        open={dialog === "unlink"}
        onOpenChange={close}
        title={t("employees.unlinkTitle", { email: employee.user_email ?? "" })}
        description={t("employees.unlinkDescription")}
        confirmLabel={t("employees.unlinkUser")}
        onConfirm={unlink}
      />
      <ConfirmDialog
        open={dialog === "delete"}
        onOpenChange={close}
        title={t("employees.deleteTitle", { name: employee.full_name })}
        description={t("employees.deleteDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </div>
  );
}
