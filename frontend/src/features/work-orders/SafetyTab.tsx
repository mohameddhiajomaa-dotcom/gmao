import { Link } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { formatTimestamp } from "@/features/audit/format";
import { isApiError } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useIncidents } from "@/features/safety/incidents/api";
import { DeclareIncidentDialog, IncidentsTable } from "@/features/safety/incidents/IncidentViews";
import { useLookupOptions, type WorkOrder } from "./api";
import {
  useAddLotoStep,
  useAddPermit,
  useLotoAction,
  useLotoSteps,
  usePermitAction,
  usePermits,
  type LotoStep,
} from "./safety-api";
import { useUpdateWorkOrder } from "./sheet-api";

const ENERGIES = [
  "ELECTRICAL",
  "PNEUMATIC",
  "HYDRAULIC",
  "MECHANICAL",
  "THERMAL",
  "OTHER",
] as const;
const PERMIT_TYPES = ["HOT_WORK", "CONFINED_SPACE", "ELECTRICAL", "HEIGHT", "OTHER"] as const;

function failed(error: unknown, fallback: string) {
  toast.error(isApiError(error) ? error.detail : fallback);
}

/** Sécurité de l'intervention (SPEC 6) : EPI requis, permis de travail, consignation (LOTO). */
export function SafetyTab({ workOrder }: { workOrder: WorkOrder }) {
  const { t } = useTranslation();
  const locked = ["CLOSED", "CANCELLED"].includes(workOrder.base_state);
  const canWrite = !locked && (workOrder.can_change || workOrder.can_execute);
  return (
    <div className="grid max-w-5xl gap-8">
      {workOrder.safety_from_machine && (
        <p className="rounded-md border border-dashed p-3 text-sm text-muted-foreground">
          {t("workOrders.safety.fromMachine")}
        </p>
      )}
      <Requirements workOrder={workOrder} canEdit={!locked && workOrder.can_change} />
      <Ppe workOrder={workOrder} canEdit={!locked && workOrder.can_change} />
      <section aria-label={t("workOrders.safety.permits")} className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("workOrders.safety.permits")}</h2>
        <Permits workOrder={workOrder} canWrite={canWrite} />
      </section>
      <LotoSection workOrder={workOrder} phase="LOCK" canWrite={canWrite} />
      <LotoSection workOrder={workOrder} phase="UNLOCK" canWrite={canWrite} />
      <WorkOrderIncidents workOrder={workOrder} />
    </div>
  );
}

function Requirements({ workOrder, canEdit }: { workOrder: WorkOrder; canEdit: boolean }) {
  const { t } = useTranslation();
  const update = useUpdateWorkOrder(workOrder.id);
  const toggle = async (field: "requires_loto" | "requires_permit", value: boolean) => {
    try {
      await update.mutateAsync({ version: workOrder.version, [field]: value });
    } catch (error) {
      failed(error, t("common.unexpectedError"));
    }
  };
  return (
    <div className="flex flex-wrap gap-6">
      {(["requires_loto", "requires_permit"] as const).map((field) => (
        <div key={field} className="flex items-center gap-2">
          <Checkbox
            id={`safety-${field}`}
            checked={Boolean(workOrder[field])}
            disabled={!canEdit || update.isPending}
            onCheckedChange={(checked) => toggle(field, checked === true)}
          />
          <Label htmlFor={`safety-${field}`}>{t(`workOrders.safety.${field}`)}</Label>
        </div>
      ))}
    </div>
  );
}

function Ppe({ workOrder, canEdit }: { workOrder: WorkOrder; canEdit: boolean }) {
  const { t } = useTranslation();
  const { data: options = [] } = useLookupOptions("ppe");
  const update = useUpdateWorkOrder(workOrder.id);
  const selected = (workOrder.ppe ?? []).map((row) => row.id);

  async function toggle(id: string, checked: boolean) {
    const next = checked ? [...selected, id] : selected.filter((value) => value !== id);
    try {
      await update.mutateAsync({ version: workOrder.version, ppe_ids: next });
    } catch (error) {
      failed(error, t("common.unexpectedError"));
    }
  }

  return (
    <section className="grid gap-2">
      <h2 className="text-lg font-semibold">{t("workOrders.safety.ppe")}</h2>
      <div className="flex flex-wrap gap-4">
        {options.map((option) => (
          <div key={option.id} className="flex items-center gap-2">
            <Checkbox
              id={`ppe-${option.id}`}
              checked={selected.includes(option.id)}
              disabled={!canEdit || update.isPending}
              onCheckedChange={(checked) => toggle(option.id, checked === true)}
            />
            <Label htmlFor={`ppe-${option.id}`}>{option.label_fr}</Label>
          </div>
        ))}
      </div>
    </section>
  );
}

function Permits({ workOrder, canWrite }: { workOrder: WorkOrder; canWrite: boolean }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const { data: permits = [] } = usePermits(workOrder.id);
  const action = usePermitAction(workOrder.id);
  const add = useAddPermit(workOrder.id);
  const canIssue = hasPerm(me, "work.issue_workpermit", workOrder.site);
  const [type, setType] = useState<(typeof PERMIT_TYPES)[number]>("HOT_WORK");
  const [number, setNumber] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    try {
      await add.mutateAsync({
        permit_type: type,
        number: number.trim(),
        valid_from: from ? new Date(from).toISOString() : null,
        valid_to: to ? new Date(to).toISOString() : null,
      });
      setNumber("");
    } catch (error) {
      failed(error, t("common.unexpectedError"));
    }
  }

  const run = (permitId: string, kind: "issue" | "close") =>
    action
      .mutateAsync({ permitId, action: kind })
      .catch((e) => failed(e, t("common.unexpectedError")));

  return (
    <>
      {permits.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("workOrders.safety.noPermit")}</p>
      ) : (
        <table className="w-full text-sm">
          <thead className="text-left text-muted-foreground">
            <tr>
              <th className="py-1 font-medium">{t("workOrders.safety.permitType")}</th>
              <th className="py-1 font-medium">{t("workOrders.safety.number")}</th>
              <th className="py-1 font-medium">{t("workOrders.safety.validity")}</th>
              <th className="py-1 font-medium">{t("workOrders.safety.status")}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {permits.map((row) => (
              <tr key={row.id} className="border-t">
                <td className="py-2">{t(`workOrders.safety.permitTypes.${row.permit_type}`)}</td>
                <td className="py-2">{row.number}</td>
                <td className="py-2">
                  {row.valid_from ? formatTimestamp(row.valid_from, language, timeZone) : "—"} →{" "}
                  {row.valid_to ? formatTimestamp(row.valid_to, language, timeZone) : "—"}
                </td>
                <td className="py-2">
                  {t(`workOrders.safety.permitStatuses.${row.status}`)}
                  {row.issued_by_name && ` · ${row.issued_by_name}`}
                </td>
                <td className="py-2 text-right">
                  {row.status === "DRAFT" &&
                    canIssue &&
                    !["CLOSED", "CANCELLED"].includes(workOrder.base_state) && (
                      <Button size="sm" variant="outline" onClick={() => run(row.id, "issue")}>
                        {t("workOrders.safety.issue")}
                      </Button>
                    )}
                  {row.status === "ISSUED" && canWrite && (
                    <Button size="sm" variant="outline" onClick={() => run(row.id, "close")}>
                      {t("workOrders.safety.closePermit")}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {canWrite && (
        <form onSubmit={onSubmit} noValidate className="grid items-end gap-3 sm:grid-cols-5">
          <Field id="permit-type" label={t("workOrders.safety.permitType")}>
            <NativeSelect
              id="permit-type"
              className="w-full"
              value={type}
              onChange={(event) => setType(event.target.value as (typeof PERMIT_TYPES)[number])}
            >
              {PERMIT_TYPES.map((value) => (
                <NativeSelectOption key={value} value={value}>
                  {t(`workOrders.safety.permitTypes.${value}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="permit-number" label={t("workOrders.safety.number")}>
            <Input id="permit-number" value={number} onChange={(e) => setNumber(e.target.value)} />
          </Field>
          <Field id="permit-from" label={t("workOrders.safety.validFrom")}>
            <Input
              id="permit-from"
              type="datetime-local"
              value={from}
              onChange={(e) => setFrom(e.target.value)}
            />
          </Field>
          <Field id="permit-to" label={t("workOrders.safety.validTo")}>
            <Input
              id="permit-to"
              type="datetime-local"
              value={to}
              onChange={(e) => setTo(e.target.value)}
            />
          </Field>
          <Button type="submit" variant="outline" disabled={add.isPending}>
            {t("workOrders.safety.addPermit")}
          </Button>
        </form>
      )}
    </>
  );
}

function LotoSection({
  workOrder,
  phase,
  canWrite,
}: {
  workOrder: WorkOrder;
  phase: "LOCK" | "UNLOCK";
  canWrite: boolean;
}) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const { data: steps = [] } = useLotoSteps(workOrder.id);
  const action = useLotoAction(workOrder.id);
  const add = useAddLotoStep(workOrder.id);
  const [point, setPoint] = useState("");
  const [energy, setEnergy] = useState<(typeof ENERGIES)[number]>("ELECTRICAL");
  const [instruction, setInstruction] = useState("");
  const rows = steps.filter((step) => step.phase === phase);
  const locksDone = steps.filter((step) => step.phase === "LOCK").every((step) => step.done_at);
  const canDo = (step: LotoStep) =>
    canWrite &&
    (phase === "LOCK" || (workOrder.base_state === "IN_PROGRESS" && locksDone)) &&
    !step.done_at;
  const title = t(phase === "LOCK" ? "workOrders.safety.lock" : "workOrders.safety.unlock");
  const prefix = phase === "LOCK" ? "lock" : "unlock";

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!point.trim()) return;
    try {
      await add.mutateAsync({
        phase,
        isolation_point: point.trim(),
        energy_type: energy,
        instruction: instruction.trim(),
      });
      setPoint("");
      setInstruction("");
    } catch (error) {
      failed(error, t("common.unexpectedError"));
    }
  }

  const run = (stepId: string, kind: "complete" | "verify" | "delete") =>
    action
      .mutateAsync({ stepId, action: kind })
      .catch((e) => failed(e, t("common.unexpectedError")));

  return (
    <section aria-label={title} className="grid gap-2">
      <h2 className="text-lg font-semibold">{title}</h2>
      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("workOrders.safety.noStep")}</p>
      ) : (
        <ol className="grid gap-2">
          {rows.map((step) => (
            <li
              key={step.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-2 text-sm"
            >
              <div className="grid gap-0.5">
                <p className="font-medium">
                  {step.sequence}. {step.isolation_point}{" "}
                  <span className="text-muted-foreground">
                    · {t(`workOrders.safety.energies.${step.energy_type}`)}
                  </span>
                  {step.safety_point_code && step.floor_plan && (
                    <>
                      {" · "}
                      <Link
                        to="/floor-plans"
                        search={{ plan: step.floor_plan }}
                        className="font-mono text-primary underline-offset-2 hover:underline"
                        title={t("floorPlans.seeOnPlan")}
                      >
                        {step.safety_point_code}
                      </Link>
                    </>
                  )}
                </p>
                {step.instruction && <p className="text-muted-foreground">{step.instruction}</p>}
                {step.done_at && (
                  <p className="text-xs text-green-700 dark:text-green-400">
                    {t("workOrders.safety.doneBy", {
                      name: step.done_by_name ?? "—",
                      at: formatTimestamp(step.done_at, language, timeZone),
                    })}
                    {step.verified_by_name &&
                      ` · ${t("workOrders.safety.verifiedBy", { name: step.verified_by_name })}`}
                  </p>
                )}
              </div>
              {canWrite && (
                <div className="flex gap-1">
                  <Button
                    size="sm"
                    disabled={!canDo(step)}
                    aria-label={t("workOrders.safety.doneOf", { point: step.isolation_point })}
                    onClick={() => run(step.id, "complete")}
                  >
                    {t("workOrders.safety.done")}
                  </Button>
                  {step.done_at && !step.verified_at && (
                    <Button size="sm" variant="outline" onClick={() => run(step.id, "verify")}>
                      {t("workOrders.safety.verify")}
                    </Button>
                  )}
                  {!step.done_at && (
                    <Button size="sm" variant="ghost" onClick={() => run(step.id, "delete")}>
                      {t("common.delete")}
                    </Button>
                  )}
                </div>
              )}
            </li>
          ))}
        </ol>
      )}
      {canWrite && (
        <form onSubmit={onSubmit} noValidate className="grid items-end gap-3 sm:grid-cols-4">
          <Field id={`${prefix}-point`} label={t("workOrders.safety.isolationPoint")}>
            <Input
              id={`${prefix}-point`}
              value={point}
              onChange={(e) => setPoint(e.target.value)}
            />
          </Field>
          <Field id={`${prefix}-energy`} label={t("workOrders.safety.energy")}>
            <NativeSelect
              id={`${prefix}-energy`}
              className="w-full"
              value={energy}
              onChange={(e) => setEnergy(e.target.value as (typeof ENERGIES)[number])}
            >
              {ENERGIES.map((value) => (
                <NativeSelectOption key={value} value={value}>
                  {t(`workOrders.safety.energies.${value}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id={`${prefix}-instruction`} label={t("workOrders.safety.instruction")}>
            <Input
              id={`${prefix}-instruction`}
              value={instruction}
              onChange={(e) => setInstruction(e.target.value)}
            />
          </Field>
          <Button type="submit" variant="outline" disabled={!point.trim() || add.isPending}>
            {t("workOrders.safety.addStep")}
          </Button>
        </form>
      )}
    </section>
  );
}

/** Lot 23.2 : incidents et presque-accidents déclarés sur l'OT. */
function WorkOrderIncidents({ workOrder }: { workOrder: WorkOrder }) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const canRead = hasPerm(me, "work.view_safetyincident", workOrder.site);
  const canDeclare = hasPerm(me, "work.add_safetyincident", workOrder.site);
  const { data } = useIncidents({ workOrder: workOrder.id }, canRead);
  const [declaring, setDeclaring] = useState(false);
  if (!canRead) return null;
  return (
    <section aria-label={t("incidents.onWorkOrder")} className="grid gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">{t("incidents.onWorkOrder")}</h2>
        {canDeclare && (
          <Button size="sm" variant="outline" onClick={() => setDeclaring(true)}>
            {t("incidents.declare")}
          </Button>
        )}
      </div>
      <IncidentsTable rows={data?.results ?? []} label={t("incidents.onWorkOrder")} />
      {declaring && (
        <DeclareIncidentDialog
          workOrder={{ id: workOrder.id, site: workOrder.site, code: workOrder.code }}
          onClose={() => setDeclaring(false)}
        />
      )}
    </section>
  );
}
