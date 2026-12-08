import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CommentsPanel } from "@/features/attachments/CommentsPanel";
import { DocumentsPanel } from "@/features/attachments/DocumentsPanel";
import { formatTimestamp } from "@/features/audit/format";
import { HistoryList } from "@/features/audit/HistoryList";
import { useMe } from "@/lib/auth/session";
import { formatDay } from "@/lib/format";
import { useWorkOrder, type WorkOrder } from "./api";
import { ClosureTab } from "./ClosureTab";
import { CostsTab } from "./CostsTab";
import { GeneralTab } from "./GeneralTab";
import { ResourcesTab } from "./ResourcesTab";
import { SafetyTab } from "./SafetyTab";
import { AwaitedPartsBanner } from "./SupplyStatus";
import { useScheduleChanges, useStatusHistory } from "./sheet-api";
import { TasksTab } from "./TasksTab";
import { TimeTab } from "./TimeTab";
import { WorkOrderHeader } from "./WorkOrderHeader";
import { OpportunityBanner } from "./OpportunityBanner";

/** Fiche d'un OT (SPEC 6). */
export function WorkOrderPage({ workOrderId }: { workOrderId: string }) {
  const { t } = useTranslation();
  const { data: workOrder } = useWorkOrder(workOrderId);
  if (!workOrder) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  return <WorkOrderSheet workOrder={workOrder} />;
}

function WorkOrderSheet({ workOrder }: { workOrder: WorkOrder }) {
  const { t } = useTranslation();
  const target = `work.workorder:${workOrder.id}`;
  const canAttach = workOrder.can_change || workOrder.can_execute;

  return (
    <div className="grid gap-4">
      <Link to="/work-orders" className="text-sm text-muted-foreground hover:underline">
        ‹ {t("workOrders.title")}
      </Link>
      <WorkOrderHeader workOrder={workOrder} />
      <OpportunityBanner workOrderId={workOrder.id} />
      {workOrder.base_state === "WAITING_PARTS" && (
        <AwaitedPartsBanner workOrderId={workOrder.id} />
      )}
      <Tabs defaultValue="general">
        <TabsList className="flex-wrap">
          <TabsTrigger value="general">{t("workOrders.tabs.general")}</TabsTrigger>
          <TabsTrigger value="tasks">
            {t("workOrders.tabs.tasks", {
              done: workOrder.tasks_done ?? 0,
              total: workOrder.tasks_total ?? 0,
            })}
          </TabsTrigger>
          <TabsTrigger value="resources">{t("workOrders.tabs.resources")}</TabsTrigger>
          <TabsTrigger value="safety">
            {t(safetyDone(workOrder) ? "workOrders.tabs.safetyDone" : "workOrders.tabs.safety")}
          </TabsTrigger>
          <TabsTrigger value="time">{t("workOrders.tabs.time")}</TabsTrigger>
          <TabsTrigger value="closure">{t("workOrders.tabs.closure")}</TabsTrigger>
          <TabsTrigger value="costs">{t("workOrders.tabs.costs")}</TabsTrigger>
          <TabsTrigger value="attachments">{t("workOrders.tabs.attachments")}</TabsTrigger>
          <TabsTrigger value="history">{t("workOrders.tabs.history")}</TabsTrigger>
        </TabsList>
        <TabsContent value="general" className="pt-4">
          <GeneralTab key={`${workOrder.id}-${workOrder.version}`} workOrder={workOrder} />
        </TabsContent>
        <TabsContent value="tasks" className="pt-4">
          <TasksTab workOrder={workOrder} />
        </TabsContent>
        <TabsContent value="resources" className="pt-4">
          <ResourcesTab workOrder={workOrder} />
        </TabsContent>
        <TabsContent value="safety" className="pt-4">
          <SafetyTab workOrder={workOrder} />
        </TabsContent>
        <TabsContent value="time" className="pt-4">
          <TimeTab key={`${workOrder.id}-${workOrder.updated_at}`} workOrder={workOrder} />
        </TabsContent>
        <TabsContent value="closure" className="pt-4">
          <ClosureTab key={`${workOrder.id}-${workOrder.version}`} workOrder={workOrder} />
        </TabsContent>
        <TabsContent value="costs" className="pt-4">
          <CostsTab workOrder={workOrder} />
        </TabsContent>
        <TabsContent value="attachments" className="grid gap-6 pt-4">
          <DocumentsPanel target={target} canEdit={canAttach} />
          <CommentsPanel target={target} />
        </TabsContent>
        <TabsContent value="history" className="grid gap-6 pt-4">
          <StatusHistory workOrderId={workOrder.id} />
          <ScheduleChanges workOrderId={workOrder.id} />
          <HistoryList resource="work-orders" id={workOrder.id} />
        </TabsContent>
      </Tabs>
    </div>
  );
}

/** « Sécurité ✓ » : consignation faite (si exigée). */
function safetyDone(workOrder: WorkOrder): boolean {
  if (!workOrder.requires_loto) return false;
  const [done, total] = (workOrder.loto_done?.lock ?? "0/0").split("/").map(Number);
  return total > 0 && done === total;
}

/** Bloc 6.2 (E61) : déplacements confirmés dans le planning, avec leur motif. */
function ScheduleChanges({ workOrderId }: { workOrderId: string }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const { data: rows = [] } = useScheduleChanges(workOrderId);
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const moment = (value: string | null) =>
    value ? formatTimestamp(value, language, timeZone) : "—";
  if (rows.length === 0) return null;
  return (
    <section className="grid gap-2">
      <h2 className="text-lg font-semibold">{t("workOrders.scheduleChanges.title")}</h2>
      <ol className="grid max-w-3xl gap-3 text-sm">
        {rows.map((row) => (
          <li key={row.id} className="grid gap-0.5 border-l-2 border-amber-400 pl-3">
            {row.out_of_week && row.due_date && (
              <p className="font-medium">
                {t("workOrders.scheduleChanges.outOfWeek", {
                  due: formatDay(row.due_date, language),
                })}
              </p>
            )}
            {row.team_changed && (
              <p className="font-medium">
                {t("workOrders.scheduleChanges.teamChanged", {
                  from: row.from_team_name || "—",
                  to: row.to_team_name || "—",
                })}
              </p>
            )}
            <p>
              {t("workOrders.scheduleChanges.people", {
                from: row.from_employee_name || "—",
                to: row.to_employee_name || "—",
              })}
              {" · "}
              {t("workOrders.scheduleChanges.slot", {
                from: moment(row.from_start),
                to: moment(row.to_start),
              })}
            </p>
            {row.reason && (
              <p className="italic">
                {t("workOrders.scheduleChanges.reason", { reason: row.reason })}
              </p>
            )}
            <p className="text-muted-foreground">
              {t("workOrders.scheduleChanges.by", {
                name: row.changed_by_name || "—",
                at: moment(row.changed_at),
              })}
            </p>
          </li>
        ))}
      </ol>
    </section>
  );
}

function StatusHistory({ workOrderId }: { workOrderId: string }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const { data: rows = [] } = useStatusHistory(workOrderId);
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";

  return (
    <section className="grid gap-2">
      <h2 className="text-lg font-semibold">{t("workOrders.statusHistory")}</h2>
      <ol className="grid max-w-3xl gap-2 text-sm">
        {rows.map((row) => (
          <li key={row.id} className="flex gap-3">
            <span
              aria-hidden
              className="mt-1.5 size-2.5 shrink-0 rounded-full"
              style={{ backgroundColor: row.color || "#9ca3af" }}
            />
            <div className="grid gap-0.5">
              <p>
                <span className="font-medium">
                  {row.from_status_label
                    ? `${row.from_status_label} → ${row.to_status_label}`
                    : t("workOrders.createdAs", { status: row.to_status_label })}
                </span>
                <span className="text-muted-foreground">
                  {" · "}
                  {row.changed_by_name ?? "—"} ·{" "}
                  {formatTimestamp(row.changed_at, language, timeZone)}
                </span>
              </p>
              {row.comment && <p className="italic">{row.comment}</p>}
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
