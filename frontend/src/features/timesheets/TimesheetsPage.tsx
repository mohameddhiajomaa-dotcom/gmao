import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { formatDay } from "@/lib/format";
import { mondayOf, useTimesheetsToValidate, useTimesheetWeek, type Timesheet } from "./api";
import { formatHours, toHours, weekRange } from "./hours";
import { TimesheetStatusBadge, WeekSheet } from "./WeekSheet";

/** Ma semaine : navigation d'une semaine à l'autre, saisie et soumission. */
export function MyWeek() {
  const { t, i18n } = useTranslation();
  const [offset, setOffset] = useState(0);
  const week = mondayOf(new Date(), offset);
  const { data, isPending, isError } = useTimesheetWeek({ week });
  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center gap-3 rounded-lg border bg-card p-3">
        <Button
          variant="outline"
          size="icon"
          aria-label={t("timesheets.previousWeek")}
          onClick={() => setOffset(offset - 1)}
        >
          <ChevronLeft className="size-4" aria-hidden />
        </Button>
        <span className="min-w-52 text-center text-lg font-semibold">
          {weekRange(week, i18n.language)}
        </span>
        <Button
          variant="outline"
          size="icon"
          aria-label={t("timesheets.nextWeek")}
          disabled={offset >= 0}
          onClick={() => setOffset(offset + 1)}
        >
          <ChevronRight className="size-4" aria-hidden />
        </Button>
        {offset !== 0 && (
          <Button variant="ghost" size="sm" onClick={() => setOffset(0)}>
            {t("timesheets.thisWeek")}
          </Button>
        )}
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : isError || !data ? (
        <p className="text-sm text-muted-foreground">{t("timesheets.noEmployee")}</p>
      ) : (
        <WeekSheet view={data} />
      )}
    </div>
  );
}

function ReviewDialog({ sheet, onClose }: { sheet: Timesheet; onClose: () => void }) {
  const { t } = useTranslation();
  const { data } = useTimesheetWeek({ employee: sheet.employee, week: sheet.week_start });
  return (
    <Dialog open onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>{t("timesheets.reviewTitle", { name: sheet.employee_name })}</DialogTitle>
        </DialogHeader>
        {data ? <WeekSheet view={data} onDone={onClose} /> : <p>{t("common.loading")}</p>}
      </DialogContent>
    </Dialog>
  );
}

/** Feuilles soumises que je peux décider (mon équipe, mes sites). */
function ToValidate() {
  const { t, i18n } = useTranslation();
  const { data: rows = [] } = useTimesheetsToValidate();
  const [open, setOpen] = useState<Timesheet | null>(null);
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("timesheets.nothingToValidate")}</p>;
  }
  return (
    <>
      <ul
        aria-label={t("timesheets.toValidate")}
        className="grid max-w-5xl gap-3 sm:grid-cols-2 xl:grid-cols-3"
      >
        {rows.map((row) => {
          const overtime = toHours(row.overtime_hours);
          return (
            <li key={row.id} className="grid gap-2 rounded-lg border bg-card p-3 shadow-xs">
              <div className="flex items-start justify-between gap-2">
                <div className="grid gap-0.5">
                  <button
                    type="button"
                    className="text-left font-semibold underline-offset-2 hover:underline"
                    onClick={() => setOpen(row)}
                  >
                    {row.employee_name}
                  </button>
                  <span className="text-xs text-muted-foreground">
                    {[
                      row.team_name,
                      t("timesheets.weekOf", { day: formatDay(row.week_start, i18n.language) }),
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                </div>
                <TimesheetStatusBadge status={row.status} />
              </div>
              <div className="flex items-baseline gap-3">
                <span className="text-2xl font-semibold tabular-nums">
                  {formatHours(row.total_hours)}
                </span>
                {overtime > 0 && (
                  <span className="text-sm font-medium text-amber-700">
                    {t("timesheets.overtimeShort", { hours: formatHours(overtime) })}
                  </span>
                )}
              </div>
            </li>
          );
        })}
      </ul>
      {open && <ReviewDialog sheet={open} onClose={() => setOpen(null)} />}
    </>
  );
}

/** Feuilles de temps (lot 24.2, SPEC 9.10) : ma semaine ; feuilles à valider. */
export function TimesheetsPage() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const canFill = hasPerm(me, "work.fill_own_timesheet");
  const canValidate =
    hasPerm(me, "work.validate_timesheet") || hasPerm(me, "work.validate_team_timesheet");
  const initial = canValidate && !canFill ? "validate" : "mine";
  return (
    <div className="grid gap-4">
      <div className="grid gap-1">
        <h1 className="text-2xl font-semibold">{t("timesheets.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("timesheets.subtitle")}</p>
      </div>
      <Tabs defaultValue={initial}>
        <TabsList>
          {canFill && <TabsTrigger value="mine">{t("timesheets.mine")}</TabsTrigger>}
          {canValidate && <TabsTrigger value="validate">{t("timesheets.toValidate")}</TabsTrigger>}
        </TabsList>
        {canFill && (
          <TabsContent value="mine" className="pt-4">
            <MyWeek />
          </TabsContent>
        )}
        {canValidate && (
          <TabsContent value="validate" className="pt-4">
            <ToValidate />
          </TabsContent>
        )}
      </Tabs>
    </div>
  );
}
