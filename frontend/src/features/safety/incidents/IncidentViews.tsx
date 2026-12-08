import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { useEmployeeOptions } from "@/features/employees/api";
import { errorMessage } from "@/features/purchasing/messages";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useDeclareIncident, useIncidentActions, type SafetyIncident } from "./api";

const STATUS_TONE: Record<string, string> = {
  OPEN: "bg-amber-100 text-amber-900",
  ANALYSED: "bg-sky-100 text-sky-900",
  CLOSED: "bg-emerald-100 text-emerald-900",
};

export function IncidentStatusBadge({ status }: { status: string }) {
  const { t } = useTranslation();
  return (
    <Badge variant="outline" className={`border-transparent ${STATUS_TONE[status] ?? ""}`}>
      {t(`incidents.statuses.${status}`)}
    </Badge>
  );
}

function localNow(): string {
  const now = new Date();
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
  return now.toISOString().slice(0, 16);
}

/** Tableau des incidents (OT, fiche personnel, page Incidents) ; clic : la fiche. */
export function IncidentsTable({ rows, label }: { rows: SafetyIncident[]; label: string }) {
  const { t, i18n } = useTranslation();
  const [open, setOpen] = useState<SafetyIncident | null>(null);
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("incidents.none")}</p>;
  }
  return (
    <>
      <table className="w-full text-sm" aria-label={label}>
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            <th className="py-2 pr-3 font-medium">{t("incidents.code")}</th>
            <th className="py-2 pr-3 font-medium">{t("incidents.type")}</th>
            <th className="py-2 pr-3 font-medium">{t("incidents.severity")}</th>
            <th className="py-2 pr-3 font-medium">{t("incidents.occurredAt")}</th>
            <th className="py-2 pr-3 font-medium">{t("incidents.where")}</th>
            <th className="py-2 font-medium">{t("incidents.status")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="border-b align-top">
              <td className="py-2 pr-3">
                <button
                  type="button"
                  className="font-mono underline-offset-2 hover:underline"
                  onClick={() => setOpen(row)}
                >
                  {row.code}
                </button>
              </td>
              <td className="py-2 pr-3">{t(`incidents.types.${row.incident_type}`)}</td>
              <td className="py-2 pr-3">{t(`incidents.severities.${row.severity}`)}</td>
              <td className="py-2 pr-3">
                {new Date(row.occurred_at).toLocaleString(i18n.resolvedLanguage ?? "fr")}
              </td>
              <td className="py-2 pr-3">
                {row.work_order_code ?? row.asset_code ?? row.site_code}
              </td>
              <td className="py-2">
                <IncidentStatusBadge status={row.status ?? "OPEN"} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {open && <IncidentDialog incident={open} onClose={() => setOpen(null)} />}
    </>
  );
}

/** Fiche d'un incident : faits, analyse (causes, actions correctives), clôture. */
export function IncidentDialog({
  incident,
  onClose,
}: {
  incident: SafetyIncident;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const canManage = hasPerm(me, "work.change_safetyincident", incident.site);
  const actions = useIncidentActions(incident.id);
  const [causes, setCauses] = useState(incident.causes ?? "");
  const [corrective, setCorrective] = useState(incident.corrective_actions ?? "");
  const [error, setError] = useState<string | null>(null);
  const status = incident.status ?? "OPEN";

  async function run(action: () => Promise<unknown>, done: string) {
    setError(null);
    try {
      await action();
      toast.success(done);
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>
            {incident.code} · {t(`incidents.types.${incident.incident_type}`)}
          </DialogTitle>
        </DialogHeader>
        <div className="grid gap-1 text-sm">
          <p className="flex flex-wrap items-center gap-2">
            <IncidentStatusBadge status={status} />
            {t(`incidents.severities.${incident.severity}`)} · {incident.site_code}
            {incident.work_order && incident.work_order_code && (
              <Link
                to="/work-orders/$workOrderId"
                params={{ workOrderId: incident.work_order }}
                className="underline-offset-2 hover:underline"
              >
                {incident.work_order_code}
              </Link>
            )}
          </p>
          <p className="whitespace-pre-line">{incident.description}</p>
          {incident.immediate_actions && (
            <p className="text-muted-foreground">
              {t("incidents.immediateActions")} : {incident.immediate_actions}
            </p>
          )}
          {(incident.involved_names ?? []).length > 0 && (
            <p>
              {t("incidents.involved")} : {(incident.involved_names ?? []).join(", ")}
            </p>
          )}
          <p className="text-xs text-muted-foreground">
            {t("incidents.declaredBy", { name: incident.declared_by_name })}
          </p>
        </div>
        <Field id="incident-causes" label={t("incidents.causes")}>
          <Textarea
            id="incident-causes"
            rows={2}
            value={causes}
            disabled={!canManage || status === "CLOSED"}
            onChange={(event) => setCauses(event.target.value)}
          />
        </Field>
        <Field id="incident-corrective" label={t("incidents.correctiveActions")}>
          <Textarea
            id="incident-corrective"
            rows={2}
            value={corrective}
            disabled={!canManage || status === "CLOSED"}
            onChange={(event) => setCorrective(event.target.value)}
          />
        </Field>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            {t("common.close")}
          </Button>
          {canManage && status !== "CLOSED" && (
            <Button
              variant="outline"
              onClick={() =>
                void run(
                  () => actions.analyse.mutateAsync({ causes, corrective_actions: corrective }),
                  t("incidents.analysed"),
                )
              }
            >
              {t("incidents.analyse")}
            </Button>
          )}
          {canManage && status === "ANALYSED" && (
            <Button
              onClick={() =>
                void run(() => actions.close.mutateAsync(undefined), t("incidents.closed"))
              }
            >
              {t("incidents.close")}
            </Button>
          )}
          {canManage && status === "CLOSED" && (
            <Button
              variant="outline"
              onClick={() =>
                void run(() => actions.reopen.mutateAsync(undefined), t("incidents.reopened"))
              }
            >
              {t("incidents.reopen")}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Déclarer un incident ou un presque-accident (depuis un OT : site et équipement repris). */
export function DeclareIncidentDialog({
  workOrder,
  onClose,
}: {
  workOrder: { id: string; site: string; code: string };
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const declare = useDeclareIncident();
  const { data: people = [] } = useEmployeeOptions(workOrder.site);
  const [form, setForm] = useState({
    incident_type: "NEAR_MISS" as "NEAR_MISS" | "INCIDENT",
    severity: "MEDIUM" as "LOW" | "MEDIUM" | "HIGH",
    occurred_at: localNow(),
    description: "",
    immediate_actions: "",
  });
  const [involved, setInvolved] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setError(null);
    if (!form.description.trim()) {
      setError(t("validation.required"));
      return;
    }
    try {
      await declare.mutateAsync({
        work_order: workOrder.id,
        incident_type: form.incident_type,
        severity: form.severity,
        occurred_at: new Date(form.occurred_at).toISOString(),
        description: form.description,
        immediate_actions: form.immediate_actions,
        involved,
      });
      toast.success(t("incidents.declared"));
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t("incidents.declareTitle", { code: workOrder.code })}</DialogTitle>
        </DialogHeader>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field id="incident-type" label={t("incidents.type")}>
            <NativeSelect
              id="incident-type"
              className="w-full"
              value={form.incident_type}
              onChange={(event) =>
                setForm({ ...form, incident_type: event.target.value as typeof form.incident_type })
              }
            >
              {(["NEAR_MISS", "INCIDENT"] as const).map((value) => (
                <NativeSelectOption key={value} value={value}>
                  {t(`incidents.types.${value}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="incident-severity" label={t("incidents.severity")}>
            <NativeSelect
              id="incident-severity"
              className="w-full"
              value={form.severity}
              onChange={(event) =>
                setForm({ ...form, severity: event.target.value as typeof form.severity })
              }
            >
              {(["LOW", "MEDIUM", "HIGH"] as const).map((value) => (
                <NativeSelectOption key={value} value={value}>
                  {t(`incidents.severities.${value}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="incident-at" label={t("incidents.occurredAt")}>
            <Input
              id="incident-at"
              type="datetime-local"
              value={form.occurred_at}
              onChange={(event) => setForm({ ...form, occurred_at: event.target.value })}
            />
          </Field>
        </div>
        <Field
          id="incident-description"
          label={t("incidents.description")}
          hint={t("incidents.noMedical")}
        >
          <Textarea
            id="incident-description"
            rows={3}
            value={form.description}
            onChange={(event) => setForm({ ...form, description: event.target.value })}
          />
        </Field>
        <Field id="incident-immediate" label={t("incidents.immediateActions")}>
          <Textarea
            id="incident-immediate"
            rows={2}
            value={form.immediate_actions}
            onChange={(event) => setForm({ ...form, immediate_actions: event.target.value })}
          />
        </Field>
        <fieldset className="grid gap-1 text-sm">
          <legend className="mb-1 font-medium">{t("incidents.involved")}</legend>
          <div className="flex max-h-32 flex-wrap gap-3 overflow-y-auto">
            {people.map((person) => (
              <label key={person.id} className="flex items-center gap-1">
                <input
                  type="checkbox"
                  checked={involved.includes(person.id)}
                  onChange={(event) =>
                    setInvolved((ids) =>
                      event.target.checked
                        ? [...ids, person.id]
                        : ids.filter((value) => value !== person.id),
                    )
                  }
                />
                {person.full_name}
              </label>
            ))}
          </div>
        </fieldset>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button disabled={declare.isPending} onClick={() => void submit()}>
            {t("incidents.declare")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
