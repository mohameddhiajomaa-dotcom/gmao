import { Link } from "@tanstack/react-router";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { isApiError } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { AbsenceDialog, OvertimeDialog } from "./AbsenceDialog";
import {
  currentMonth,
  hhmm,
  monthBounds,
  shiftMonth,
  useDecideOvertime,
  useSchedule,
  type Absence,
} from "./api";

/** Jour local d'une date ISO renvoyée par l'API (déjà dans le fuseau du serveur). */
function dayOf(value: string): string {
  return value.slice(0, 10);
}

/** Dernier jour couvert : une fin à minuit appartient à la veille. */
function lastDayOf(value: string): string {
  if (hhmm(value) !== "00:00") return dayOf(value);
  const date = new Date(`${dayOf(value)}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() - 1);
  return date.toISOString().slice(0, 10);
}

/** Fiche personnel › Calendrier : postes, fériés, absences, heures sup. du mois (lot 13.1). */
export function EmployeeCalendarTab({
  employeeId,
  siteId,
}: {
  employeeId: string;
  siteId: string;
}) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [month, setMonth] = useState(currentMonth);
  const { from, to } = monthBounds(month);
  const { data, isPending } = useSchedule(employeeId, from, to);
  const decide = useDecideOvertime();
  const [dialog, setDialog] = useState<"absence" | "overtime" | null>(null);
  const [declared, setDeclared] = useState<Absence | null>(null);
  const canDeclare =
    hasPerm(me, "people.add_absence", siteId) || hasPerm(me, "people.manage_team_absence");
  const canOvertime =
    hasPerm(me, "people.add_overtime", siteId) || hasPerm(me, "people.manage_team_overtime");
  const canApprove = hasPerm(me, "people.approve_overtime", siteId);
  const dateLabel = new Intl.DateTimeFormat(i18n.language, {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
  const monthLabel = new Intl.DateTimeFormat(i18n.language, {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${month}-01T00:00:00Z`));

  async function handleDecision(id: string, approve: boolean) {
    try {
      await decide.mutateAsync({ id, approve });
      toast.success(t(approve ? "calendars.approved" : "calendars.rejected"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Button
            variant="ghost"
            size="icon"
            aria-label={t("calendars.previousMonth")}
            onClick={() => setMonth((value) => shiftMonth(value, -1))}
          >
            <ChevronLeft className="size-4" aria-hidden />
          </Button>
          <span className="min-w-32 text-center text-sm font-medium capitalize">{monthLabel}</span>
          <Button
            variant="ghost"
            size="icon"
            aria-label={t("calendars.nextMonth")}
            onClick={() => setMonth((value) => shiftMonth(value, 1))}
          >
            <ChevronRight className="size-4" aria-hidden />
          </Button>
        </div>
        <div className="flex flex-wrap gap-2">
          {canDeclare && (
            <Button variant="outline" onClick={() => setDialog("absence")}>
              {t("calendars.declareAbsence")}
            </Button>
          )}
          {canOvertime && (
            <Button variant="outline" onClick={() => setDialog("overtime")}>
              {t("calendars.addOvertime")}
            </Button>
          )}
        </div>
      </div>

      {declared && declared.to_reassign.length > 0 && (
        <div
          role="status"
          aria-label={t("calendars.toReassignTitle")}
          className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-800 dark:bg-amber-950"
        >
          <p className="font-medium">{t("calendars.toReassignTitle")}</p>
          <p>{t("calendars.toReassignHelp")}</p>
          <ul className="mt-1 flex flex-wrap gap-2">
            {declared.to_reassign.map((row) => (
              <li key={row.assignment}>
                <Link
                  to="/work-orders/$workOrderId"
                  params={{ workOrderId: row.work_order }}
                  className="font-mono underline"
                >
                  {row.work_order_code}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}

      {isPending || !data ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : (
        <>
          {!data.has_calendar && (
            <p className="text-sm text-muted-foreground">{t("calendars.noEmployeeCalendar")}</p>
          )}
          <p className="text-sm font-medium">
            {t("calendars.monthTotal", { hours: Number(data.total) })}
          </p>
          <div className="overflow-x-auto rounded-md border">
            <table aria-label={t("calendars.monthTable")} className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="p-2 font-normal">{t("calendars.date")}</th>
                  <th className="p-2 font-normal">{t("calendars.work")}</th>
                  <th className="p-2 font-normal">{t("calendars.events")}</th>
                  <th className="p-2 text-right font-normal">{t("calendars.hours")}</th>
                </tr>
              </thead>
              <tbody>
                {data.days.map(({ day, hours }) => {
                  const slots = data.slots.filter((slot) => slot.day === day && slot.code !== "HS");
                  const holidays = data.holidays.filter((row) => row.day === day);
                  const absences = data.absences.filter(
                    (row) => dayOf(row.starts_at) <= day && lastDayOf(row.ends_at) >= day,
                  );
                  const overtime = data.overtime.filter((row) => dayOf(row.starts_at) === day);
                  const onCall = data.on_call.filter(
                    (row) => dayOf(row.starts_at) <= day && dayOf(row.ends_at) >= day,
                  );
                  return (
                    <tr key={day} className="border-b last:border-0">
                      <td className="p-2 whitespace-nowrap">
                        {dateLabel.format(new Date(`${day}T00:00:00Z`))}
                      </td>
                      <td className="p-2">
                        {slots.length === 0 ? (
                          <span className="text-muted-foreground">–</span>
                        ) : (
                          slots.map((slot) => (
                            <span key={slot.starts_at} className="mr-2 inline-block">
                              {`${slot.code} · ${hhmm(slot.starts_at)}–${hhmm(slot.ends_at)}`}
                            </span>
                          ))
                        )}
                      </td>
                      <td className="flex flex-wrap items-center gap-2 p-2">
                        {holidays.map((row) => (
                          <Badge key={row.name} variant="secondary">
                            {row.name}
                          </Badge>
                        ))}
                        {onCall.length > 0 && (
                          <Badge className="border-transparent bg-violet-600 text-white">
                            {t("calendars.onCall")}
                          </Badge>
                        )}
                        {absences.map((row) => (
                          <Badge key={row.id} variant="outline">
                            {t(`calendars.absenceTypes.${row.absence_type}`)}
                          </Badge>
                        ))}
                        {overtime.map((row) => (
                          <span key={row.id} className="inline-flex items-center gap-2">
                            <span>
                              {t("calendars.overtimeLine", {
                                start: hhmm(row.starts_at),
                                end: hhmm(row.ends_at),
                                status: t(`calendars.overtimeStatuses.${row.status}`),
                              })}
                            </span>
                            {canApprove && row.status === "PENDING" && (
                              <>
                                <Button
                                  size="sm"
                                  variant="outline"
                                  onClick={() => void handleDecision(row.id, true)}
                                >
                                  {t("calendars.approve")}
                                </Button>
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  onClick={() => void handleDecision(row.id, false)}
                                >
                                  {t("calendars.reject")}
                                </Button>
                              </>
                            )}
                          </span>
                        ))}
                      </td>
                      <td className="p-2 text-right tabular-nums">{Number(hours) || "–"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}

      {dialog === "absence" && (
        <AbsenceDialog
          employeeId={employeeId}
          onDeclared={setDeclared}
          onOpenChange={(open) => !open && setDialog(null)}
        />
      )}
      {dialog === "overtime" && (
        <OvertimeDialog employeeId={employeeId} onOpenChange={(open) => !open && setDialog(null)} />
      )}
    </div>
  );
}
