import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { useShiftTypes, useWorkCalendars } from "@/features/calendars/api";
import { coverage } from "@/features/planning/gantt";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";

const clock = (value: string) => value.slice(0, 5);

/** Postes et horaires de chaque site, en lecture (bloc 6.1) ; la saisie reste dans
 *  Personnel › Équipes et régimes. */
export function ShiftsSection() {
  const { data: me } = useMe();
  if (!hasPerm(me, "people.view_shifttype")) return null;
  return <Shifts canOpen={hasPerm(me, "people.view_workcalendar")} />;
}

function Shifts({ canOpen }: { canOpen: boolean }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const { data: shifts = [], isPending } = useShiftTypes();
  const { data: calendars = [] } = useWorkCalendars();
  const number = new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 2 });

  return (
    <section aria-labelledby="organisation-shifts" className="grid gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="organisation-shifts" className="text-lg font-semibold">
          {t("organisation.shifts.title")}
        </h2>
        {canOpen && (
          <Link to="/teams/schedules" className="text-sm text-primary hover:underline">
            {t("organisation.shifts.edit")}
          </Link>
        )}
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : (
        (me?.sites ?? []).map((site) => {
          const own = shifts.filter((row) => row.site === site.id);
          const regimes = calendars.filter((row) => row.site === site.id);
          const span = coverage(own);
          return (
            <Card key={site.id}>
              <CardContent className="grid gap-3 pt-6">
                <section aria-labelledby={`shifts-${site.id}`} className="grid gap-3">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <h3 id={`shifts-${site.id}`} className="font-medium">
                      {site.name}
                    </h3>
                    <span className="text-sm text-muted-foreground">
                      {t("organisation.shifts.count", { count: own.length })}
                    </span>
                  </div>
                  {own.length === 0 ? (
                    <p className="text-sm text-muted-foreground">{t("organisation.shifts.none")}</p>
                  ) : (
                    <table className="w-full text-sm">
                      <thead className="text-left text-muted-foreground">
                        <tr>
                          <th scope="col" className="py-1 font-normal">
                            {t("organisation.shifts.code")}
                          </th>
                          <th scope="col" className="py-1 font-normal">
                            {t("organisation.shifts.label")}
                          </th>
                          <th scope="col" className="py-1 font-normal">
                            {t("organisation.shifts.hours")}
                          </th>
                          <th scope="col" className="py-1 text-right font-normal">
                            {t("organisation.shifts.paid")}
                          </th>
                        </tr>
                      </thead>
                      <tbody>
                        {own.map((row) => (
                          <tr key={row.id} className="border-t">
                            <td className="py-1 font-mono">{row.code}</td>
                            <td className="py-1">{row.label}</td>
                            <td className="py-1">
                              {`${clock(row.start_time)} – ${clock(row.end_time)}`}
                              {row.end_time <= row.start_time && (
                                <Badge variant="secondary" className="ml-2">
                                  {t("organisation.shifts.night")}
                                </Badge>
                              )}
                            </td>
                            <td className="py-1 text-right">
                              {`${number.format(Number(row.paid_hours))} h`}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                  {span && (
                    <p className="text-sm">
                      {t("organisation.shifts.coverage", {
                        from: span.from,
                        to: span.to,
                        next: span.nextDay ? t("organisation.shifts.nextDay") : "",
                        hours: number.format(span.hours),
                      })}
                    </p>
                  )}
                  {regimes.length > 0 && (
                    <ul className="grid gap-1 text-sm text-muted-foreground">
                      {regimes.map((row) => (
                        <li key={row.id}>
                          {`${row.name} · ${t(`calendars.regimes.${row.regime}`)} · ${t(
                            "calendars.cycleOf",
                            { count: row.cycle_days },
                          )}`}
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              </CardContent>
            </Card>
          );
        })
      )}
    </section>
  );
}
