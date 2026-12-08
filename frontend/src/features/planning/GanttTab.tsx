import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import type { BacklogRow, PlanningEvents, ScheduleInput, ToReassignRow } from "./api";
import { BacklogPanel } from "./BacklogPanel";
import type { Detail, DisplayMode, DueWeek } from "./calendar-model";
import type { CandidateTarget } from "./CandidatesDialog";
import type { PlanningMatch } from "./fields";
import { GanttLegend } from "./GanttContent";
import { PlanningCalendar } from "./PlanningCalendar";

/** Onglet Gantt (bloc 6.4) : volet du backlog repliable, niveau de détail Équipes / Personnes,
 * semaine d'échéance hachurée pendant le déplacement d'un préventif. */
export function GanttTab({
  data,
  match,
  mode,
  backlog,
  reassign,
  detail,
  onDetail,
  expanded,
  onToggleTeam,
  view,
  date,
  onPosition,
  onRange,
  assign,
  onCandidates,
  onDropWithoutPerson,
}: {
  data: PlanningEvents | undefined;
  match: PlanningMatch;
  mode: DisplayMode;
  backlog: BacklogRow[];
  reassign: ToReassignRow[];
  detail: Detail;
  onDetail: (detail: Detail) => void;
  expanded: Set<string>;
  onToggleTeam: (team: string) => void;
  view: string;
  date: string | undefined;
  onPosition: (position: { view: string; date: string }) => void;
  onRange: (range: { from: string; to: string }) => void;
  assign: (input: ScheduleInput) => Promise<boolean>;
  onCandidates: (target: CandidateTarget) => void;
  onDropWithoutPerson: (drop: { workOrder: string; start: Date; end: Date }) => void;
}) {
  const { t } = useTranslation();
  const [drawer, setDrawer] = useState(true);
  const [dragging, setDragging] = useState<DueWeek | null>(null);

  useEffect(() => {
    // Un glisser du backlog lâché hors du Gantt : la hachure disparaît au relâchement.
    const clear = () => window.setTimeout(() => setDragging(null), 0);
    window.addEventListener("mouseup", clear);
    return () => window.removeEventListener("mouseup", clear);
  }, []);

  const empty = data !== undefined && match.people.size === 0 && match.active;

  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Button
          size="sm"
          variant="outline"
          aria-label={drawer ? t("planning.drawerClose") : t("planning.drawerOpen")}
          onClick={() => setDrawer(!drawer)}
        >
          {drawer ? (
            <PanelLeftClose className="size-4" aria-hidden />
          ) : (
            <PanelLeftOpen className="size-4" aria-hidden />
          )}
          {t("planning.tabs.backlog", { count: backlog.length })}
        </Button>
        <div className="flex items-center gap-2 text-sm">
          <span className="text-muted-foreground">{t("planning.detail")}</span>
          <div className="inline-flex overflow-hidden rounded-md border" role="group">
            {(["teams", "people"] as const).map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={detail === value}
                className={`px-3 py-1 ${detail === value ? "bg-foreground text-background" : "hover:bg-muted"}`}
                onClick={() => onDetail(value)}
              >
                {value === "teams" ? t("planning.detailTeams") : t("planning.detailPeople")}
              </button>
            ))}
          </div>
        </div>
      </div>
      <div className={drawer ? "grid gap-3 lg:grid-cols-[16rem_minmax(0,1fr)]" : "grid"}>
        {drawer && (
          <BacklogPanel
            rows={backlog}
            reassign={reassign}
            onCandidates={onCandidates}
            onDragging={setDragging}
          />
        )}
        <div className="grid min-w-0 content-start gap-2 rounded-lg border bg-card p-2">
          {empty && <p className="text-sm text-muted-foreground">{t("planning.noMatch")}</p>}
          <GanttLegend />
          <PlanningCalendar
            data={data}
            match={match}
            mode={mode}
            detail={detail}
            expanded={expanded}
            onToggleTeam={onToggleTeam}
            dragging={dragging}
            onDragging={setDragging}
            view={view}
            date={date}
            onPosition={onPosition}
            onRange={onRange}
            assign={assign}
            onDropWithoutPerson={onDropWithoutPerson}
          />
        </div>
      </div>
    </div>
  );
}
