import { useNavigate } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { PageHeader } from "@/components/page/PageHeader";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import {
  useAssetPosition,
  useFloorPlan,
  useFloorPlans,
  useLayers,
  useHeatmap,
  useLive,
  usePlaceMachine,
  usePlaceWarehouse,
  usePlanImage,
  type FloorPlan,
} from "./api";
import { inside, metres, planSize, STATUS_COLORS, type Point } from "./geometry";
import { MachineSummaryPanel } from "./MachineSummaryPanel";
import { errorText } from "./options";
import { CalibrateDialog, NewPlanDialog, SafetyPointDialog, ZoneDialog } from "./PlanDialogs";
import { PlanEditPanel, type Selection, type Tool } from "./PlanEditPanel";
import { PlanMap, type MapMachine } from "./PlanMap";

export type FloorPlanSearch = { site?: string; plan?: string; asset?: string };

const VIEW = "locations.view_floorplan";
const CHANGE = "locations.change_floorplan";
const STATUSES = ["IN_SERVICE", "BROKEN_DOWN", "IN_MAINTENANCE", "STOPPED"] as const;
const LAYERS = ["machines", "zones", "safety", "warehouses"] as const;
type LayerKey = (typeof LAYERS)[number];

/** Plan d'usine interactif (SPEC 4.3, lot 19.1) : consultation en direct et mode édition. */
export function FloorPlansPage({ search }: { search: FloorPlanSearch }) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const [current] = useCurrentSite();
  const sites = (me?.sites ?? []).filter((row) => hasPerm(me, VIEW, row.id));
  // « Voir sur le plan » depuis une fiche ou un OT : le plan de la machine si l'adresse n'en
  // donne pas.
  const { data: assetPosition } = useAssetPosition(search.plan ? null : search.asset);
  const wantedPlan = search.plan ?? assetPosition?.floor_plan;
  const { data: searchedPlan } = useFloorPlan(wantedPlan);
  const site: string | undefined =
    search.site ??
    searchedPlan?.site ??
    (sites.some((row) => row.id === current) ? (current ?? undefined) : sites[0]?.id);
  const { data: plans = [], isPending: plansPending } = useFloorPlans(site);
  const planId = wantedPlan ?? plans[0]?.id;
  const { data: plan } = useFloorPlan(planId);
  const { data: layers } = useLayers(planId);
  const { data: live } = useLive(planId);
  const imageUrl = usePlanImage(plan);
  const canAdd = hasPerm(me, "locations.add_floorplan", site);
  const canEdit = hasPerm(me, CHANGE, site);

  const [editing, setEditing] = useState(false);
  const [creating, setCreating] = useState(false);
  const [selection, setSelection] = useState<Selection>(
    search.asset ? { kind: "machine", id: search.asset } : null,
  );
  const [focusId, setFocusId] = useState<string | null>(search.asset ?? null);
  const [visible, setVisible] = useState<Record<LayerKey, boolean>>({
    machines: true,
    zones: true,
    safety: true,
    warehouses: true,
  });
  const [filters, setFilters] = useState({ status: "", family: "", criticality: "", late: false });
  const [heatMetric, setHeatMetric] = useState<"" | "failures" | "costs">("");
  const { data: heat } = useHeatmap(planId, heatMetric);
  const heatOf = new Map((heat?.zones ?? []).map((row) => [row.zone, row]));
  const [query, setQuery] = useState("");
  const [tool, setTool] = useState<Tool | null>(null);
  const [draft, setDraft] = useState<Point[]>([]);
  const [pending, setPending] = useState<
    | { kind: "calibrate"; points: [Point, Point] }
    | { kind: "zone" | "point"; points: Point[] }
    | null
  >(null);
  const place = usePlaceMachine();
  const placeWarehouse = usePlaceWarehouse();

  const size = plan ? planSize(plan) : { width: 0, height: 0, unit: 1 };
  const liveById = useMemo(
    () => new Map((live?.machines ?? []).map((row) => [row.id, row])),
    [live],
  );
  const families = useMemo(() => {
    const names = new Map<string, string>();
    for (const row of layers?.machines ?? [])
      if (row.family) names.set(row.family, row.family_name);
    return [...names.entries()].sort((a, b) => a[1].localeCompare(b[1]));
  }, [layers]);

  const machines: MapMachine[] = useMemo(
    () =>
      (layers?.machines ?? [])
        .map((row) => {
          const state = liveById.get(row.id);
          return {
            id: row.id,
            code: row.code,
            name: row.name,
            status: state?.status ?? row.status,
            criticality: row.criticality,
            family: row.family,
            x: Number(row.x_m),
            y: Number(row.y_m),
            rotation: row.rotation_deg,
            width: row.width_m ? Number(row.width_m) : null,
            depth: row.depth_m ? Number(row.depth_m) : null,
            openOrders: state?.open_work_orders ?? 0,
            overdueOrders: state?.overdue_work_orders ?? 0,
          };
        })
        .filter(
          (row) =>
            (!filters.status || row.status === filters.status) &&
            (!filters.family || row.family === filters.family) &&
            (!filters.criticality || row.criticality === filters.criticality) &&
            (!filters.late || row.overdueOrders > 0),
        ),
    [layers, liveById, filters],
  );

  function go(next: FloorPlanSearch) {
    setSelection(null);
    setFocusId(null);
    setTool(null);
    setDraft([]);
    void navigate({ to: "/floor-plans", search: next });
  }

  function findMachine(event: React.FormEvent) {
    event.preventDefault();
    const text = query.trim().toLowerCase();
    if (!text) return;
    const rows = layers?.machines ?? [];
    const match =
      rows.find((row) => row.code.toLowerCase() === text) ??
      rows.find(
        (row) => row.code.toLowerCase().startsWith(text) || row.name.toLowerCase().includes(text),
      );
    if (!match) {
      toast.error(t("floorPlans.notFound", { query: query.trim() }));
      return;
    }
    setFilters({ status: "", family: "", criticality: "", late: false });
    setVisible((current) => ({ ...current, machines: true }));
    setSelection({ kind: "machine", id: match.id });
    setFocusId(match.id);
  }

  async function onMapClick(point: Point) {
    if (!plan || !tool) return;
    if (!inside(point, size)) {
      toast.error(t("floorPlans.outside"));
      return;
    }
    if (tool.kind === "calibrate") {
      const points = [...draft, point];
      if (points.length === 2) {
        setPending({ kind: "calibrate", points: [points[0], points[1]] });
        setDraft([]);
        setTool(null);
      } else setDraft(points);
      return;
    }
    if (tool.kind === "zone") {
      setDraft((points) => [...points, point]);
      return;
    }
    if (tool.kind === "point") {
      setPending({ kind: "point", points: [point] });
      setTool(null);
      return;
    }
    try {
      if (tool.kind === "place") {
        await place.mutateAsync({
          assetId: tool.assetId,
          body: {
            floor_plan: plan.id,
            x_m: metres(point.x),
            y_m: metres(point.y),
            rotation_deg: 0,
            reason: "",
          },
        });
        setSelection({ kind: "machine", id: tool.assetId });
        toast.success(t("floorPlans.machinePlaced", { code: tool.code }));
      } else {
        await placeWarehouse.mutateAsync({
          id: tool.id,
          body: { floor_plan: plan.id, x_m: metres(point.x), y_m: metres(point.y) },
        });
      }
    } catch (failure) {
      toast.error(errorText(failure, t("common.unexpectedError")));
    }
    setTool(null);
  }

  async function onMachineDrag(id: string, point: Point) {
    if (!plan) return;
    const row = layers?.machines.find((machine) => machine.id === id);
    try {
      await place.mutateAsync({
        assetId: id,
        body: {
          floor_plan: plan.id,
          x_m: metres(point.x),
          y_m: metres(point.y),
          rotation_deg: row?.rotation_deg ?? 0,
          width_m: row?.width_m ?? null,
          depth_m: row?.depth_m ?? null,
          reason: "",
        },
      });
      toast.success(t("floorPlans.machineMoved"));
    } catch (failure) {
      toast.error(errorText(failure, t("common.unexpectedError")));
    }
  }

  function chooseTool(next: Tool | null) {
    setTool(next);
    setDraft([]);
  }

  const banner = planBanner(plan, editing, t);

  return (
    <div className="grid gap-4">
      <PageHeader
        title={t("floorPlans.title")}
        description={t("floorPlans.description")}
        actions={
          <>
            {canAdd && site && (
              <Button variant="outline" onClick={() => setCreating(true)}>
                {t("floorPlans.newPlan")}
              </Button>
            )}
            {canEdit && plan && (
              <Button
                variant={editing ? "default" : "outline"}
                onClick={() => {
                  setEditing((value) => !value);
                  chooseTool(null);
                }}
              >
                {editing ? t("floorPlans.stopEditing") : t("common.edit")}
              </Button>
            )}
          </>
        }
      >
        <div className="flex flex-wrap items-end gap-3">
          <div className="grid gap-1">
            <Label htmlFor="plan-site">{t("floorPlans.site")}</Label>
            <NativeSelect
              id="plan-site"
              value={site ?? ""}
              onChange={(event) => go({ site: event.target.value })}
            >
              {sites.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {`${row.code} · ${row.name}`}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </div>
          <div className="grid gap-1">
            <Label htmlFor="plan-select">{t("floorPlans.plan")}</Label>
            <NativeSelect
              id="plan-select"
              value={planId ?? ""}
              onChange={(event) => go({ site, plan: event.target.value })}
            >
              {plans.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {`${row.location_code} · ${row.name}`}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </div>
          <form className="grid gap-1" onSubmit={findMachine} role="search">
            <Label htmlFor="plan-find">{t("floorPlans.whereIs")}</Label>
            <div className="flex gap-2">
              <Input
                id="plan-find"
                list="plan-machines"
                value={query}
                placeholder="PR-400"
                className="w-40"
                onChange={(event) => setQuery(event.target.value)}
              />
              <datalist id="plan-machines">
                {layers?.machines.map((row) => (
                  <option key={row.id} value={row.code}>
                    {row.name}
                  </option>
                ))}
              </datalist>
              <Button type="submit" variant="outline">
                {t("floorPlans.find")}
              </Button>
            </div>
          </form>
        </div>
      </PageHeader>

      {plan && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
          <fieldset className="flex flex-wrap items-center gap-3">
            <legend className="sr-only">{t("floorPlans.layers")}</legend>
            {LAYERS.map((key) => (
              <span key={key} className="flex items-center gap-1.5">
                <Checkbox
                  id={`layer-${key}`}
                  checked={visible[key]}
                  onCheckedChange={(checked) =>
                    setVisible((current) => ({ ...current, [key]: checked === true }))
                  }
                />
                <Label htmlFor={`layer-${key}`}>{t(`floorPlans.layerNames.${key}`)}</Label>
              </span>
            ))}
          </fieldset>
          <NativeSelect
            aria-label={t("floorPlans.heatmap")}
            value={heatMetric}
            onChange={(event) => setHeatMetric(event.target.value as "" | "failures" | "costs")}
          >
            <NativeSelectOption value="">{t("floorPlans.heatNone")}</NativeSelectOption>
            <NativeSelectOption value="failures">{t("floorPlans.heatFailures")}</NativeSelectOption>
            <NativeSelectOption value="costs">{t("floorPlans.heatCosts")}</NativeSelectOption>
          </NativeSelect>
          {heatMetric === "costs" && heat && !heat.labor_included && (
            <span className="text-xs text-muted-foreground">
              {t("floorPlans.heatWithoutLabor")}
            </span>
          )}
          <NativeSelect
            aria-label={t("floorPlans.filterStatus")}
            value={filters.status}
            onChange={(event) =>
              setFilters((current) => ({ ...current, status: event.target.value }))
            }
          >
            <NativeSelectOption value="">{t("floorPlans.allStatuses")}</NativeSelectOption>
            {STATUSES.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`assets.statuses.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
          <NativeSelect
            aria-label={t("floorPlans.filterFamily")}
            value={filters.family}
            onChange={(event) =>
              setFilters((current) => ({ ...current, family: event.target.value }))
            }
          >
            <NativeSelectOption value="">{t("floorPlans.allFamilies")}</NativeSelectOption>
            {families.map(([id, label]) => (
              <NativeSelectOption key={id} value={id}>
                {label}
              </NativeSelectOption>
            ))}
          </NativeSelect>
          <NativeSelect
            aria-label={t("floorPlans.filterCriticality")}
            value={filters.criticality}
            onChange={(event) =>
              setFilters((current) => ({ ...current, criticality: event.target.value }))
            }
          >
            <NativeSelectOption value="">{t("floorPlans.allCriticalities")}</NativeSelectOption>
            {["A", "B", "C"].map((value) => (
              <NativeSelectOption key={value} value={value}>
                {value}
              </NativeSelectOption>
            ))}
          </NativeSelect>
          <span className="flex items-center gap-1.5">
            <Checkbox
              id="filter-late"
              checked={filters.late}
              onCheckedChange={(checked) =>
                setFilters((current) => ({ ...current, late: checked === true }))
              }
            />
            <Label htmlFor="filter-late">{t("floorPlans.lateOnly")}</Label>
          </span>
          <ul aria-label={t("floorPlans.legend")} className="flex flex-wrap gap-3 text-xs">
            {STATUSES.map((value) => (
              <li key={value} className="flex items-center gap-1">
                <span
                  aria-hidden
                  className="size-2.5 rounded-full"
                  style={{ backgroundColor: STATUS_COLORS[value] }}
                />
                {t(`assets.statuses.${value}`)}
              </li>
            ))}
          </ul>
        </div>
      )}

      {banner && (
        <p role="status" className="rounded-md border bg-muted/50 p-2 text-sm">
          {banner}
        </p>
      )}

      {!plansPending && plans.length === 0 ? (
        <p className="rounded-md border p-6 text-center text-sm text-muted-foreground">
          {canAdd ? t("floorPlans.noPlanCreate") : t("floorPlans.noPlan")}
        </p>
      ) : (
        plan && (
          <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
            <div className={`h-[65vh] min-h-[420px] ${tool ? "plan-tool" : ""}`}>
              {size.width > 0 ? (
                <PlanMap
                  imageUrl={imageUrl}
                  size={size}
                  machines={visible.machines ? machines : []}
                  zones={
                    visible.zones || heatMetric
                      ? (layers?.zones ?? []).map((zone) => {
                          const hot = heatMetric ? heatOf.get(zone.id) : undefined;
                          return {
                            id: zone.id,
                            name: zone.name,
                            type: zone.zone_type,
                            color: zone.color ?? "",
                            polygon: zone.polygon.map(([x, y]) => ({ x, y })),
                            ...(hot
                              ? {
                                  heat: Number(hot.intensity),
                                  heatLabel:
                                    heatMetric === "failures"
                                      ? t("floorPlans.heatFailureCount", {
                                          count: Number(hot.value),
                                        })
                                      : `${Number(hot.value).toLocaleString(i18n.language)} TND`,
                                }
                              : {}),
                          };
                        })
                      : []
                  }
                  points={
                    visible.safety
                      ? (layers?.safety_points ?? []).map((point) => ({
                          id: point.id,
                          code: point.code,
                          label: point.label,
                          type: point.point_type,
                          x: Number(point.x_m),
                          y: Number(point.y_m),
                        }))
                      : []
                  }
                  warehouses={
                    visible.warehouses
                      ? (layers?.warehouses ?? []).map((row) => ({
                          id: row.id,
                          code: row.code,
                          name: row.name,
                          x: Number(row.x_m),
                          y: Number(row.y_m),
                        }))
                      : []
                  }
                  selectedId={selection?.kind === "machine" ? selection.id : null}
                  focusId={focusId}
                  draft={draft}
                  draftClosed={tool?.kind === "zone"}
                  draggable={editing && !tool}
                  onMapClick={(point) => void onMapClick(point)}
                  onMachineClick={(id) => {
                    if (!tool) setSelection({ kind: "machine", id });
                  }}
                  onMachineDrag={(id, point) => void onMachineDrag(id, point)}
                />
              ) : (
                <div className="grid h-full place-items-center rounded-lg border text-sm text-muted-foreground">
                  {t("common.loading")}
                </div>
              )}
            </div>
            <div className="grid min-w-0 content-start gap-3">
              {editing ? (
                <PlanEditPanel
                  key={plan.id}
                  plan={plan}
                  layers={layers}
                  tool={tool}
                  draftCount={draft.length}
                  selection={selection}
                  onTool={chooseTool}
                  onSelect={setSelection}
                  onFinishZone={() => {
                    setPending({ kind: "zone", points: draft });
                    setTool(null);
                  }}
                  onUndoPoint={() => setDraft((points) => points.slice(0, -1))}
                  onDeleted={() => {
                    setEditing(false);
                    go({ site });
                  }}
                />
              ) : selection?.kind === "machine" ? (
                <MachineSummaryPanel
                  assetId={selection.id}
                  health={liveById.get(selection.id)?.health ?? null}
                  onClose={() => {
                    setSelection(null);
                    setFocusId(null);
                  }}
                />
              ) : (
                <p className="rounded-lg border p-3 text-sm text-muted-foreground">
                  {t("floorPlans.clickHint", { count: layers?.machines.length ?? 0 })}
                </p>
              )}
            </div>
          </div>
        )
      )}

      {creating && site && (
        <NewPlanDialog
          site={site}
          existing={plans}
          onCreated={(created) => {
            setCreating(false);
            setEditing(true);
            go({ site, plan: created.id });
          }}
          onClose={() => setCreating(false)}
        />
      )}
      {plan && pending?.kind === "calibrate" && (
        <CalibrateDialog
          plan={plan}
          points={pending.points}
          unit={size.unit}
          onDone={() => setPending(null)}
          onClose={() => setPending(null)}
        />
      )}
      {plan && pending?.kind === "zone" && (
        <ZoneDialog
          plan={plan}
          polygon={pending.points}
          onSaved={() => {
            setPending(null);
            setDraft([]);
          }}
          onClose={() => {
            setPending(null);
            setDraft([]);
          }}
        />
      )}
      {plan && pending?.kind === "point" && (
        <SafetyPointDialog
          plan={plan}
          at={pending.points[0]}
          onSaved={() => setPending(null)}
          onClose={() => setPending(null)}
        />
      )}
    </div>
  );
}

function planBanner(
  plan: FloorPlan | undefined,
  editing: boolean,
  t: (key: string, options?: Record<string, unknown>) => string,
): string | null {
  if (!plan) return null;
  if (plan.status === "CONVERTING") return t("floorPlans.converting");
  if (plan.status === "FAILED") return plan.status_message || t("floorPlans.failed");
  if (!plan.is_calibrated)
    return editing ? t("floorPlans.calibrateFirst") : t("floorPlans.notCalibrated");
  return null;
}
