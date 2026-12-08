import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { useId } from "react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { type EmployeeOrganisation, useEmployeeOrganisation } from "./api";

type Person = NonNullable<EmployeeOrganisation["manager"]>;

function Card({ title, children }: { title: string; children: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="grid content-start gap-2 rounded-lg border p-4">
      <h2 id={id} className="text-sm font-semibold">
        {title}
      </h2>
      {children}
    </section>
  );
}

/** Nom d'une personne : lien vers sa fiche seulement si le lecteur peut l'ouvrir. */
function Name({ person }: { person: Person }) {
  if (!person.readable) return <span>{person.full_name}</span>;
  return (
    <Link
      to="/employees/$employeeId"
      params={{ employeeId: person.id }}
      className="font-medium underline-offset-4 hover:underline"
    >
      {person.full_name}
    </Link>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap gap-1 text-sm">
      <dt className="text-muted-foreground">{label} :</dt>
      <dd>{children}</dd>
    </div>
  );
}

const hhmm = (value: string | null | undefined) => (value ? value.slice(0, 5) : "");

/** Bloc 2.2 : rattachement, équipe, hiérarchie, métier et poste du jour de la personne. */
export function OrganisationTab({ employeeId }: { employeeId: string }) {
  const { t } = useTranslation();
  const { data, isPending } = useEmployeeOrganisation(employeeId);
  if (isPending || !data) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  const none = <span className="text-muted-foreground">—</span>;
  const { today } = data;

  return (
    <div className="grid gap-4">
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        <Card title={t("employees.organisation.placement")}>
          <dl className="grid gap-1">
            <Fact label={t("employees.site")}>
              {data.site.code} — {data.site.name}
            </Fact>
            {data.department ? (
              <>
                <Fact label={t("employees.department")}>{data.department.name}</Fact>
                <Fact label={t("employees.organisation.departmentHead")}>
                  {data.department.head ? <Name person={data.department.head} /> : none}
                </Fact>
              </>
            ) : (
              <p className="text-sm text-muted-foreground">
                {t("employees.organisation.noDepartment")}
              </p>
            )}
          </dl>
        </Card>
        <Card title={t("employees.organisation.team")}>
          {data.team ? (
            <dl className="grid gap-2">
              <Fact label={t("employees.team")}>{data.team.name}</Fact>
              <Fact label={t("employees.organisation.leader")}>
                {data.team.leader ? <Name person={data.team.leader} /> : none}
              </Fact>
              <div className="grid gap-1 text-sm">
                <dt className="text-muted-foreground">
                  {t("employees.organisation.members", { count: data.team.members.length })}
                </dt>
                <dd className="flex flex-wrap gap-2">
                  {data.team.members.map((member) => (
                    <Badge key={member.id} variant="outline" className="font-normal">
                      <Name person={member} />
                    </Badge>
                  ))}
                </dd>
              </div>
            </dl>
          ) : (
            <p className="text-sm text-muted-foreground">{t("employees.organisation.noTeam")}</p>
          )}
        </Card>
        <Card title={t("employees.organisation.hierarchy")}>
          <dl className="grid gap-2">
            <Fact label={t("employees.manager")}>
              {data.manager ? <Name person={data.manager} /> : none}
            </Fact>
            <div className="grid gap-1 text-sm">
              <dt className="text-muted-foreground">
                {t("employees.organisation.reports", { count: data.reports.length })}
              </dt>
              <dd className="flex flex-wrap gap-2">
                {data.reports.length === 0
                  ? none
                  : data.reports.map((row) => (
                      <Badge key={row.id} variant="outline" className="font-normal">
                        <Name person={row} />
                      </Badge>
                    ))}
              </dd>
            </div>
          </dl>
        </Card>
        <Card title={t("employees.organisation.trade")}>
          <dl className="grid gap-1">
            <Fact label={t("employees.jobTitle")}>{data.job_title ?? none}</Fact>
            <Fact label={t("employees.organisation.trades")}>
              {data.trades.length === 0
                ? none
                : data.trades
                    .map((row) =>
                      row.is_primary
                        ? `${row.name} (${t("employees.organisation.primary")})`
                        : row.name,
                    )
                    .join(", ")}
            </Fact>
            <Fact label={t("employees.organisation.category")}>
              {data.category ? t(`employees.categories.${data.category}`) : none}
            </Fact>
          </dl>
        </Card>
        <Card title={t("employees.organisation.today")}>
          <dl className="grid gap-1">
            <Fact label={t("employees.organisation.calendar")}>
              {data.calendar?.name ?? t("employees.organisation.noCalendar")}
            </Fact>
            <Fact label={t("employees.organisation.shift")}>
              {today.kind === "ABSENT"
                ? t("employees.organisation.absent", {
                    kind: t(`calendars.absenceTypes.${today.absence_kind}`),
                  })
                : today.kind === "SHIFT"
                  ? `${today.shift_code} · ${hhmm(today.start)} – ${hhmm(today.end)}`
                  : t("employees.organisation.off")}
            </Fact>
          </dl>
        </Card>
      </div>
      <div>
        <Link
          to="/org-chart"
          search={{ focus: employeeId }}
          className="text-sm underline-offset-4 hover:underline"
        >
          {t("employees.organisation.orgChart")}
        </Link>
      </div>
    </div>
  );
}
