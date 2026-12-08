import { Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { CommentsPanel } from "@/features/attachments/CommentsPanel";
import { DocumentsPanel } from "@/features/attachments/DocumentsPanel";
import { HistoryList } from "@/features/audit/HistoryList";
import { CompanyContractsTab } from "@/features/purchasing/ContractsPage";
import { TrackingTable } from "@/features/purchasing/OrderTrackingPage";
import { SupplierEvaluationTab } from "@/features/purchasing/SupplierEvaluationTab";
import { SupplierItemsTab } from "@/features/purchasing/SupplierItemsTab";
import { isApiError } from "@/lib/api/errors";
import { usePermission, useOrgPermission } from "@/lib/auth/permissions";
import { countryName } from "@/lib/geo";
import { CompanyWorkersTab } from "@/features/safety/CompanyWorkersTab";
import {
  useCompany,
  useCompanyStatus,
  useDeleteCompany,
  type Company,
  type StatusAction,
} from "./api";
import { CompanyForm } from "./CompanyForm";
import { ContactsTab } from "./ContactsTab";
import { MachinesTab } from "./MachinesTab";
import { CompanyStatusBadge } from "./labels";

export function CompanyPage({ companyId }: { companyId: string }) {
  const { t } = useTranslation();
  const { data: company } = useCompany(companyId);
  if (!company) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  return <CompanyDetail key={company.id} company={company} />;
}

function CompanyDetail({ company }: { company: Company }) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const canEdit = useOrgPermission("core.change_company");
  const canDelete = useOrgPermission("core.delete_company");
  const canSeeMachines = usePermission("assets.view_asset");
  const canSeeConditions = usePermission("purchasing.view_supplieritem");
  const canSeeContracts = usePermission("purchasing.view_contract");
  const canSeeTracking = usePermission("purchasing.view_purchaseorder");
  const canSeeWorkers = usePermission("people.view_externalworkerprofile");
  const changeStatus = useCompanyStatus(company.id);
  const remove = useDeleteCompany();
  const [blocking, setBlocking] = useState(false);
  const [deleting, setDeleting] = useState(false);

  function reportError(error: unknown) {
    toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
  }

  async function run(action: StatusAction, reason?: string) {
    try {
      await changeStatus.mutateAsync({ action, reason });
      toast.success(t("companies.statusChanged"));
    } catch (error) {
      reportError(error);
      throw error;
    }
  }

  async function handleDelete() {
    try {
      await remove.mutateAsync(company.id);
      toast.success(t("companies.deleted"));
      await navigate({ to: "/companies" });
    } catch (error) {
      reportError(error);
    }
  }

  return (
    <div className="grid gap-4">
      <Link to="/companies" className="text-sm text-muted-foreground hover:underline">
        ‹ {t("companies.title")}
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-1">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold">{company.name}</h1>
            <CompanyStatusBadge status={company.status} />
          </div>
          <p className="text-sm text-muted-foreground">
            <span className="font-mono">{company.code}</span> ·{" "}
            {countryName(company.country ?? "TN", i18n.resolvedLanguage ?? "fr")}
            {company.is_import && ` · ${t("companies.import")}`}
          </p>
          {company.status === "BLOCKED" && company.status_reason && (
            <p className="text-sm text-destructive">
              {t("companies.blockReason")} : {company.status_reason}
            </p>
          )}
        </div>
        {canEdit && (
          <div className="flex flex-wrap gap-2">
            {company.status !== "APPROVED" && (
              <Button variant="outline" onClick={() => void run("approve").catch(() => {})}>
                {t("companies.approve")}
              </Button>
            )}
            {company.status !== "UNDER_EVALUATION" && (
              <Button
                variant="outline"
                onClick={() => void run("start-evaluation").catch(() => {})}
              >
                {t("companies.startEvaluation")}
              </Button>
            )}
            {company.status !== "BLOCKED" && (
              <Button variant="destructive" onClick={() => setBlocking(true)}>
                {t("companies.block")}
              </Button>
            )}
            {canDelete && (
              <Button variant="ghost" onClick={() => setDeleting(true)}>
                {t("common.delete")}
              </Button>
            )}
          </div>
        )}
      </div>
      <Tabs defaultValue="general">
        <TabsList>
          <TabsTrigger value="general">{t("companies.tabs.general")}</TabsTrigger>
          <TabsTrigger value="contacts">{t("companies.tabs.contacts")}</TabsTrigger>
          {canSeeMachines && (
            <TabsTrigger value="machines">{t("companies.tabs.machines")}</TabsTrigger>
          )}
          {canSeeConditions && (
            <TabsTrigger value="conditions">{t("companies.tabs.conditions")}</TabsTrigger>
          )}
          {canSeeTracking && (
            <TabsTrigger value="tracking">{t("companies.tabs.orderTracking")}</TabsTrigger>
          )}
          {canSeeTracking && (
            <TabsTrigger value="evaluation">{t("companies.tabs.evaluation")}</TabsTrigger>
          )}
          {canSeeContracts && (
            <TabsTrigger value="contracts">{t("companies.tabs.contracts")}</TabsTrigger>
          )}
          {canSeeWorkers && (
            <TabsTrigger value="workers">{t("companies.tabs.workers")}</TabsTrigger>
          )}
          <TabsTrigger value="documents">{t("companies.tabs.documents")}</TabsTrigger>
          <TabsTrigger value="comments">{t("companies.tabs.comments")}</TabsTrigger>
          <TabsTrigger value="history">{t("companies.tabs.history")}</TabsTrigger>
        </TabsList>
        <TabsContent value="general" className="pt-4">
          <CompanyForm company={company} readOnly={!canEdit} />
        </TabsContent>
        {canSeeWorkers && (
          <TabsContent value="workers" className="pt-4">
            <CompanyWorkersTab companyId={company.id} />
          </TabsContent>
        )}
        <TabsContent value="contacts" className="pt-4">
          <ContactsTab companyId={company.id} canEdit={canEdit} />
        </TabsContent>
        {canSeeMachines && (
          <TabsContent value="machines" className="pt-4">
            <MachinesTab companyId={company.id} />
          </TabsContent>
        )}
        {canSeeConditions && (
          <TabsContent value="conditions" className="pt-4">
            <SupplierItemsTab supplierId={company.id} />
          </TabsContent>
        )}
        {canSeeTracking && (
          <TabsContent value="tracking" className="pt-4">
            <TrackingTable supplier={company.id} />
          </TabsContent>
        )}
        {canSeeTracking && (
          <TabsContent value="evaluation" className="pt-4">
            <SupplierEvaluationTab companyId={company.id} />
          </TabsContent>
        )}
        {canSeeContracts && (
          <TabsContent value="contracts" className="pt-4">
            <CompanyContractsTab companyId={company.id} />
          </TabsContent>
        )}
        <TabsContent value="documents" className="pt-4">
          <DocumentsPanel target={`core.company:${company.id}`} canEdit={canEdit} />
        </TabsContent>
        <TabsContent value="comments" className="pt-4">
          <CommentsPanel target={`core.company:${company.id}`} />
        </TabsContent>
        <TabsContent value="history" className="pt-4">
          <HistoryList resource="companies" id={company.id} />
        </TabsContent>
      </Tabs>
      {blocking && (
        <BlockDialog
          onOpenChange={setBlocking}
          onConfirm={async (reason) => {
            await run("block", reason);
            setBlocking(false);
          }}
        />
      )}
      <ConfirmDialog
        open={deleting}
        onOpenChange={setDeleting}
        title={t("companies.deleteTitle", { name: company.name })}
        description={t("companies.deleteDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </div>
  );
}

type BlockProps = {
  onOpenChange: (open: boolean) => void;
  onConfirm: (reason: string) => Promise<void>;
};

function BlockDialog({ onOpenChange, onConfirm }: BlockProps) {
  const { t } = useTranslation();
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  async function submit() {
    if (!reason.trim()) {
      setError(t("companies.reasonRequired"));
      return;
    }
    setRunning(true);
    try {
      await onConfirm(reason.trim());
    } catch {
      // Message déjà affiché par la fiche.
    } finally {
      setRunning(false);
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("companies.blockTitle")}</DialogTitle>
        </DialogHeader>
        <Field id="block-reason" label={t("companies.blockReason")} error={error ?? undefined}>
          <Textarea
            id="block-reason"
            rows={3}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </Field>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            {t("common.cancel")}
          </Button>
          <Button variant="destructive" disabled={running} onClick={() => void submit()}>
            {t("companies.block")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
