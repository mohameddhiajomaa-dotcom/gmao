import { MetersTab } from "@/features/meters/MetersTab";
import { AssetQualificationsTab } from "@/features/skills/AssetQualificationsTab";
import { Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CommentsPanel } from "@/features/attachments/CommentsPanel";
import { DocumentsPanel } from "@/features/attachments/DocumentsPanel";
import { MACHINE_DOCUMENT_GROUPS } from "@/features/attachments/groups";
import { HistoryList } from "@/features/audit/HistoryList";
import { isApiError } from "@/lib/api/errors";
import { hasPerm, useOrgPermission } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useAsset, useDeleteAsset, type Asset } from "./api";
import { AssetForm } from "./AssetForm";
import { ComponentsTab } from "./ComponentsTab";
import { CostsTab } from "./CostsTab";
import { LocationTab } from "./LocationTab";
import { MountingHistoryTab } from "./MountingHistoryTab";
import { SuppliersTab } from "./SuppliersTab";
import { CriticalityDialog } from "./CriticalityDialog";
import { FailuresTab } from "./FailuresTab";
import { AssetStatusBadge, CriticalityBadge } from "./labels";
import { AssetPhoto, QrDialog } from "./media";
import { SaveAsTemplateDialog } from "./SaveAsTemplateDialog";
import { SparePartsTab } from "./SparePartsTab";
import { WorkHistoryTab } from "./WorkHistoryTab";
import { StatusDialog } from "./StatusDialog";
import { ParametersTab } from "@/features/parameters/ParametersTab";
import { MonitoringTab } from "@/features/monitoring/MonitoringTab";
import { HealthTab } from "@/features/health/HealthTab";
import { NewRequestDialog } from "@/features/work-requests/NewRequestDialog";
import { AssetFmeaTab } from "@/features/reliability/AssetFmeaTab";
import { MachineSafetyTab } from "./MachineSafetyTab";
import { MaintenanceTab } from "./MaintenanceTab";
import { AssetPicker } from "./AssetPicker";
import { AssetGlance } from "./AssetGlance";

/** Fiche d'une machine, d'un sous-ensemble ou d'un composant. */
export function AssetPage({ assetId, initialTab }: { assetId: string; initialTab?: string }) {
  const { t } = useTranslation();
  const { data: asset } = useAsset(assetId);
  if (!asset) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  return <AssetSheet asset={asset} initialTab={initialTab} />;
}

type Dialog = "status" | "criticality" | "qr" | "delete" | "template" | "request" | null;

function AssetSheet({ asset, initialTab }: { asset: Asset; initialTab?: string }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const navigate = useNavigate();
  const remove = useDeleteAsset();
  const [dialog, setDialog] = useState<Dialog>(null);
  // Onglet piloté : le bandeau « En un coup d'œil » y mène, l'adresse ?tab= aussi.
  const [tab, setTab] = useState(initialTab ?? "general");
  const [lastInitialTab, setLastInitialTab] = useState(initialTab);
  if (initialTab !== lastInitialTab) {
    setLastInitialTab(initialTab);
    setTab(initialTab ?? "general");
  }
  const isMachine = asset.node_type === "MACHINE";
  const canEdit = hasPerm(me, "assets.change_asset", asset.site);
  const canDelete = hasPerm(me, "assets.delete_asset", asset.site);
  const decommissioned = asset.status === "DECOMMISSIONED";
  const canSaveTemplate = useOrgPermission("assets.add_machinetemplate") && isMachine;
  const canSeeParts = hasPerm(me, "inventory.view_item");
  // Indicateurs et coûts (E34) : lisibles par qui lit les OT du site.
  const canSeeWork = hasPerm(me, "work.view_workorder", asset.site);
  const canSeeFmea = hasPerm(me, "reliability.view_fmea", asset.site);
  const canSeeParameters = hasPerm(me, "assets.view_machineparameter", asset.site);
  const canSeeMonitoring = hasPerm(me, "monitoring.view_measurementpoint", asset.site);
  const canSeePreventive = hasPerm(me, "preventive.view_pmplan", asset.site);
  // Signaler un problème depuis la fiche (ouverte par le QR code de la machine, SPEC 5).
  const canReport = hasPerm(me, "work.add_workrequest", asset.site) && !decommissioned;
  const currency = me?.organisation?.currency ?? "TND";
  const amount = (value: string) =>
    new Intl.NumberFormat(i18n.resolvedLanguage ?? "fr", {
      minimumFractionDigits: 3,
      maximumFractionDigits: 3,
    }).format(Number(value));
  const close = (open: boolean) => {
    if (!open) setDialog(null);
  };
  const target = `assets.asset:${asset.id}`;

  async function handleDelete() {
    try {
      await remove.mutateAsync(asset.id);
      toast.success(t("assets.deleted"));
      if (asset.machine) {
        await navigate({ to: "/assets/$assetId", params: { assetId: asset.machine.id } });
      } else {
        await navigate({ to: "/assets" });
      }
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <Link to="/assets" className="text-sm text-muted-foreground hover:underline">
          ‹ {t("assets.title")}
        </Link>
        {/* Bloc 3.3 (E59) : passer d'une machine à une autre sans repasser par la liste. */}
        <div className="w-full sm:w-80">
          <AssetPicker
            key={asset.id}
            id="asset-quick-search"
            label={t("assets.quickSearch")}
            value={null}
            nodeType="MACHINE"
            onChange={(option) => {
              if (option) void navigate({ to: "/assets/$assetId", params: { assetId: option.id } });
            }}
          />
        </div>
      </div>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex gap-4">
          <AssetPhoto asset={asset} />
          <div className="grid gap-1">
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="text-2xl font-semibold">
                <span className="font-mono">{asset.code}</span> · {asset.name}
              </h1>
              <AssetStatusBadge status={asset.status} reason={asset.status_reason} />
              <CriticalityBadge criticality={asset.criticality} />
            </div>
            {asset.location_path.length > 0 && (
              <nav
                aria-label={t("assets.location")}
                className="flex flex-wrap gap-1 text-sm text-muted-foreground"
              >
                {asset.location_path.map((place, index) => (
                  <span key={place.id} className="flex items-center gap-1">
                    {index > 0 && <span aria-hidden>{" › "}</span>}
                    <Link
                      to="/locations"
                      search={{ location: place.id }}
                      title={place.code}
                      className="hover:underline"
                    >
                      {place.name}
                    </Link>
                  </span>
                ))}
              </nav>
            )}
            {asset.machine && (
              <p className="text-sm">
                {t("assets.machine")} :{" "}
                <Link
                  to="/assets/$assetId"
                  params={{ assetId: asset.machine.id }}
                  className="font-medium hover:underline"
                >
                  {`${asset.machine.code} · ${asset.machine.name}`}
                </Link>
              </p>
            )}
            <p className="flex flex-wrap gap-x-4 text-sm text-muted-foreground">
              {asset.manufacturer_name && (
                <span>
                  {t(isMachine ? "assets.manufacturer" : "assets.fields.componentManufacturer")} :{" "}
                  {asset.manufacturer_name}
                  {asset.manufacture_year ? ` (${asset.manufacture_year})` : ""}
                </span>
              )}
              {asset.downtime_cost_per_hour && (
                <span>
                  {t("assets.downtimeCost", {
                    amount: amount(asset.downtime_cost_per_hour),
                    currency,
                  })}
                </span>
              )}
            </p>
            {asset.template && asset.template_code && (
              <p className="text-sm">
                {t("assets.templateOrigin")} :{" "}
                <Link
                  to="/machine-templates/$templateId"
                  params={{ templateId: asset.template }}
                  className="font-mono hover:underline"
                >
                  {`${asset.template_code} v${asset.template_version}`}
                </Link>
              </p>
            )}
            {asset.status_reason && (
              <p className="text-sm">
                {t("assets.reason")} : {asset.status_reason}
              </p>
            )}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {canReport && (
            <Button onClick={() => setDialog("request")}>{t("assets.reportProblem")}</Button>
          )}
          {canEdit && !decommissioned && (
            <Button variant="outline" onClick={() => setDialog("status")}>
              {t("assets.changeStatus")}
            </Button>
          )}
          {canEdit && (
            <Button variant="outline" onClick={() => setDialog("criticality")}>
              {t("assets.assess")}
            </Button>
          )}
          {canSaveTemplate && (
            <Button variant="outline" onClick={() => setDialog("template")}>
              {t("assets.saveAsTemplate")}
            </Button>
          )}
          <Button variant="outline" onClick={() => setDialog("qr")}>
            {t("assets.qr")}
          </Button>
          {canDelete && (
            <Button variant="ghost" onClick={() => setDialog("delete")}>
              {t("common.delete")}
            </Button>
          )}
        </div>
      </div>
      {isMachine && <AssetGlance asset={asset} onTab={setTab} />}
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="flex-wrap">
          <TabsTrigger value="general">{t("assets.tabs.general")}</TabsTrigger>
          {isMachine && <TabsTrigger value="safety">{t("assets.tabs.safety")}</TabsTrigger>}
          {isMachine && canSeePreventive && (
            <TabsTrigger value="maintenance">{t("assets.tabs.maintenance")}</TabsTrigger>
          )}
          <TabsTrigger value="components">{t("assets.tabs.components")}</TabsTrigger>
          <TabsTrigger value="mounting">{t("assets.tabs.mounting")}</TabsTrigger>
          <TabsTrigger value="meters">{t("assets.tabs.meters")}</TabsTrigger>
          {canSeeParameters && (
            <TabsTrigger value="parameters">{t("assets.tabs.parameters")}</TabsTrigger>
          )}
          {canSeeMonitoring && (
            <TabsTrigger value="monitoring">{t("assets.tabs.monitoring")}</TabsTrigger>
          )}
          {isMachine && canSeeMonitoring && (
            <TabsTrigger value="health">{t("assets.tabs.health")}</TabsTrigger>
          )}
          {isMachine && <TabsTrigger value="qualified">{t("assets.tabs.qualified")}</TabsTrigger>}
          {canSeeParts && (
            <TabsTrigger value="spare-parts">{t("assets.tabs.spareParts")}</TabsTrigger>
          )}
          {isMachine && <TabsTrigger value="suppliers">{t("assets.tabs.suppliers")}</TabsTrigger>}
          {canSeeWork && (
            <TabsTrigger value="work-history">{t("assets.tabs.workHistory")}</TabsTrigger>
          )}
          {canSeeWork && <TabsTrigger value="costs">{t("assets.tabs.costs")}</TabsTrigger>}
          {canSeeWork && <TabsTrigger value="failures">{t("assets.tabs.failures")}</TabsTrigger>}
          {canSeeFmea && <TabsTrigger value="fmea">{t("assets.tabs.fmea")}</TabsTrigger>}
          <TabsTrigger value="location">{t("assets.tabs.location")}</TabsTrigger>
          <TabsTrigger value="documents">{t("assets.tabs.documents")}</TabsTrigger>
          <TabsTrigger value="comments">{t("assets.tabs.comments")}</TabsTrigger>
          <TabsTrigger value="history">{t("assets.tabs.history")}</TabsTrigger>
        </TabsList>
        <TabsContent value="general" className="pt-4">
          <AssetForm key={asset.version} asset={asset} canEdit={canEdit && !decommissioned} />
        </TabsContent>
        {isMachine && canSeePreventive && (
          <TabsContent value="maintenance" className="pt-4">
            <MaintenanceTab assetId={asset.id} />
          </TabsContent>
        )}
        {isMachine && (
          <TabsContent value="safety" className="pt-4">
            <MachineSafetyTab assetId={asset.id} siteId={asset.site} />
          </TabsContent>
        )}
        <TabsContent value="components" className="pt-4">
          <ComponentsTab asset={asset} canEdit={canEdit && !decommissioned} />
        </TabsContent>
        <TabsContent value="mounting" className="pt-4">
          <MountingHistoryTab asset={asset} />
        </TabsContent>
        <TabsContent value="meters" className="pt-4">
          <MetersTab asset={asset} />
        </TabsContent>
        {canSeeParameters && (
          <TabsContent value="parameters" className="pt-4">
            <ParametersTab assetId={asset.id} siteId={asset.site} />
          </TabsContent>
        )}
        {canSeeMonitoring && (
          <TabsContent value="monitoring" className="pt-4">
            <MonitoringTab assetId={asset.id} siteId={asset.site} />
          </TabsContent>
        )}
        {isMachine && canSeeMonitoring && (
          <TabsContent value="health" className="pt-4">
            <HealthTab assetId={asset.id} siteId={asset.site} />
          </TabsContent>
        )}
        {isMachine && (
          <TabsContent value="qualified" className="pt-4">
            <AssetQualificationsTab assetId={asset.id} />
          </TabsContent>
        )}
        {canSeeParts && (
          <TabsContent value="spare-parts" className="pt-4">
            <SparePartsTab asset={asset} />
          </TabsContent>
        )}
        {isMachine && (
          <TabsContent value="suppliers" className="pt-4">
            <SuppliersTab asset={asset} canEdit={canEdit} />
          </TabsContent>
        )}
        {canSeeWork && (
          <TabsContent value="work-history" className="pt-4">
            <WorkHistoryTab asset={asset} />
          </TabsContent>
        )}
        {canSeeWork && (
          <TabsContent value="costs" className="pt-4">
            <CostsTab asset={asset} />
          </TabsContent>
        )}
        {canSeeWork && (
          <TabsContent value="failures" className="pt-4">
            <FailuresTab asset={asset} />
          </TabsContent>
        )}
        {canSeeFmea && (
          <TabsContent value="fmea" className="pt-4">
            <AssetFmeaTab asset={asset} />
          </TabsContent>
        )}
        <TabsContent value="location" className="pt-4">
          <LocationTab asset={asset} canMove={canEdit && !decommissioned} />
        </TabsContent>
        <TabsContent value="documents" className="pt-4">
          <DocumentsPanel target={target} canEdit={canEdit} groups={MACHINE_DOCUMENT_GROUPS} />
        </TabsContent>
        <TabsContent value="comments" className="pt-4">
          <CommentsPanel target={target} />
        </TabsContent>
        <TabsContent value="history" className="pt-4">
          <HistoryList resource="assets" id={asset.id} />
        </TabsContent>
      </Tabs>
      {dialog === "status" && <StatusDialog asset={asset} onOpenChange={close} />}
      {dialog === "criticality" && <CriticalityDialog asset={asset} onOpenChange={close} />}
      {dialog === "qr" && <QrDialog asset={asset} onOpenChange={close} />}
      {dialog === "request" && (
        <NewRequestDialog
          asset={{ id: asset.id, code: asset.code, name: asset.name }}
          source="QR"
          onOpenChange={close}
        />
      )}
      {dialog === "template" && <SaveAsTemplateDialog asset={asset} onOpenChange={close} />}
      <ConfirmDialog
        open={dialog === "delete"}
        onOpenChange={close}
        title={t("assets.deleteTitle", { code: asset.code })}
        description={t("assets.deleteDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </div>
  );
}
