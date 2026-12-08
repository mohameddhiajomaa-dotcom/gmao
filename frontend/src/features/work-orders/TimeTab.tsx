import { useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { formatTimestamp } from "@/features/audit/format";
import { useEmployeeOptions, useMyEmployee } from "@/features/employees/api";
import { isApiError } from "@/lib/api/errors";
import { useMe } from "@/lib/auth/session";
import { formatCost, toDecimal } from "@/lib/format";
import type { WorkOrder } from "./api";
import {
  useAddTimeEntry,
  useDeleteTimeEntry,
  useSaveDowntime,
  useTimeEntries,
  useTimer,
} from "./resources-api";

function toLocalInput(value: string | null | undefined): string {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

function elapsed(from: string, now: number): string {
  const seconds = Math.max(0, Math.floor((now - new Date(from).getTime()) / 1000));
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const rest = seconds % 60;
  return [hours, minutes, rest].map((part) => String(part).padStart(2, "0")).join(":");
}

/** Temps passé (chronomètre ou saisie, SPEC 9.10) et arrêt de production (SPEC 6). */
export function TimeTab({ workOrder }: { workOrder: WorkOrder }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const { data: entries = [] } = useTimeEntries(workOrder.id);
  const { data: myEmployee } = useMyEmployee(workOrder.can_execute);
  const remove = useDeleteTimeEntry(workOrder.id);
  const canExecute = workOrder.can_execute;
  const mine = myEmployee
    ? entries.find((entry) => entry.is_running && entry.employee === myEmployee.id)
    : undefined;

  return (
    <div className="grid max-w-5xl gap-8">
      {canExecute && myEmployee && (
        <TimerBlock
          workOrder={workOrder}
          running={mine?.started_at ?? null}
          hasHistory={entries.some((entry) => entry.employee === myEmployee.id)}
        />
      )}
      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("workOrders.time.entries")}</h2>
        {entries.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("workOrders.time.noEntries")}</p>
        ) : (
          <table className="w-full text-sm">
            <thead className="text-left text-muted-foreground">
              <tr>
                <th className="py-1 font-medium">{t("workOrders.time.employee")}</th>
                <th className="py-1 font-medium">{t("workOrders.time.start")}</th>
                <th className="py-1 font-medium">{t("workOrders.time.hours")}</th>
                <th className="py-1 font-medium">{t("workOrders.time.origin")}</th>
                {workOrder.labor_cost_visible && (
                  <th className="py-1 font-medium">{t("workOrders.time.cost")}</th>
                )}
                <th />
              </tr>
            </thead>
            <tbody>
              {entries.map((entry) => (
                <tr key={entry.id} className="border-t">
                  <td className="py-2">{entry.employee_name}</td>
                  <td className="py-2">{formatTimestamp(entry.started_at, language, timeZone)}</td>
                  <td className="py-2">
                    {entry.is_running
                      ? t("workOrders.time.running")
                      : Number(entry.hours).toLocaleString(language)}
                  </td>
                  <td className="py-2">{t(`workOrders.time.origins.${entry.origin}`)}</td>
                  {workOrder.labor_cost_visible && (
                    <td className="py-2 font-mono">
                      {entry.cost
                        ? formatCost(entry.cost, language)
                        : entry.is_running
                          ? ""
                          : t("workOrders.costUndefined")}
                      {entry.cost && entry.rate_basis === "STANDARD" && (
                        <Badge variant="outline" className="ml-2 font-sans">
                          {t("workOrders.costs.basis.STANDARD")}
                        </Badge>
                      )}
                    </td>
                  )}
                  <td className="py-2 text-right">
                    {canExecute && !entry.is_running && (
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() =>
                          remove
                            .mutateAsync(entry.id)
                            .catch((error) =>
                              toast.error(
                                isApiError(error) ? error.detail : t("common.unexpectedError"),
                              ),
                            )
                        }
                      >
                        {t("common.delete")}
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      {canExecute && workOrder.actual_start && <ManualEntry workOrder={workOrder} />}
      <Downtime workOrder={workOrder} />
    </div>
  );
}

function TimerBlock({
  workOrder,
  running,
  hasHistory,
}: {
  workOrder: WorkOrder;
  running: string | null;
  hasHistory: boolean;
}) {
  const { t } = useTranslation();
  const timer = useTimer(workOrder.id);
  const [now, setNow] = useState(() => Date.now());
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!running) return;
    const tick = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(tick);
  }, [running]);

  async function act(action: "start" | "stop") {
    setError(null);
    try {
      await timer.mutateAsync(action);
    } catch (failure) {
      setError(isApiError(failure) ? failure.detail : t("common.unexpectedError"));
    }
  }

  const inProgress = workOrder.base_state === "IN_PROGRESS";
  return (
    <section className="grid gap-2">
      <h2 className="text-lg font-semibold">{t("workOrders.time.timer")}</h2>
      <div className="flex flex-wrap items-center gap-3">
        {running ? (
          <>
            <span className="font-mono text-2xl" aria-live="off">
              {elapsed(running, now)}
            </span>
            <Button variant="outline" disabled={timer.isPending} onClick={() => act("stop")}>
              {t("workOrders.time.pause")}
            </Button>
            <Button disabled={timer.isPending} onClick={() => act("stop")}>
              {t("workOrders.time.stop")}
            </Button>
          </>
        ) : (
          <Button disabled={!inProgress || timer.isPending} onClick={() => act("start")}>
            {hasHistory ? t("workOrders.time.resumeTimer") : t("workOrders.time.startTimer")}
          </Button>
        )}
        {!inProgress && !running && (
          <span className="text-sm text-muted-foreground">{t("workOrders.time.startFirst")}</span>
        )}
      </div>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </section>
  );
}

function ManualEntry({ workOrder }: { workOrder: WorkOrder }) {
  const { t } = useTranslation();
  const add = useAddTimeEntry(workOrder.id);
  const { data: employees = [] } = useEmployeeOptions(workOrder.site);
  const [employee, setEmployee] = useState("");
  const [start, setStart] = useState("");
  const [hours, setHours] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!employee || !start || !hours.trim()) {
      setError(t("workOrders.time.allRequired"));
      return;
    }
    setError(null);
    try {
      await add.mutateAsync({
        employee,
        started_at: new Date(start).toISOString(),
        hours: toDecimal(hours),
      });
      setHours("");
    } catch (failure) {
      if (isApiError(failure)) {
        const first = Object.values(failure.errors ?? {})[0] as string[] | undefined;
        setError(first?.[0] ?? failure.detail);
      } else {
        setError(t("common.unexpectedError"));
      }
    }
  }

  return (
    <section aria-label={t("workOrders.time.manual")} className="grid gap-2">
      <h2 className="text-lg font-semibold">{t("workOrders.time.manual")}</h2>
      <form onSubmit={onSubmit} noValidate className="grid items-end gap-3 sm:grid-cols-4">
        <Field id="entry-employee" label={t("workOrders.time.employee")}>
          <NativeSelect
            id="entry-employee"
            className="w-full"
            value={employee}
            onChange={(event) => setEmployee(event.target.value)}
          >
            <NativeSelectOption value="">—</NativeSelectOption>
            {employees.map((row) => (
              <NativeSelectOption key={row.id} value={row.id}>
                {row.full_name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field id="entry-start" label={t("workOrders.time.start")}>
          <Input
            id="entry-start"
            type="datetime-local"
            value={start}
            onChange={(event) => setStart(event.target.value)}
          />
        </Field>
        <Field id="entry-hours" label={t("workOrders.time.hours")}>
          <Input
            id="entry-hours"
            inputMode="decimal"
            value={hours}
            onChange={(event) => setHours(event.target.value)}
          />
        </Field>
        <Button type="submit" variant="outline" disabled={add.isPending}>
          {t("workOrders.time.addHours")}
        </Button>
        {error && <p className="text-sm text-destructive sm:col-span-4">{error}</p>}
      </form>
    </section>
  );
}

function Downtime({ workOrder }: { workOrder: WorkOrder }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const save = useSaveDowntime(workOrder.id);
  const canEdit = workOrder.can_change || workOrder.can_execute;
  const [stopped, setStopped] = useState(Boolean(workOrder.production_stopped));
  const [start, setStart] = useState(toLocalInput(workOrder.downtime_start));
  const [end, setEnd] = useState(toLocalInput(workOrder.downtime_end));
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await save.mutateAsync({
        production_stopped: stopped,
        downtime_start: stopped && start ? new Date(start).toISOString() : null,
        downtime_end: stopped && end ? new Date(end).toISOString() : null,
      });
      toast.success(t("workOrders.saved"));
    } catch (failure) {
      if (isApiError(failure)) {
        const first = Object.values(failure.errors ?? {})[0] as string[] | undefined;
        setError(first?.[0] ?? failure.detail);
      } else {
        setError(t("common.unexpectedError"));
      }
    }
  }

  const hours = workOrder.downtime_hours;
  const rate = workOrder.downtime_cost_per_hour;
  return (
    <section className="grid gap-2">
      <h2 className="text-lg font-semibold">{t("workOrders.time.downtime")}</h2>
      <form onSubmit={onSubmit} noValidate className="grid items-end gap-3 sm:grid-cols-4">
        <div className="flex items-center gap-2 pb-2">
          <Checkbox
            id="downtime-stopped"
            checked={stopped}
            disabled={!canEdit}
            onCheckedChange={(checked) => setStopped(checked === true)}
          />
          <Label htmlFor="downtime-stopped">{t("workOrders.productionStopped")}</Label>
        </div>
        <Field id="downtime-start" label={t("workOrders.time.downtimeStart")}>
          <Input
            id="downtime-start"
            type="datetime-local"
            disabled={!canEdit || !stopped}
            value={start}
            onChange={(event) => setStart(event.target.value)}
          />
        </Field>
        <Field id="downtime-end" label={t("workOrders.time.downtimeEnd")}>
          <Input
            id="downtime-end"
            type="datetime-local"
            disabled={!canEdit || !stopped}
            value={end}
            onChange={(event) => setEnd(event.target.value)}
          />
        </Field>
        {canEdit && (
          <Button type="submit" variant="outline" disabled={save.isPending}>
            {t("workOrders.time.saveDowntime")}
          </Button>
        )}
        {error && <p className="text-sm text-destructive sm:col-span-4">{error}</p>}
      </form>
      {hours !== null && hours !== undefined && (
        <p className="text-sm">
          {rate && workOrder.production_loss
            ? t("workOrders.time.downtimeCost", {
                hours: Number(hours).toLocaleString(language),
                rate: formatCost(rate, language),
                amount: formatCost(workOrder.production_loss, language),
              })
            : t("workOrders.time.downtimeHours", {
                hours: Number(hours).toLocaleString(language),
              })}
        </p>
      )}
    </section>
  );
}
