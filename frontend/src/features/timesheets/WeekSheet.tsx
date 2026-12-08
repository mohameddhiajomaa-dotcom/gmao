import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/features/purchasing/messages";
import { formatDay } from "@/lib/format";
import { useOpenTimesheet, useTimesheetActions, type WeekView } from "./api";
import { formatHours, toHours } from "./hours";
import { WeekBars, WeekTiles } from "./WeekVisuals";

type LineKind = "TRAINING" | "MEETING" | "TRAVEL" | "OTHER";
const KINDS: LineKind[] = ["TRAINING", "MEETING", "TRAVEL", "OTHER"];
const STATUS_TONE: Record<string, string> = {
  DRAFT: "bg-muted text-muted-foreground",
  SUBMITTED: "bg-sky-100 text-sky-900",
  VALIDATED: "bg-emerald-100 text-emerald-900",
  REJECTED: "bg-red-100 text-red-900",
};

export function TimesheetStatusBadge({ status }: { status: string }) {
  const { t } = useTranslation();
  return (
    <Badge variant="outline" className={`border-transparent ${STATUS_TONE[status] ?? ""}`}>
      {t(`timesheets.statuses.${status}`)}
    </Badge>
  );
}

const hours = (value: string | number) => formatHours(value);

/** Heures d'une cellule : « 0 h » discret (refonte 3). */
function HoursCell({ value, className }: { value: string | number; className?: string }) {
  return (
    <span className={toHours(value) === 0 ? "text-muted-foreground/70" : className}>
      {formatHours(value)}
    </span>
  );
}

/** Une semaine : pointages d'OT (lecture seule), temps hors OT, poste, dépassement ; actions
 * selon les droits (remplir et soumettre la sienne ; valider, refuser, rouvrir). */
export function WeekSheet({ view, onDone }: { view: WeekView; onDone?: () => void }) {
  const { t, i18n } = useTranslation();
  const actions = useTimesheetActions();
  const open = useOpenTimesheet();
  const sheet = view.timesheet;
  const status = sheet?.status ?? "DRAFT";
  const editable = view.can_fill && (status === "DRAFT" || status === "REJECTED");
  const [day, setDay] = useState(view.week.week_start);
  const [kind, setKind] = useState<LineKind>("MEETING");
  const [amount, setAmount] = useState("");
  const [comment, setComment] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<unknown>, done: string, finish = false) {
    setError(null);
    try {
      await action();
      toast.success(done);
      if (finish) onDone?.();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  async function sheetId(): Promise<string> {
    return sheet?.id ?? (await open.mutateAsync(view.week.week_start)).id;
  }

  const week = view.week;
  return (
    <div className="grid gap-3">
      <p className="flex flex-wrap items-center gap-2 text-sm">
        <TimesheetStatusBadge status={status} />
        {view.employee_name} ·{" "}
        {t("timesheets.weekOf", { day: formatDay(week.week_start, i18n.language) })}
      </p>
      {status === "REJECTED" && sheet?.comment && (
        <p role="status" className="rounded-md bg-red-50 p-2 text-sm text-red-900">
          {t("timesheets.rejectedBecause", { reason: sheet.comment })}
        </p>
      )}
      <WeekTiles week={week} />
      <WeekBars days={week.days} />
      <div className="overflow-x-auto rounded-lg border bg-card px-3">
        <table className="w-full text-sm" aria-label={t("timesheets.week")}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-2 pr-3 font-medium">{t("timesheets.day")}</th>
              <th className="py-2 pr-3 font-medium">{t("timesheets.workOrders")}</th>
              <th className="py-2 pr-3 font-medium">{t("timesheets.other")}</th>
              <th className="py-2 pr-3 font-medium">{t("timesheets.total")}</th>
              <th className="py-2 pr-3 font-medium">{t("timesheets.shift")}</th>
              <th className="py-2 font-medium">{t("timesheets.excess")}</th>
            </tr>
          </thead>
          <tbody>
            {week.days.map((row) => (
              <tr key={row.day} className="border-b align-top">
                <td className="py-2 pr-3">
                  {new Date(`${row.day}T12:00`).toLocaleDateString(i18n.language, {
                    weekday: "short",
                    day: "numeric",
                    month: "numeric",
                  })}
                </td>
                <td className="py-2 pr-3">
                  {row.entries.map((entry) => (
                    <span key={entry.work_order} className="block">
                      <Link
                        to="/work-orders/$workOrderId"
                        params={{ workOrderId: entry.work_order }}
                        className="font-mono underline-offset-2 hover:underline"
                      >
                        {entry.code}
                      </Link>{" "}
                      {hours(entry.hours)}
                    </span>
                  ))}
                </td>
                <td className="py-2 pr-3">
                  {row.other.map((line) => (
                    <span key={line.id} className="flex items-center gap-1">
                      {t(`timesheets.kinds.${line.kind}`)} {hours(line.hours)}
                      {editable && sheet && (
                        <button
                          type="button"
                          className="text-xs text-muted-foreground underline"
                          aria-label={t("timesheets.removeLine")}
                          onClick={() =>
                            void run(
                              () => actions.deleteLine.mutateAsync({ id: sheet.id, lid: line.id }),
                              t("timesheets.lineRemoved"),
                            )
                          }
                        >
                          ✕
                        </button>
                      )}
                    </span>
                  ))}
                </td>
                <td className="py-2 pr-3 font-medium">
                  <HoursCell value={row.total} />
                </td>
                <td className="py-2 pr-3">
                  <HoursCell value={row.capacity} />
                </td>
                <td
                  className={`py-2 ${Number(row.excess) > 0 ? "font-medium text-amber-700" : ""}`}
                >
                  <HoursCell value={row.excess} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {Number(week.excess) > 0 && (
        <p
          className={`rounded-md p-2 text-sm ${
            Number(week.uncovered) > 0 ? "bg-amber-50 text-amber-900" : "bg-muted"
          }`}
        >
          {t("timesheets.overtimeLine", {
            excess: hours(week.excess),
            approved: hours(week.approved_overtime),
            uncovered: hours(week.uncovered),
          })}
        </p>
      )}
      {week.running_timer && view.can_fill && (
        <p className="text-sm text-amber-800">{t("timesheets.timerRunning")}</p>
      )}
      {editable && (
        <fieldset className="grid gap-2 rounded-md border p-3">
          <legend className="px-1 text-sm font-medium">{t("timesheets.addLine")}</legend>
          <div className="grid gap-2 sm:grid-cols-4">
            <Field id="line-day" label={t("timesheets.day")}>
              <NativeSelect
                id="line-day"
                value={day}
                onChange={(event) => setDay(event.target.value)}
              >
                {week.days.map((row) => (
                  <NativeSelectOption key={row.day} value={row.day}>
                    {formatDay(row.day, i18n.language)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="line-kind" label={t("timesheets.kind")}>
              <NativeSelect
                id="line-kind"
                value={kind}
                onChange={(event) => setKind(event.target.value as LineKind)}
              >
                {KINDS.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`timesheets.kinds.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="line-hours" label={t("timesheets.hours")}>
              <Input
                id="line-hours"
                inputMode="decimal"
                value={amount}
                onChange={(event) => setAmount(event.target.value)}
              />
            </Field>
            <Field id="line-comment" label={t("timesheets.comment")}>
              <Input
                id="line-comment"
                value={comment}
                onChange={(event) => setComment(event.target.value)}
              />
            </Field>
          </div>
          <div>
            <Button
              size="sm"
              variant="outline"
              disabled={!amount}
              onClick={() =>
                void run(async () => {
                  const id = await sheetId();
                  await actions.addLine.mutateAsync({ id, day, kind, hours: amount, comment });
                  setAmount("");
                  setComment("");
                }, t("timesheets.lineAdded"))
              }
            >
              {t("timesheets.addLineButton")}
            </Button>
          </div>
        </fieldset>
      )}
      {view.can_validate && status === "SUBMITTED" && sheet && (
        <Field id="reject-reason" label={t("timesheets.rejectReason")}>
          <Textarea
            id="reject-reason"
            rows={2}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </Field>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {editable && (
          <Button
            onClick={() =>
              void run(
                async () => actions.submit.mutateAsync(await sheetId()),
                t("timesheets.submitted"),
              )
            }
          >
            {t("timesheets.submit")}
          </Button>
        )}
        {view.can_validate && status === "SUBMITTED" && sheet && (
          <>
            <Button
              variant="outline"
              disabled={!reason.trim()}
              onClick={() =>
                void run(
                  () => actions.reject.mutateAsync({ id: sheet.id, comment: reason }),
                  t("timesheets.rejected"),
                  true,
                )
              }
            >
              {t("timesheets.reject")}
            </Button>
            <Button
              onClick={() =>
                void run(
                  () => actions.validate.mutateAsync(sheet.id),
                  t("timesheets.validated"),
                  true,
                )
              }
            >
              {t("timesheets.validate")}
            </Button>
          </>
        )}
        {view.can_reopen && status === "VALIDATED" && sheet && (
          <Button
            variant="outline"
            onClick={() =>
              void run(() => actions.reopen.mutateAsync(sheet.id), t("timesheets.reopened"))
            }
          >
            {t("timesheets.reopen")}
          </Button>
        )}
      </div>
    </div>
  );
}
