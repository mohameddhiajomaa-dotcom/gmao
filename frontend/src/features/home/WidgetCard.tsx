import { Link } from "@tanstack/react-router";
import { ArrowDown, ArrowUp, EyeOff } from "lucide-react";
import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatHours, formatMoney, formatRatio } from "@/features/kpis/format";
import { NewRequestDialog } from "@/features/work-requests/NewRequestDialog";
import { usePermission } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import {
  useWidget,
  type DashboardWidget,
  type FilterField,
  type WidgetData,
  type WidgetFilters,
  type WidgetItem,
} from "./dashboard-api";
import { WidgetFilter } from "./WidgetFilter";

/** Liste complète derrière « Voir tout », par widget. */
const SEE_ALL: Record<string, { to: string; search?: Record<string, boolean | string> }> = {
  my_work_orders: { to: "/work-orders", search: { mine: true } },
  team_work_orders: { to: "/work-orders" },
  overdue_work_orders: { to: "/work-orders", search: { overdue: true } },
  unassigned_work_orders: { to: "/work-orders" },
  pending_approvals: { to: "/work-orders" },
  backlog: { to: "/work-orders" },
  wo_by_status: { to: "/work-orders" },
  parts_to_prepare: { to: "/work-orders" },
  requests_to_triage: { to: "/requests/triage" },
  my_requests: { to: "/requests" },
  stopped_machines: { to: "/assets" },
  site_kpis: { to: "/indicators" },
  month_costs: { to: "/indicators" },
  top_machines: { to: "/indicators" },
  // Stock et achats (lot 12.2)
  stock_alerts: { to: "/stock", search: { alert: "below_reorder_point" } },
  expected_receipts: { to: "/stock/receptions" },
  counts_to_do: { to: "/stock/counts" },
  purchase_requests_to_process: { to: "/purchasing/requests" },
  purchase_request_approvals: { to: "/purchasing/requests" },
  late_orders: { to: "/purchasing/tracking" },
  supply_risks: { to: "/purchasing/supply-risks" },
  supplier_on_time: { to: "/purchasing/supplier-ranking" },
  // Personnel (lot 13.2)
  on_call: { to: "/on-call" },
  expiring_certifications: { to: "/certifications" },
  component_life: { to: "/assets" },
  pm_this_week: { to: "/preventive/plans" },
  // Phase 2B (lot 19.2)
  parameter_approvals: { to: "/parameter-changes" },
  rotable_repairs: { to: "/stock/rotables" },
  // Phase 3 (lot 21.1)
  rfqs_in_progress: { to: "/purchasing/rfqs" },
  // Lot 23.1
  ppe_renewals: { to: "/certifications" },
  upcoming_trainings: { to: "/trainings" },
  timesheets_to_validate: { to: "/timesheets" },
  parameter_alerts: { to: "/assets" },
  assignments_to_reassign: { to: "/planning" },
  week_load: { to: "/planning" },
  training_needs: { to: "/skills" },
  // Phase 3 (lot 26.4)
  open_incidents: { to: "/safety/incidents" },
  fmea_actions: { to: "/reliability/fmeas" },
  // Phase 4 (lot 27.1)
  open_alerts: { to: "/monitoring" },
  machine_health: { to: "/health" },
  // Lot 29.1
  predictive: { to: "/health" },
};

const INDICATORS = new Set(["site_kpis", "month_costs", "top_machines"]);
const PRESETS: Record<string, string> = {
  last_3_months: "last3m",
  last_12_months: "last12m",
  this_year: "thisYear",
};

function iso(day: Date): string {
  const month = String(day.getMonth() + 1).padStart(2, "0");
  return `${day.getFullYear()}-${month}-${String(day.getDate()).padStart(2, "0")}`;
}

/** Filtre de la carte traduit pour la page Indicateurs (un seul site, une seule machine). */
function indicatorsSearch(filters: WidgetFilters): Record<string, string> {
  const search: Record<string, string> = {};
  if (filters.sites.length === 1) search.site = filters.sites[0];
  if (filters.machines.length === 1) search.asset = filters.machines[0];
  if (filters.period in PRESETS) {
    search.period = PRESETS[filters.period];
    return search;
  }
  const today = new Date();
  const first = new Date(today.getFullYear(), today.getMonth(), 1);
  if (filters.period === "this_month") {
    Object.assign(search, { period: "custom", from: iso(first), to: iso(today) });
  } else if (filters.period === "last_month") {
    const start = new Date(today.getFullYear(), today.getMonth() - 1, 1);
    const end = new Date(today.getFullYear(), today.getMonth(), 0);
    Object.assign(search, { period: "custom", from: iso(start), to: iso(end) });
  } else if (filters.period === "custom" && filters.from && filters.to) {
    Object.assign(search, { period: "custom", from: filters.from, to: filters.to });
  }
  return search;
}

export type Controls = {
  editing: boolean;
  first: boolean;
  last: boolean;
  onUp: () => void;
  onDown: () => void;
  onHide: () => void;
};

/** Un widget de l'accueil : chiffres clés puis lignes, chacune menant à sa fiche. */
export function WidgetCard({
  widget,
  controls,
  filters,
  onFilters,
}: {
  widget: DashboardWidget;
  controls: Controls;
  filters: WidgetFilters;
  onFilters: (filters: WidgetFilters) => void;
}) {
  const { t } = useTranslation();
  const { data, isPending, isError, refetch } = useWidget(widget.code, filters);
  const titleId = `widget-${widget.code}`;
  const canPlan = usePermission("work.plan_workorder");
  const canPlanTeam = usePermission("work.execute_team_workorder");
  // Le backlog mène au Planning pour qui planifie, à la liste des OT sinon (audit, défaut 140).
  const seeAll =
    widget.code === "backlog" && (canPlan || canPlanTeam)
      ? { to: "/planning" }
      : SEE_ALL[widget.code];
  const fields = (widget.fields ?? []) as FilterField[];
  const title = data?.title ?? widget.title;
  const search = INDICATORS.has(widget.code) ? indicatorsSearch(filters) : seeAll?.search;
  return (
    <section
      aria-labelledby={titleId}
      className="grid content-start gap-3 rounded-xl border bg-card p-4 shadow-xs"
    >
      <header className="flex flex-wrap items-center justify-between gap-2">
        <span className="flex items-center gap-2">
          <h2 id={titleId} className="font-semibold">
            {title}
          </h2>
          {data && data.total > 0 && data.items.length > 0 && (
            <span className="rounded-full bg-primary/10 px-2 py-0.5 text-xs font-semibold text-primary tabular-nums">
              {data.total}
            </span>
          )}
        </span>
        {controls.editing ? (
          <span className="flex gap-1">
            <IconButton
              label={t("home.moveUp", { title: widget.title })}
              disabled={controls.first}
              onClick={controls.onUp}
            >
              <ArrowUp className="size-4" />
            </IconButton>
            <IconButton
              label={t("home.moveDown", { title: widget.title })}
              disabled={controls.last}
              onClick={controls.onDown}
            >
              <ArrowDown className="size-4" />
            </IconButton>
            <IconButton label={t("home.hide", { title: widget.title })} onClick={controls.onHide}>
              <EyeOff className="size-4" />
            </IconButton>
          </span>
        ) : (
          <span className="flex items-center gap-3">
            {fields.length > 0 && (
              <WidgetFilter
                code={widget.code}
                title={title}
                fields={fields}
                filters={filters}
                onConfirm={onFilters}
              />
            )}
            {seeAll && data && data.total > 0 && (
              <Link
                to={seeAll.to}
                search={search}
                className="text-sm text-primary underline-offset-2 hover:underline"
              >
                {t("home.seeAll", { count: data.total })}
              </Link>
            )}
          </span>
        )}
      </header>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : isError || !data ? (
        <div className="flex items-center gap-2 text-sm">
          <span className="text-destructive">{t("home.unavailable")}</span>
          <Button size="sm" variant="outline" onClick={() => refetch()}>
            {t("home.retry")}
          </Button>
        </div>
      ) : (
        <WidgetBody code={widget.code} data={data} />
      )}
    </section>
  );
}

function IconButton({
  label,
  disabled,
  onClick,
  children,
}: {
  label: string;
  disabled?: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <Button
      size="icon"
      variant="ghost"
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onClick}
    >
      {children}
    </Button>
  );
}

function WidgetBody({ code, data }: { code: string; data: WidgetData }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [requesting, setRequesting] = useState(false);
  const language = i18n.resolvedLanguage ?? "fr";
  const currency = me?.organisation?.currency ?? "TND";
  const format = (value: number | null, unit: string) => {
    if (unit === "h") return formatHours(value, language);
    if (unit === "%") return formatRatio(value, language);
    if (unit === "TND") return formatMoney(value, language, currency);
    return value == null ? "—" : new Intl.NumberFormat(language).format(value);
  };
  const empty = data.items.length === 0 && data.values.length === 0;
  return (
    <div className="grid gap-3">
      {data.values.length > 0 && (
        <dl className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {data.values.map((row) => (
            <div key={row.key} className="grid gap-0.5 rounded-lg bg-muted/40 p-2">
              <dt className="text-xs text-muted-foreground">{row.label}</dt>
              <dd className="font-semibold tabular-nums">{format(row.value, row.unit)}</dd>
            </div>
          ))}
        </dl>
      )}
      {data.items.length > 0 && (
        <ul className="grid gap-2 text-sm">
          {data.items.map((row) => (
            <li key={`${row.kind}-${row.id}-${row.code}`} className="grid gap-0.5">
              <span className="flex flex-wrap items-center gap-2">
                <ItemLink code={code} item={row} />
                {row.state_label && (
                  <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                    <span
                      aria-hidden
                      className="size-2 rounded-full"
                      style={{ backgroundColor: row.color || "#9ca3af" }}
                    />
                    {row.state_label}
                  </span>
                )}
                {row.overdue && <Badge variant="destructive">{t("home.overdue")}</Badge>}
              </span>
              {row.detail && <span className="text-xs text-muted-foreground">{row.detail}</span>}
            </li>
          ))}
        </ul>
      )}
      {empty && <p className="text-sm text-muted-foreground">{t("home.nothing")}</p>}
      {code === "my_requests" && (
        <div>
          <Button size="sm" onClick={() => setRequesting(true)}>
            {t("home.newRequest")}
          </Button>
          {requesting && (
            <NewRequestDialog onOpenChange={(open) => !open && setRequesting(false)} />
          )}
        </div>
      )}
    </div>
  );
}

function ItemLink({ code, item }: { code: string; item: WidgetItem }) {
  const label = (
    <>
      {item.code && <span className="font-mono">{item.code}</span>}
      {item.code && item.title ? " · " : ""}
      {item.title}
    </>
  );
  const className = "underline-offset-2 hover:underline";
  if (!item.id) return <span>{label}</span>;
  if (item.kind === "work_order" || item.kind === "item") {
    return (
      <Link to="/work-orders/$workOrderId" params={{ workOrderId: item.id }} className={className}>
        {label}
      </Link>
    );
  }
  if (item.kind === "spare_part") {
    return (
      <Link
        to="/items/$itemId"
        params={{ itemId: item.id }}
        search={{ tab: "replenishment" }}
        className={className}
      >
        {label}
      </Link>
    );
  }
  if (item.kind === "purchase_request") {
    return (
      <Link
        to="/purchasing/requests/$requestId"
        params={{ requestId: item.id }}
        className={className}
      >
        {label}
      </Link>
    );
  }
  if (item.kind === "purchase_order") {
    return (
      <Link to="/purchasing/orders/$orderId" params={{ orderId: item.id }} className={className}>
        {label}
      </Link>
    );
  }
  if (item.kind === "rfq") {
    return (
      <Link to="/purchasing/rfqs/$rfqId" params={{ rfqId: item.id }} className={className}>
        {label}
      </Link>
    );
  }
  if (item.kind === "serial_unit") {
    return (
      <Link to="/stock/serial-units/$unitId" params={{ unitId: item.id }} className={className}>
        {label}
      </Link>
    );
  }
  if (item.kind === "stock_count") {
    return (
      <Link to="/stock/counts/$countId" params={{ countId: item.id }} className={className}>
        {label}
      </Link>
    );
  }
  if (item.kind === "certification" || item.kind === "induction") {
    return (
      <Link to="/employees/$employeeId" params={{ employeeId: item.id }} className={className}>
        {label}
      </Link>
    );
  }
  if (item.kind === "timesheet") {
    return (
      <Link to="/timesheets" className={className}>
        {label}
      </Link>
    );
  }
  if (item.kind === "measurement_alert") {
    return (
      <Link to="/monitoring" search={{ alert: item.id ?? undefined }} className={className}>
        {label}
      </Link>
    );
  }
  if (item.kind === "incident") {
    return (
      <Link to="/safety/incidents" className={className}>
        {label}
      </Link>
    );
  }
  if (item.kind === "fmea") {
    return (
      <Link to="/reliability/fmeas/$fmeaId" params={{ fmeaId: item.id }} className={className}>
        {label}
      </Link>
    );
  }
  if (item.kind === "training") {
    return (
      <Link to="/trainings" className={className}>
        {label}
      </Link>
    );
  }
  if (item.kind === "on_call_shift") {
    return (
      <Link to="/on-call" className={className}>
        {label}
      </Link>
    );
  }
  if (item.kind === "employee") {
    return (
      <Link to="/employees/$employeeId" params={{ employeeId: item.id }} className={className}>
        {label}
      </Link>
    );
  }
  if (item.kind === "asset") {
    // La santé des machines (lot 28) et le prédictif (lot 29.1) ouvrent l'onglet « Santé ».
    return (
      <Link
        to="/assets/$assetId"
        params={{ assetId: item.id }}
        search={code === "machine_health" || code === "predictive" ? { tab: "health" } : undefined}
        className={className}
      >
        {label}
      </Link>
    );
  }
  return (
    <Link
      to={code === "requests_to_triage" ? "/requests/triage" : "/requests"}
      className={className}
    >
      {label}
    </Link>
  );
}
