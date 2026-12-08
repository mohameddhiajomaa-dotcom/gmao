import { Link } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { AssetPicker, type AssetOption } from "@/features/assets/AssetPicker";
import { useEmployeeOptions } from "@/features/employees/api";
import { useTeams } from "@/features/teams/api";
import { isApiError } from "@/lib/api/errors";
import { useLookupOptions, useWorkOrders, type WorkOrder } from "./api";
import { StatusBadge } from "./labels";
import { useUpdateWorkOrder } from "./sheet-api";
import { WorkOrderCreateDialog } from "./WorkOrderCreateDialog";

/** « 2026-11-09T07:00:00Z » → valeur d'un champ datetime-local (heure locale). */
function toLocalInput(value: string | null | undefined): string {
  if (!value) return "";
  const date = new Date(value);
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

function fromLocalInput(value: string): string | null {
  return value ? new Date(value).toISOString() : null;
}

/** Onglet Général : lecture seule sans le droit de modifier l'OT (ou OT clôturé). */
export function GeneralTab({ workOrder }: { workOrder: WorkOrder }) {
  const { t } = useTranslation();
  const update = useUpdateWorkOrder(workOrder.id);
  const { data: types = [] } = useLookupOptions("wo_type");
  const { data: teams = [] } = useTeams(workOrder.site);
  const { data: employees = [] } = useEmployeeOptions(workOrder.site);
  const { data: children } = useWorkOrders({ parent: workOrder.id, pageSize: 50 });
  const canEdit = workOrder.can_change;
  const [asset, setAsset] = useState<AssetOption | null>(
    workOrder.asset
      ? { id: workOrder.asset, code: workOrder.asset_code ?? "", name: workOrder.asset_name ?? "" }
      : null,
  );
  const [title, setTitle] = useState(workOrder.title);
  const [description, setDescription] = useState(workOrder.description ?? "");
  const [woType, setWoType] = useState(workOrder.wo_type);
  const [priority, setPriority] = useState(String(workOrder.priority ?? 3));
  const [team, setTeam] = useState(workOrder.team ?? "");
  const [lead, setLead] = useState(workOrder.lead_employee ?? "");
  const [plannedStart, setPlannedStart] = useState(toLocalInput(workOrder.planned_start));
  const [plannedEnd, setPlannedEnd] = useState(toLocalInput(workOrder.planned_end));
  const [dueDate, setDueDate] = useState(toLocalInput(workOrder.due_date));
  const [hours, setHours] = useState(workOrder.estimated_hours ?? "");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [creatingChild, setCreatingChild] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setErrors({});
    try {
      await update.mutateAsync({
        version: workOrder.version,
        title: title.trim(),
        description: description.trim(),
        wo_type: woType,
        priority: Number(priority),
        asset: asset?.id ?? workOrder.asset ?? null,
        team: team || null,
        lead_employee: lead || null,
        planned_start: fromLocalInput(plannedStart),
        planned_end: fromLocalInput(plannedEnd),
        due_date: fromLocalInput(dueDate),
        estimated_hours: hours === "" ? null : String(hours).replace(",", "."),
      });
      toast.success(t("workOrders.saved"));
    } catch (error) {
      if (isApiError(error) && error.code === "stale_version") {
        toast.error(t("workOrders.staleVersion"));
        return;
      }
      if (isApiError(error)) {
        setErrors(
          Object.fromEntries(
            Object.entries(error.errors ?? {}).map(([field, messages]) => [
              field,
              String((messages as string[])[0]),
            ]),
          ),
        );
        if (Object.keys(error.errors ?? {}).length === 0) toast.error(error.detail);
      } else {
        toast.error(t("common.unexpectedError"));
      }
    }
  }

  const disabled = !canEdit;
  const dateField = (id: string, label: string, value: string, set: (v: string) => void) => (
    <Field id={id} label={label}>
      <Input
        id={id}
        type="datetime-local"
        disabled={disabled}
        value={value}
        onChange={(event) => set(event.target.value)}
      />
    </Field>
  );

  return (
    <div className="grid gap-6">
      <form onSubmit={onSubmit} noValidate className="grid max-w-5xl gap-4">
        <div className="grid gap-1">
          <AssetPicker
            id="general-asset"
            value={asset}
            onChange={setAsset}
            siteId={workOrder.site}
            disabled={disabled}
          />
          {errors.asset && <p className="text-sm text-destructive">{errors.asset}</p>}
        </div>
        <Field id="general-title" label={t("workOrders.titleField")} error={errors.title}>
          <Input
            id="general-title"
            maxLength={200}
            disabled={disabled}
            value={title}
            onChange={(event) => setTitle(event.target.value)}
          />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Field id="general-type" label={t("workOrders.type")} error={errors.wo_type}>
            <NativeSelect
              id="general-type"
              className="w-full"
              disabled={disabled}
              value={woType}
              onChange={(event) => setWoType(event.target.value)}
            >
              {types.map((type) => (
                <NativeSelectOption key={type.id} value={type.id}>
                  {type.label_fr}
                </NativeSelectOption>
              ))}
              {!types.some((type) => type.id === woType) && (
                <NativeSelectOption value={woType}>{workOrder.wo_type_label}</NativeSelectOption>
              )}
            </NativeSelect>
          </Field>
          <Field id="general-priority" label={t("workOrders.priority")}>
            <NativeSelect
              id="general-priority"
              className="w-full"
              disabled={disabled}
              value={priority}
              onChange={(event) => setPriority(event.target.value)}
            >
              {[1, 2, 3, 4, 5].map((value) => (
                <NativeSelectOption key={value} value={String(value)}>
                  {t(`workOrders.priorities.${value}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="general-team" label={t("workOrders.team")} error={errors.team}>
            <NativeSelect
              id="general-team"
              className="w-full"
              disabled={disabled}
              value={team}
              onChange={(event) => setTeam(event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {teams.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {row.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="general-lead" label={t("workOrders.lead")} error={errors.lead_employee}>
            <NativeSelect
              id="general-lead"
              className="w-full"
              disabled={disabled}
              value={lead}
              onChange={(event) => setLead(event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {employees.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {row.full_name}
                </NativeSelectOption>
              ))}
              {lead && !employees.some((row) => row.id === lead) && (
                <NativeSelectOption value={lead}>{workOrder.lead_employee_name}</NativeSelectOption>
              )}
            </NativeSelect>
          </Field>
          {dateField(
            "general-planned-start",
            t("workOrders.plannedStart"),
            plannedStart,
            setPlannedStart,
          )}
          {dateField("general-planned-end", t("workOrders.plannedEnd"), plannedEnd, setPlannedEnd)}
          {dateField("general-due", t("workOrders.dueDate"), dueDate, setDueDate)}
          <Field
            id="general-hours"
            label={t("workOrders.estimatedHours")}
            error={errors.estimated_hours}
          >
            <Input
              id="general-hours"
              inputMode="decimal"
              disabled={disabled}
              value={hours}
              onChange={(event) => setHours(event.target.value)}
            />
          </Field>
        </div>
        <Field id="general-description" label={t("workOrders.description")}>
          <Textarea
            id="general-description"
            rows={4}
            disabled={disabled}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </Field>
        {errors.planned_end && <p className="text-sm text-destructive">{errors.planned_end}</p>}
        {canEdit && (
          <div>
            <Button type="submit" disabled={update.isPending}>
              {t("common.save")}
            </Button>
          </div>
        )}
      </form>
      <section className="grid gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold">
            {workOrder.parent_code
              ? t("workOrders.parentIs", { code: workOrder.parent_code })
              : t("workOrders.children")}
          </h2>
          {canEdit && !workOrder.parent && (
            <Button variant="outline" size="sm" onClick={() => setCreatingChild(true)}>
              {t("workOrders.newChildButton")}
            </Button>
          )}
        </div>
        {workOrder.parent ? (
          <Link
            to="/work-orders/$workOrderId"
            params={{ workOrderId: workOrder.parent }}
            className="font-mono text-sm hover:underline"
          >
            {workOrder.parent_code}
          </Link>
        ) : (children?.results.length ?? 0) === 0 ? (
          <p className="text-sm text-muted-foreground">{t("workOrders.noChildren")}</p>
        ) : (
          <ul className="grid gap-1 text-sm">
            {children?.results.map((child) => (
              <li key={child.id} className="flex flex-wrap items-center gap-2">
                <Link
                  to="/work-orders/$workOrderId"
                  params={{ workOrderId: child.id }}
                  className="font-mono hover:underline"
                >
                  {child.code}
                </Link>
                {child.title}
                <StatusBadge status={child.status} />
              </li>
            ))}
          </ul>
        )}
      </section>
      {creatingChild && (
        <WorkOrderCreateDialog parent={workOrder} onOpenChange={setCreatingChild} />
      )}
    </div>
  );
}
