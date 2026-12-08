import type { DatesSetArg, EventDropArg } from "@fullcalendar/core";
import enLocale from "@fullcalendar/core/locales/en-gb";
import frLocale from "@fullcalendar/core/locales/fr";
import dayGridPlugin from "@fullcalendar/daygrid";
import interactionPlugin, {
  type EventReceiveArg,
  type EventResizeDoneArg,
} from "@fullcalendar/interaction";
import FullCalendar from "@fullcalendar/react";
import resourceTimelinePlugin from "@fullcalendar/resource-timeline";
import timeGridPlugin from "@fullcalendar/timegrid";
import { useNavigate } from "@tanstack/react-router";
import { ChevronDown, ChevronRight } from "lucide-react";
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import type { PlanningEvents, ScheduleInput } from "./api";
import { buildCalendar, type Detail, type DisplayMode, type DueWeek } from "./calendar-model";
import type { PlanningMatch } from "./fields";
import { snapToShift, type AssignmentLook, type TeamLoad } from "./gantt";
import { AssignmentCard, PersonLabel, TeamLoadGauge } from "./GanttContent";

// Vue par ressource de FullCalendar Premium : licence non commerciale (E5, projet personnel).
const LICENSE = "CC-Attribution-NonCommercial-NoDerivatives";
const PLUGINS = [resourceTimelinePlugin, timeGridPlugin, dayGridPlugin, interactionPlugin];
const LOCALES = [frLocale, enLocale];
const TOOLBAR = {
  left: "prev,next today",
  center: "title",
  right: "resourceTimelineDay,resourceTimelineWeek,timeGridWeek,dayGridMonth",
};

function hhmm(value: Date): string {
  return `${String(value.getHours()).padStart(2, "0")}:${String(value.getMinutes()).padStart(2, "0")}`;
}

/** Gantt par équipe et par personne (postes en fond, charge du jour sur les lignes d'équipe),
 * calendrier ; glisser-déposer contrôlé (bloc 6.2), filtre (bloc 6.4). */
export function PlanningCalendar({
  data,
  match,
  mode,
  detail,
  expanded,
  onToggleTeam,
  dragging,
  onDragging,
  view,
  date,
  onPosition,
  onRange,
  assign,
  onDropWithoutPerson,
}: {
  data: PlanningEvents | undefined;
  match: PlanningMatch;
  mode: DisplayMode;
  detail: Detail;
  expanded: Set<string>;
  onToggleTeam: (team: string) => void;
  dragging: DueWeek | null;
  onDragging: (week: DueWeek | null) => void;
  view: string;
  date: string | undefined;
  onPosition: (position: { view: string; date: string }) => void;
  onRange: (range: { from: string; to: string }) => void;
  assign: (input: ScheduleInput) => Promise<boolean>;
  /** Dépôt dans une vue sans personnes : la page ouvre les candidats sur ce créneau. */
  onDropWithoutPerson?: (drop: { workOrder: string; start: Date; end: Date }) => void;
}) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const number = useMemo(
    () => new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 }),
    [i18n.language],
  );
  const { events, resources, hours } = useMemo(
    () =>
      buildCalendar({
        data,
        match,
        mode,
        detail,
        expanded,
        dragging,
        viewType: view,
        t,
        number,
      }),
    [data, match, mode, detail, expanded, dragging, view, t, number],
  );

  const views = useMemo(
    () => ({
      resourceTimelineDay: { buttonText: t("planning.views.ganttDay") },
      resourceTimelineWeek: {
        buttonText: t("planning.views.ganttWeek"),
        slotDuration: { hours: 2 },
      },
      timeGridWeek: { buttonText: t("planning.views.week") },
      dayGridMonth: { buttonText: t("planning.views.month") },
    }),
    [t],
  );

  async function move(info: EventDropArg | EventResizeDoneArg) {
    onDragging(null);
    const resource =
      ("newResource" in info && info.newResource?.id) || info.event.getResources()[0]?.id;
    if (!resource || resource.startsWith("team:") || !info.event.start || !info.event.end) {
      info.revert();
      return;
    }
    const done = await assign({
      assignment: info.event.id,
      employee: resource,
      start: info.event.start.toISOString(),
      end: info.event.end.toISOString(),
      label: info.event.title,
    });
    if (!done) info.revert();
  }

  async function receive(info: EventReceiveArg) {
    onDragging(null);
    const dropped = info.event.getResources()[0]?.id;
    const resource = dropped && !dropped.startsWith("team:") ? dropped : undefined;
    const workOrder = info.event.extendedProps.workOrder as string | undefined;
    const rawStart = info.event.start;
    const rawEnd = info.event.end ?? (rawStart ? new Date(rawStart.getTime() + 3_600_000) : null);
    const label = info.event.title;
    info.event.remove();
    if (!resource && workOrder && rawStart && rawEnd && onDropWithoutPerson) {
      onDropWithoutPerson({ workOrder, start: rawStart, end: rawEnd }); // audit, défaut 139
      return;
    }
    if (!resource || !workOrder || !rawStart || !rawEnd) {
      toast.error(t("planning.dropOnPerson"));
      return;
    }
    // Bloc 6.1 : un dépôt hors du poste de la personne est recalé au début de son poste du jour.
    const own = (data?.shifts ?? []).filter((row) => row.employee === resource);
    const { start, end, code } = snapToShift(rawStart, rawEnd, own);
    if (code) {
      const shift = own.find((row) => new Date(row.start).getTime() === start.getTime());
      toast.info(
        t("planning.snapped", {
          code,
          from: hhmm(start),
          to: shift ? hhmm(new Date(shift.end)) : hhmm(end),
        }),
      );
    }
    await assign({
      work_order: workOrder,
      employee: resource,
      start: start.toISOString(),
      end: end.toISOString(),
      label,
    });
  }

  return (
    <div className="planning-calendar min-w-0 text-sm">
      <FullCalendar
        plugins={PLUGINS}
        schedulerLicenseKey={LICENSE}
        locales={LOCALES}
        locale={i18n.language.startsWith("en") ? "en-gb" : "fr"}
        timeZone="local"
        initialView={view}
        initialDate={date}
        headerToolbar={TOOLBAR}
        views={views}
        resourceAreaHeaderContent={t("planning.people")}
        resourceAreaWidth="13rem"
        resourceOrder="kind,title"
        resourcesInitiallyExpanded
        resources={resources}
        resourceLabelContent={(arg) => {
          const resource = arg.resource;
          if (resource.extendedProps.kind !== "team") return <PersonLabel name={resource.title} />;
          const open = detail === "people" || expanded.has(resource.id);
          return (
            <button
              type="button"
              aria-expanded={open}
              aria-label={t("planning.toggleTeam", { name: resource.title })}
              className="flex items-center gap-1 font-medium"
              disabled={detail === "people"}
              onClick={() => onToggleTeam(resource.id)}
            >
              {detail === "teams" &&
                (open ? (
                  <ChevronDown className="size-3.5" aria-hidden />
                ) : (
                  <ChevronRight className="size-3.5" aria-hidden />
                ))}
              {resource.title}
              <span className="text-xs font-normal text-muted-foreground">
                · {resource.extendedProps.count as number}
              </span>
            </button>
          );
        }}
        events={events}
        eventContent={(arg) => {
          // Refonte 2 : carte à liseré de priorité, jauge de charge d'équipe ; fonds par défaut.
          const props = arg.event.extendedProps;
          if (props.kind === "team-load")
            return <TeamLoadGauge load={props.load as TeamLoad} label={props.label as string} />;
          if (props.kind === "assignment")
            return (
              <AssignmentCard
                code={props.code as string}
                title={props.title as string}
                machineCode={props.machineCode as string | null}
                outOfWeek={Boolean(props.outOfWeek)}
                look={props.look as AssignmentLook}
              />
            );
          return undefined;
        }}
        slotMinTime={hours.slotMinTime}
        scrollTime={hours.slotMinTime}
        slotMaxTime={hours.slotMaxTime}
        height="auto"
        editable
        droppable
        eventResourceEditable
        nowIndicator
        datesSet={(info: DatesSetArg) => {
          const iso = (day: Date) =>
            `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`;
          onPosition({ view: info.view.type, date: iso(info.view.currentStart) });
          const end = new Date(info.end.getTime() - 86_400_000);
          onRange({ from: iso(info.start), to: iso(end) });
        }}
        eventDragStart={(info) => {
          const week = info.event.extendedProps.dueWeek as DueWeek | null | undefined;
          if (week) onDragging(week);
        }}
        eventDragStop={() => onDragging(null)}
        eventDrop={(info) => void move(info)}
        eventResize={(info) => void move(info)}
        eventReceive={(info) => void receive(info)}
        eventClick={(info) => {
          const workOrder = info.event.extendedProps.workOrder as string | undefined;
          if (workOrder)
            void navigate({
              to: "/work-orders/$workOrderId",
              params: { workOrderId: workOrder },
            });
        }}
      />
    </div>
  );
}
