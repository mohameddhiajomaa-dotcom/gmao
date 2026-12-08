import { useCallback, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useMyEmployee } from "@/features/employees/api";
import { FilterBar } from "@/features/filters/FilterBar";
import { withInRule } from "@/features/filters/types";
import { useUrlFilter } from "@/features/filters/url";
import { useTeams } from "@/features/teams/api";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import { useBacklog, useLoadCapacity, usePlanningEvents, useToReassign } from "./api";
import { BacklogTab } from "./BacklogTab";
import type { Detail, DisplayMode } from "./calendar-model";
import { CandidatesDialog, type CandidateTarget } from "./CandidatesDialog";
import {
  applyPlanningFilter,
  fieldCounts,
  planningFields,
  planningPresets,
  planningSource,
} from "./fields";
import { GanttTab } from "./GanttTab";
import { LoadTab } from "./LoadTab";
import { useAssign } from "./useAssign";

const TABS = ["gantt", "load", "backlog"] as const;
type Tab = (typeof TABS)[number];

function pad(number: number) {
  return String(number).padStart(2, "0");
}

function iso(value: Date): string {
  return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}`;
}

function monday(day: string): string {
  const [year, month, date] = day.split("-").map(Number);
  const value = new Date(year, month - 1, date);
  value.setDate(value.getDate() - ((value.getDay() + 6) % 7));
  return iso(value);
}

function thisWeek(): { from: string; to: string } {
  const from = monday(iso(new Date()));
  const [year, month, date] = from.split("-").map(Number);
  return { from, to: iso(new Date(year, month - 1, date + 6)) };
}

function readTab(): Tab {
  try {
    const value = new URLSearchParams(window.location.search).get("tab");
    return TABS.includes(value as Tab) ? (value as Tab) : "gantt";
  } catch {
    return "gantt";
  }
}

function writeTab(tab: Tab) {
  try {
    const url = new URL(window.location.href);
    if (tab === "gantt") url.searchParams.delete("tab");
    else url.searchParams.set("tab", tab);
    window.history.replaceState(window.history.state, "", url.toString());
  } catch {
    // Adresse non modifiable : l'onglet vaut pour la page seulement.
  }
}

/** Planning (SPEC 8, 04 § 3.7 ; bloc 6.4, E63) : barre de filtres commune et trois onglets —
 * Gantt (volet du backlog, détail Équipes / Personnes), Charge et capacité, Backlog. */
export function PlanningPage() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const [current] = useCurrentSite();
  const site = current ?? me?.sites[0]?.id ?? null;
  const { data: teams = [] } = useTeams(site);
  const { data: myEmployee } = useMyEmployee();
  const { tree, setTree } = useUrlFilter();
  const [tab, setTabState] = useState<Tab>(readTab);
  const [mode, setMode] = useState<DisplayMode>("hide");
  const [detail, setDetail] = useState<Detail>("teams");
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [position, setPosition] = useState<{ view: string; date: string | undefined }>({
    view: "resourceTimelineWeek",
    date: undefined,
  });
  const [range, setRange] = useState<{ from: string; to: string }>(thisWeek);
  const canOverride = hasPerm(me, "work.plan_workorder", site);
  const { assign, force, dialog } = useAssign(canOverride);
  const [target, setTarget] = useState<CandidateTarget | null>(null);
  const { data: backlog = [] } = useBacklog(site, "");
  const { data: reassign = [] } = useToReassign(site);
  const { data: events } = usePlanningEvents(site, range, "");
  const { data: load } = useLoadCapacity(site, monday(range.from), "");

  const fields = useMemo(() => planningFields(t), [t]);
  const source = useMemo(() => planningSource(events, backlog, t), [events, backlog, t]);
  const match = useMemo(
    () => applyPlanningFilter(tree, events, backlog, fields),
    [tree, events, backlog, fields],
  );
  const shownBacklog = backlog.filter((row) => match.backlog.has(row.id));
  const myTeams = useMemo(() => {
    const ids = new Set<string>();
    if (myEmployee?.team) ids.add(myEmployee.team);
    for (const team of teams) if (myEmployee && team.leader === myEmployee.id) ids.add(team.id);
    return [...ids];
  }, [teams, myEmployee]);
  const presets = useMemo(() => planningPresets(t, myTeams, range), [t, myTeams, range]);
  const orders =
    new Set(
      (events?.assignments ?? [])
        .filter((row) => match.assignments.has(row.id))
        .map((row) => row.work_order),
    ).size + shownBacklog.length;

  const setTab = (next: Tab) => {
    setTabState(next);
    writeTab(next);
  };
  const onRange = useCallback(
    (next: { from: string; to: string }) =>
      setRange((previous) =>
        previous.from === next.from && previous.to === next.to ? previous : next,
      ),
    [],
  );
  const onPosition = useCallback(
    (next: { view: string; date: string }) =>
      setPosition((previous) =>
        previous.view === next.view && previous.date === next.date ? previous : next,
      ),
    [],
  );
  const toggleTeam = (team: string) =>
    setExpanded((previous) => {
      const next = new Set(previous);
      if (next.has(team)) next.delete(team);
      else next.add(team);
      return next;
    });

  return (
    <div className="grid gap-4">
      <header className="grid gap-1">
        <h1 className="text-2xl font-semibold">{t("planning.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("planning.subtitle")}</p>
      </header>
      <FilterBar
        resource="planning"
        source={source}
        tree={tree}
        onChange={setTree}
        presets={presets}
        quickFields={[
          "team",
          "person",
          "trade",
          "shift",
          "location",
          "wo_category",
          "priority",
          "base_state",
        ]}
        counts={(field) => fieldCounts(field, events, backlog)}
        count={t("planning.resultCount", { people: match.people.size, orders })}
        preview={(next) => {
          const result = applyPlanningFilter(next, events, backlog, fields);
          return result.assignments.size + result.backlog.size;
        }}
        display={{ mode, onMode: setMode }}
      />
      <Tabs value={tab} onValueChange={(value) => setTab(value as Tab)}>
        <TabsList>
          <TabsTrigger value="gantt">{t("planning.tabs.gantt")}</TabsTrigger>
          <TabsTrigger value="load">{t("planning.tabs.load")}</TabsTrigger>
          <TabsTrigger value="backlog">
            {t("planning.tabs.backlog", { count: shownBacklog.length })}
          </TabsTrigger>
        </TabsList>
        <TabsContent value="gantt" className="pt-3">
          <GanttTab
            data={events}
            match={match}
            mode={mode}
            backlog={shownBacklog}
            reassign={reassign}
            detail={detail}
            onDetail={setDetail}
            expanded={expanded}
            onToggleTeam={toggleTeam}
            view={position.view}
            date={position.date ?? range.from}
            onPosition={onPosition}
            onRange={onRange}
            assign={assign}
            onCandidates={setTarget}
            onDropWithoutPerson={({ workOrder, start, end }) => {
              const row = backlog.find((candidate) => candidate.id === workOrder);
              if (!row) return;
              setTarget({
                workOrder,
                code: row.code,
                title: row.title,
                hours: Math.max(0.5, (end.getTime() - start.getTime()) / 3_600_000),
                start,
              });
            }}
          />
        </TabsContent>
        <TabsContent value="load" className="pt-3">
          <LoadTab
            data={events}
            backlog={backlog}
            match={match}
            range={range}
            load={load}
            onPerson={(employee) => setTree(withInRule(tree, "person", [employee]))}
            onFocus={({ team, day }) => {
              if (team) setTree(withInRule(tree, "team", [team]));
              setExpanded((previous) => new Set([...previous, `team:${team || "none"}`]));
              setPosition({ view: "resourceTimelineDay", date: day });
              setTab("gantt");
            }}
          />
        </TabsContent>
        <TabsContent value="backlog" className="pt-3">
          <BacklogTab rows={shownBacklog} reassign={reassign} onCandidates={setTarget} />
        </TabsContent>
      </Tabs>
      {target && (
        <CandidatesDialog
          target={target}
          canOverride={canOverride}
          assign={assign}
          force={force}
          onOpenChange={(open) => !open && setTarget(null)}
        />
      )}
      {dialog}
    </div>
  );
}
