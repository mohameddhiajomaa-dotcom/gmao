import { ChevronLeft, ChevronRight, Pencil } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import { cn } from "@/lib/utils";
import {
  currentMonth,
  hhmm,
  monthBounds,
  shiftMonth,
  useCalendarPreview,
  useShiftTypes,
  useWorkCalendars,
  type ShiftType,
  type WorkCalendar,
} from "./api";
import { AssignDialog, CalendarDialog, ShiftDialog } from "./CalendarDialog";

const CODE_COLORS: Record<string, string> = {
  J: "bg-sky-100 text-sky-900 dark:bg-sky-950 dark:text-sky-100",
  M: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-100",
  AM: "bg-orange-100 text-orange-900 dark:bg-orange-950 dark:text-orange-100",
  N: "bg-indigo-200 text-indigo-950 dark:bg-indigo-950 dark:text-indigo-100",
};

function codeLabel(code: string): string {
  if (code === "OFF" || code === "") return "–";
  if (code === "HOLIDAY") return "F";
  return code;
}

/** Vue du mois d'un calendrier : une ligne par équipe ou personne, le poste de chaque jour. */
function MonthGrid({ calendar, month }: { calendar: WorkCalendar; month: string }) {
  const { t, i18n } = useTranslation();
  const { from, to } = monthBounds(month);
  const { data, isPending } = useCalendarPreview(calendar.id, from, to);
  if (isPending || !data) {
    return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  }
  if (data.rows.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("calendars.noAssignment")}</p>;
  }
  const weekday = new Intl.DateTimeFormat(i18n.language, { weekday: "narrow", timeZone: "UTC" });
  return (
    <div className="overflow-x-auto rounded-md border">
      <table aria-label={calendar.name} className="w-full border-collapse text-xs">
        <thead>
          <tr>
            <th className="sticky left-0 bg-background p-2 text-left font-medium">
              {t("calendars.teamOrPerson")}
            </th>
            {data.days.map((day) => (
              <th key={day} className="min-w-7 p-1 text-center font-normal text-muted-foreground">
                <span className="block">{weekday.format(new Date(`${day}T00:00:00Z`))}</span>
                <span className="block">{Number(day.slice(8, 10))}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.rows.map((row) => (
            <tr key={`${row.target}-${row.id}`} className="border-t">
              <td className="sticky left-0 bg-background p-2 whitespace-nowrap">{row.name}</td>
              {row.codes.map((code, index) => (
                <td
                  key={data.days[index]}
                  title={code === "HOLIDAY" ? t("calendars.holiday") : undefined}
                  className={cn(
                    "p-1 text-center font-medium",
                    CODE_COLORS[code],
                    code === "HOLIDAY" && "bg-muted text-muted-foreground",
                  )}
                >
                  {codeLabel(code)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Personnel › Équipes et régimes (SPEC 9.2) : postes, calendriers et rotation du mois. */
export function ShiftCalendarsPage() {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [site] = useCurrentSite();
  const [month, setMonth] = useState(currentMonth);
  const { data: shifts = [], isPending: shiftsPending } = useShiftTypes(site);
  const { data: calendars = [], isPending } = useWorkCalendars(site);
  const writableSite = site ?? me?.sites[0]?.id ?? null;
  const canAddShift = hasPerm(me, "people.add_shifttype", writableSite);
  const canAddCalendar = hasPerm(me, "people.add_workcalendar", writableSite);
  const [shiftDialog, setShiftDialog] = useState<ShiftType | "new" | null>(null);
  const [calendarDialog, setCalendarDialog] = useState<WorkCalendar | "new" | null>(null);
  const [assigning, setAssigning] = useState<WorkCalendar | null>(null);
  const monthLabel = new Intl.DateTimeFormat(i18n.language, {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${month}-01T00:00:00Z`));

  return (
    <div className="grid gap-6">
      <h1 className="text-2xl font-semibold">{t("calendars.title")}</h1>

      <section className="grid gap-3" aria-labelledby="shifts-title">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="shifts-title" className="text-lg font-medium">
            {t("calendars.shifts")}
          </h2>
          {canAddShift && writableSite && (
            <Button variant="outline" onClick={() => setShiftDialog("new")}>
              {t("calendars.newShift")}
            </Button>
          )}
        </div>
        {shiftsPending ? (
          <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
        ) : shifts.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("calendars.noShift")}</p>
        ) : (
          <div className="max-w-3xl rounded-md border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("calendars.code")}</TableHead>
                  <TableHead>{t("calendars.label")}</TableHead>
                  <TableHead>{t("calendars.hours")}</TableHead>
                  <TableHead>{t("calendars.paidHours")}</TableHead>
                  <TableHead className="w-12" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {shifts.map((shift) => (
                  <TableRow key={shift.id}>
                    <TableCell className="font-mono">{shift.code}</TableCell>
                    <TableCell>{shift.label}</TableCell>
                    <TableCell>
                      {hhmm(shift.start_time)}–{hhmm(shift.end_time)}
                    </TableCell>
                    <TableCell>{Number(shift.paid_hours)} h</TableCell>
                    <TableCell>
                      {hasPerm(me, "people.change_shifttype", shift.site) && (
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={t("calendars.editShiftNamed", { code: shift.code })}
                          onClick={() => setShiftDialog(shift)}
                        >
                          <Pencil className="size-4" aria-hidden />
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </section>

      <section className="grid gap-3" aria-labelledby="calendars-title">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="calendars-title" className="text-lg font-medium">
            {t("calendars.calendars")}
          </h2>
          <div className="flex items-center gap-2">
            <Button
              variant="ghost"
              size="icon"
              aria-label={t("calendars.previousMonth")}
              onClick={() => setMonth((value) => shiftMonth(value, -1))}
            >
              <ChevronLeft className="size-4" aria-hidden />
            </Button>
            <span className="min-w-32 text-center text-sm font-medium capitalize">
              {monthLabel}
            </span>
            <Button
              variant="ghost"
              size="icon"
              aria-label={t("calendars.nextMonth")}
              onClick={() => setMonth((value) => shiftMonth(value, 1))}
            >
              <ChevronRight className="size-4" aria-hidden />
            </Button>
            {canAddCalendar && writableSite && (
              <Button onClick={() => setCalendarDialog("new")}>{t("calendars.newCalendar")}</Button>
            )}
          </div>
        </div>
        {isPending ? (
          <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
        ) : calendars.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("calendars.noCalendar")}</p>
        ) : (
          calendars.map((calendar) => (
            <article key={calendar.id} className="grid gap-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-medium">
                  {calendar.name}{" "}
                  <span className="text-sm font-normal text-muted-foreground">
                    · {t(`calendars.regimes.${calendar.regime}`)} ·{" "}
                    {t("calendars.cycleOf", { count: calendar.cycle_days })}
                  </span>
                </h3>
                <div className="flex gap-2">
                  {hasPerm(me, "people.add_calendarassignment", calendar.site) && (
                    <Button variant="outline" size="sm" onClick={() => setAssigning(calendar)}>
                      {t("calendars.assign")}
                    </Button>
                  )}
                  {hasPerm(me, "people.change_workcalendar", calendar.site) && (
                    <Button variant="ghost" size="sm" onClick={() => setCalendarDialog(calendar)}>
                      {t("common.edit")}
                    </Button>
                  )}
                </div>
              </div>
              <MonthGrid calendar={calendar} month={month} />
            </article>
          ))
        )}
      </section>

      {shiftDialog && writableSite && (
        <ShiftDialog
          site={shiftDialog === "new" ? writableSite : shiftDialog.site}
          shift={shiftDialog === "new" ? undefined : shiftDialog}
          onOpenChange={(open) => !open && setShiftDialog(null)}
        />
      )}
      {calendarDialog && writableSite && (
        <CalendarDialog
          site={calendarDialog === "new" ? writableSite : calendarDialog.site}
          calendar={calendarDialog === "new" ? undefined : calendarDialog}
          shifts={shifts.filter(
            (shift) =>
              shift.site === (calendarDialog === "new" ? writableSite : calendarDialog.site),
          )}
          onOpenChange={(open) => !open && setCalendarDialog(null)}
        />
      )}
      {assigning && (
        <AssignDialog calendar={assigning} onOpenChange={(open) => !open && setAssigning(null)} />
      )}
    </div>
  );
}
