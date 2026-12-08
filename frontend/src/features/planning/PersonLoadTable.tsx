import { ChevronDown, ChevronRight } from "lucide-react";
import { Fragment, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { cn } from "@/lib/utils";
import type { PlanningEvents } from "./api";
import { LEVEL_CLASSES, loadLevel } from "./gantt";

function daysBetween(from: string, to: string): string[] {
  const days: string[] = [];
  const cursor = new Date(`${from}T12:00`);
  const last = new Date(`${to}T12:00`);
  const pad = (value: number) => String(value).padStart(2, "0");
  while (cursor <= last) {
    days.push(`${cursor.getFullYear()}-${pad(cursor.getMonth() + 1)}-${pad(cursor.getDate())}`);
    cursor.setDate(cursor.getDate() + 1);
  }
  return days;
}

/** Charge de chaque personne par jour de la période affichée (bloc 6.1) : heures planifiées /
 *  heures de poste, couleur selon les seuils (≤ 60 %, ≤ 75 %, au-delà). */
export function PersonLoadTable({
  data,
  range,
  people: visible,
  onSelect,
}: {
  data: PlanningEvents;
  range: { from: string; to: string };
  /** Bloc 6.4 : personnes qui passent le filtre. */
  people: Set<string>;
  onSelect: (employee: string) => void;
}) {
  const [closed, setClosed] = useState<Set<string>>(new Set());
  const { t, i18n } = useTranslation();
  const number = new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 });
  const heading = new Intl.DateTimeFormat(i18n.language, {
    weekday: "short",
    day: "2-digit",
    month: "2-digit",
  });
  const days = useMemo(() => daysBetween(range.from, range.to), [range.from, range.to]);
  const byPerson = useMemo(() => {
    const map = new Map<string, Map<string, { load: number; capacity: number }>>();
    for (const row of data.loads) {
      const own = map.get(row.employee) ?? new Map();
      own.set(row.day, { load: Number(row.load), capacity: Number(row.capacity) });
      map.set(row.employee, own);
    }
    return map;
  }, [data.loads]);
  const people = data.resources
    .filter((row) => visible.has(row.id))
    .slice()
    .sort((a, b) => a.name.localeCompare(b.name, i18n.language));
  const teams = new Map<string, { key: string; name: string; rows: typeof people }>();
  for (const row of people) {
    const key = row.team ?? "none";
    const team = teams.get(key) ?? { key, name: row.team_name || t("planning.noTeam"), rows: [] };
    team.rows.push(row);
    teams.set(key, team);
  }
  const groups = [...teams.values()].sort((a, b) => a.name.localeCompare(b.name, i18n.language));

  function cell(load: number, capacity: number, key: string) {
    const level = loadLevel(load, capacity);
    return (
      <td
        key={key}
        data-level={level}
        className={cn("whitespace-nowrap px-2 py-1 text-center", LEVEL_CLASSES[level])}
      >
        {level === "none"
          ? "—"
          : t("planning.teamLoad", {
              load: number.format(load),
              capacity: number.format(capacity),
            })}
      </td>
    );
  }

  return (
    <section aria-labelledby="person-load-title" className="grid gap-2">
      <h2 id="person-load-title" className="font-medium">
        {t("planning.personLoad")}
      </h2>
      {people.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("planning.noPeople")}</p>
      ) : (
        <div className="overflow-x-auto rounded-md border">
          <table aria-label={t("planning.personLoad")} className="w-full border-collapse text-xs">
            <thead>
              <tr className="border-b bg-muted/50">
                <th scope="col" className="px-2 py-1 text-left font-medium">
                  {t("planning.person")}
                </th>
                {days.map((day) => (
                  <th key={day} scope="col" className="whitespace-nowrap px-2 py-1 font-medium">
                    {heading.format(new Date(`${day}T12:00`))}
                  </th>
                ))}
                <th scope="col" className="px-2 py-1 font-medium">
                  {t("planning.total")}
                </th>
              </tr>
            </thead>
            <tbody>
              {groups.map((group) => (
                <Fragment key={group.name}>
                  <tr className="border-b bg-muted/30">
                    <td colSpan={days.length + 2} className="px-2 py-1 font-medium">
                      <button
                        type="button"
                        aria-expanded={!closed.has(group.key)}
                        className="flex items-center gap-1"
                        onClick={() => {
                          const next = new Set(closed);
                          if (next.has(group.key)) next.delete(group.key);
                          else next.add(group.key);
                          setClosed(next);
                        }}
                      >
                        {closed.has(group.key) ? (
                          <ChevronRight className="size-3.5" aria-hidden />
                        ) : (
                          <ChevronDown className="size-3.5" aria-hidden />
                        )}
                        {group.name}
                      </button>
                    </td>
                  </tr>
                  {(closed.has(group.key) ? [] : group.rows).map((row) => {
                    const own = byPerson.get(row.id);
                    let load = 0;
                    let capacity = 0;
                    const cells = days.map((day) => {
                      const value = own?.get(day) ?? { load: 0, capacity: 0 };
                      load += value.load;
                      capacity += value.capacity;
                      return cell(value.load, value.capacity, day);
                    });
                    return (
                      <tr key={row.id} className="border-b last:border-0">
                        <td className="whitespace-nowrap px-2 py-1">
                          <button
                            type="button"
                            className="hover:underline"
                            onClick={() => onSelect(row.id)}
                          >
                            {row.name}
                          </button>
                        </td>
                        {cells}
                        {cell(load, capacity, "total")}
                      </tr>
                    );
                  })}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
