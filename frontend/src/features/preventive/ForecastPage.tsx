import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useCurrentSite } from "@/lib/current-site";
import { formatDay } from "@/lib/format";
import { useForecast, type PMForecast, type PMOccurrence } from "./api";

const DOT: Record<PMOccurrence["status"], string> = {
  DONE: "bg-emerald-600",
  LATE: "bg-red-600",
  SKIPPED: "bg-muted-foreground/50",
  PLANNED: "bg-sky-600",
  FORECAST: "border-2 border-sky-600 bg-transparent",
};

function monthLabel(month: string, language: string, style: "short" | "long" = "short") {
  const [year, index] = month.split("-").map(Number);
  return new Intl.DateTimeFormat(language, {
    month: style,
    year: style === "short" ? "2-digit" : "numeric",
  }).format(new Date(year, index - 1, 1));
}

function shiftMonth(month: string, offset: number): string {
  const [year, index] = month.split("-").map(Number);
  const day = new Date(year, index - 1 + offset, 1);
  return `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}`;
}

function currentMonth(): string {
  return shiftMonth(new Date().toISOString().slice(0, 7), 0);
}

function Dot({ occurrence }: { occurrence: PMOccurrence }) {
  const { t, i18n } = useTranslation();
  const label = `${t(`preventive.occurrence.${occurrence.status}`)} · ${formatDay(occurrence.date, i18n.language)}${occurrence.work_order_code ? ` · ${occurrence.work_order_code}` : ""}`;
  return (
    <span
      role="img"
      aria-label={label}
      title={label}
      className={`inline-block size-3 rounded-full ${DOT[occurrence.status]}`}
    />
  );
}

function Legend() {
  const { t } = useTranslation();
  return (
    <ul className="flex flex-wrap gap-4 text-xs text-muted-foreground">
      {(Object.keys(DOT) as PMOccurrence["status"][]).map((status) => (
        <li key={status} className="flex items-center gap-1">
          <span aria-hidden className={`inline-block size-3 rounded-full ${DOT[status]}`} />
          {t(`preventive.occurrence.${status}`)}
        </li>
      ))}
    </ul>
  );
}

function ForecastTable({ data }: { data: PMForecast }) {
  const { t, i18n } = useTranslation();
  return (
    <div className="overflow-x-auto">
      <table aria-label={t("preventive.forecast")} className="w-full text-sm">
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            <th className="p-2 font-normal">{t("preventive.plan")}</th>
            {data.months.map((month) => (
              <th key={month} className="p-2 text-center font-normal">
                {monthLabel(month, i18n.language)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.rows.map((row) => (
            <tr key={row.plan} className="border-b last:border-0">
              <td className="p-2">
                <span className="font-mono">{row.code}</span>
                <span className="block text-xs text-muted-foreground">
                  {row.target_code} · {row.job_plan_code}
                </span>
              </td>
              {data.months.map((month) => (
                <td key={month} className="p-2 text-center">
                  <span className="inline-flex flex-wrap justify-center gap-1">
                    {row.occurrences
                      .filter((occurrence) => occurrence.date.startsWith(month))
                      .map((occurrence) => (
                        <Dot key={occurrence.date} occurrence={occurrence} />
                      ))}
                  </span>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ForecastCalendar({ data }: { data: PMForecast }) {
  const { t, i18n } = useTranslation();
  const today = currentMonth();
  const [month, setMonth] = useState(data.months.includes(today) ? today : data.months[0]);
  const [year, index] = month.split("-").map(Number);
  const first = new Date(year, index - 1, 1);
  const days = new Date(year, index, 0).getDate();
  const offset = (first.getDay() + 6) % 7; // semaine du lundi
  const cells = [
    ...Array.from({ length: offset }, () => null),
    ...Array.from({ length: days }, (_value, day) => day + 1),
  ];
  const weeks = Array.from({ length: Math.ceil(cells.length / 7) }, (_value, week) =>
    cells.slice(week * 7, week * 7 + 7),
  );
  const items = data.rows.flatMap((row) =>
    row.occurrences
      .filter((occurrence) => occurrence.date.startsWith(month))
      .map((occurrence) => ({ row, occurrence })),
  );
  const position = data.months.indexOf(month);
  return (
    <div className="grid gap-3">
      <div className="flex items-center gap-2">
        <Button
          variant="outline"
          size="icon"
          aria-label={t("preventive.previousMonth")}
          disabled={position <= 0}
          onClick={() => setMonth(data.months[position - 1])}
        >
          <ChevronLeft className="size-4" aria-hidden />
        </Button>
        <h2 className="min-w-40 text-center font-medium capitalize">
          {monthLabel(month, i18n.language, "long")}
        </h2>
        <Button
          variant="outline"
          size="icon"
          aria-label={t("preventive.nextMonth")}
          disabled={position >= data.months.length - 1}
          onClick={() => setMonth(data.months[position + 1])}
        >
          <ChevronRight className="size-4" aria-hidden />
        </Button>
      </div>
      <div role="grid" aria-label={monthLabel(month, i18n.language, "long")} className="grid gap-1">
        {weeks.map((week, row) => (
          <div role="row" key={row} className="grid grid-cols-7 gap-1">
            {week.map((day, column) => (
              <div
                role="gridcell"
                key={column}
                className="min-h-20 rounded-md border p-1 text-xs aria-[hidden=true]:border-transparent"
                aria-hidden={day === null ? true : undefined}
              >
                {day !== null && (
                  <>
                    <span className="font-medium">{day}</span>
                    <ul className="mt-1 grid gap-0.5">
                      {items
                        .filter(({ occurrence }) => Number(occurrence.date.slice(8, 10)) === day)
                        .map(({ row: plan, occurrence }) => (
                          <li key={plan.plan} className="flex items-center gap-1 truncate">
                            <Dot occurrence={occurrence} />
                            <span className="truncate">{`${plan.code} · ${plan.target_code}`}</span>
                          </li>
                        ))}
                    </ul>
                  </>
                )}
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

/** Préventif › Prévisionnel 12 mois (SPEC 7) : tableau par plan et calendrier, taux de réalisation. */
export function ForecastPage() {
  const { t } = useTranslation();
  const [site] = useCurrentSite();
  const [start, setStart] = useState<string | null>(null);
  const { data, isPending } = useForecast(site, start);
  const move = (offset: number) => {
    if (data) setStart(`${shiftMonth(data.start.slice(0, 7), offset)}-01`);
  };
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("preventive.forecast")}</h1>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => move(-3)}>
            <ChevronLeft className="size-4" aria-hidden />
            {t("preventive.threeMonths")}
          </Button>
          <Button variant="outline" onClick={() => move(3)}>
            {t("preventive.threeMonths")}
            <ChevronRight className="size-4" aria-hidden />
          </Button>
        </div>
      </div>
      {isPending || !data ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              [t("preventive.rate"), data.summary.rate === null ? "—" : `${data.summary.rate} %`],
              [t("preventive.occurrence.DONE"), String(data.summary.done)],
              [t("preventive.occurrence.LATE"), String(data.summary.late)],
              [t("preventive.occurrence.SKIPPED"), String(data.summary.skipped)],
            ].map(([label, value]) => (
              <div key={label} className="rounded-md border p-3">
                <dt className="text-xs text-muted-foreground">{label}</dt>
                <dd className="text-xl font-semibold">{value}</dd>
              </div>
            ))}
          </dl>
          <Legend />
          <Tabs defaultValue="table">
            <TabsList>
              <TabsTrigger value="table">{t("preventive.tableView")}</TabsTrigger>
              <TabsTrigger value="calendar">{t("preventive.calendarView")}</TabsTrigger>
            </TabsList>
            <TabsContent value="table" className="pt-4">
              <ForecastTable data={data} />
            </TabsContent>
            <TabsContent value="calendar" className="pt-4">
              <ForecastCalendar data={data} />
            </TabsContent>
          </Tabs>
        </>
      )}
    </div>
  );
}
