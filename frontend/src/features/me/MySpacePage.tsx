import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { MyWeek } from "@/features/timesheets/TimesheetsPage";
import { usePermission } from "@/lib/auth/permissions";
import { formatDay } from "@/lib/format";
import { useMySpace } from "./api";

function Card({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="grid content-start gap-2 rounded-lg border p-4" aria-label={title}>
      <h2 className="font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function Empty({ text }: { text: string }) {
  return <p className="text-sm text-muted-foreground">{text}</p>;
}

/** Mon espace (lot 24.3, SPEC 9.11) : mes OT, mon planning et mes astreintes, mes heures, mes
 * compétences, habilitations, formations et EPI. Aucun coût. */
export function MySpacePage() {
  const { t, i18n } = useTranslation();
  const { data, isPending } = useMySpace();
  const canFill = usePermission("work.fill_own_timesheet");
  const when = (value: string) =>
    new Date(value).toLocaleString(i18n.language, { dateStyle: "short", timeStyle: "short" });
  if (isPending) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  if (!data?.employee) {
    return (
      <div className="grid gap-2">
        <h1 className="text-2xl font-semibold">{t("mySpace.title")}</h1>
        <Empty text={t("mySpace.noEmployee")} />
      </div>
    );
  }
  const person = data.employee;
  return (
    <div className="grid gap-4">
      <div className="grid gap-1">
        <h1 className="text-2xl font-semibold">{t("mySpace.title")}</h1>
        <p className="text-sm text-muted-foreground">
          {[person.full_name, person.job_title_name, person.team_name, person.site_code]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title={t("mySpace.workOrders")}>
          {data.work_orders.length === 0 ? (
            <Empty text={t("mySpace.none")} />
          ) : (
            <ul className="grid gap-1 text-sm">
              {data.work_orders.map((row) => (
                <li key={row.id}>
                  <Link
                    to="/work-orders/$workOrderId"
                    params={{ workOrderId: row.id }}
                    className="font-mono underline-offset-2 hover:underline"
                  >
                    {row.code}
                  </Link>{" "}
                  {row.title} <span className="text-muted-foreground">· {row.status_label}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title={t("mySpace.planning")}>
          {data.assignments.length === 0 && data.on_call.length === 0 ? (
            <Empty text={t("mySpace.none")} />
          ) : (
            <ul className="grid gap-1 text-sm">
              {data.assignments.map((row) => (
                <li key={`${row.work_order}-${row.start}`}>
                  {when(row.start)} · <span className="font-mono">{row.code}</span> {row.title} (
                  {Number(row.planned_hours)} h)
                </li>
              ))}
              {data.on_call.map((row) => (
                <li key={row.starts_at}>
                  {t("mySpace.onCall", { from: when(row.starts_at), to: when(row.ends_at) })}
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title={t("mySpace.hours")}>
          {data.week && (
            <p className="text-sm">
              {t("mySpace.weekHours", {
                hours: Number(data.week.hours),
                capacity: Number(data.week.capacity),
              })}{" "}
              ·{" "}
              {data.week.timesheet_status
                ? t(`timesheets.statuses.${data.week.timesheet_status}`)
                : t("mySpace.noSheet")}
              {data.week.last_week_status && (
                <span className="block text-muted-foreground">
                  {t("mySpace.lastWeek", {
                    status: t(`timesheets.statuses.${data.week.last_week_status}`),
                  })}
                </span>
              )}
            </p>
          )}
        </Card>
        <Card title={t("mySpace.skills")}>
          {data.skills.length === 0 ? (
            <Empty text={t("mySpace.none")} />
          ) : (
            <ul className="grid gap-1 text-sm">
              {data.skills.map((row) => (
                <li key={row.skill_name}>
                  {row.skill_name} · {t("mySpace.level", { level: row.level })}
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title={t("mySpace.certifications")}>
          {data.certifications.length === 0 ? (
            <Empty text={t("mySpace.none")} />
          ) : (
            <ul className="grid gap-1 text-sm">
              {data.certifications.map((row) => (
                <li key={row.code}>
                  {row.code} {row.name}
                  {row.expires_on &&
                    ` · ${t("mySpace.until", { day: formatDay(row.expires_on, i18n.language) })}`}
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title={t("mySpace.trainings")}>
          {data.trainings.length === 0 ? (
            <Empty text={t("mySpace.none")} />
          ) : (
            <ul className="grid gap-1 text-sm">
              {data.trainings.map((row) => (
                <li key={`${row.title}-${row.starts_on}`}>
                  {formatDay(row.starts_on, i18n.language)} · {row.title} ·{" "}
                  {row.status === "DONE"
                    ? t(`trainings.results.${row.result}`)
                    : t(`trainings.statuses.${row.status}`)}
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title={t("mySpace.ppe")}>
          {data.ppe.length === 0 ? (
            <Empty text={t("mySpace.none")} />
          ) : (
            <ul className="grid gap-1 text-sm">
              {data.ppe.map((row) => (
                <li key={`${row.label}-${row.size}`}>
                  {row.label}
                  {row.size && ` (${row.size})`}
                  {row.renewal_due_on &&
                    ` · ${t("mySpace.renewal", { day: formatDay(row.renewal_due_on, i18n.language) })}`}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
      {canFill && (
        <section className="grid gap-2" aria-labelledby="my-timesheet">
          <h2 id="my-timesheet" className="text-lg font-semibold">
            {t("mySpace.timesheet")}
          </h2>
          <MyWeek />
        </section>
      )}
    </div>
  );
}
