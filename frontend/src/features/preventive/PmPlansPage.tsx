import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useMeasurementPoints } from "@/features/monitoring/api";
import { useLookupOptions } from "@/features/work-orders/api";
import { api } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import { formatDay } from "@/lib/format";
import { cn } from "@/lib/utils";
import { PageHeader } from "@/components/page/PageHeader";
import { RowActions } from "@/components/page/RowActions";
import { StatTiles } from "@/components/page/StatTiles";
import { FilterBar } from "@/features/filters/FilterBar";
import { useListFilter } from "@/features/filters/list-filter";
import { sameTree, type ConditionTree } from "@/features/filters/types";
import {
  useGenerateNow,
  useJobPlans,
  usePmPlanAction,
  usePmPlans,
  usePmSummary,
  useRoutes,
  useSavePmPlan,
  useSiteMachines,
  type PMPlan,
} from "./api";
import { PlanScheduleDialog } from "./PlanScheduleDialog";

function firstError(error: unknown, fallback: string): string {
  if (!isApiError(error)) return fallback;
  const first = Object.values(error.errors ?? {})[0];
  return Array.isArray(first) ? String(first[0]) : error.detail;
}

function useMachineMeters(asset: string) {
  return useQuery({
    queryKey: ["assets", "meters", asset],
    enabled: Boolean(asset),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/meters/", {
        params: { query: { asset, page_size: 50 } },
      });
      if (error || !data) throw error ?? new Error("Compteurs indisponibles");
      return data.results;
    },
  });
}

/** « Tous les 3 mois », « Toutes les 500 h » : résumé lisible des déclencheurs. */
function TriggerSummary({ plan }: { plan: PMPlan }) {
  const { t } = useTranslation();
  return (
    <>
      {plan.triggers
        .map((trigger) =>
          trigger.trigger_type === "CONDITION"
            ? t("preventive.onCondition", {
                point: trigger.measurement_point_code ?? "",
                level: t(`preventive.levels.${trigger.condition_level || "ALARM"}`),
              })
            : trigger.trigger_type === "TIME"
              ? t("preventive.everyTime", {
                  value: trigger.interval_value,
                  unit: t(`preventive.units.${trigger.interval_unit}`),
                })
              : t("preventive.everyMeter", {
                  value: Number(trigger.meter_interval),
                  meter: trigger.meter_code ?? "",
                }),
        )
        .join(" · ")}
    </>
  );
}

function PmPlanEditor({
  site,
  onOpenChange,
}: {
  site: string;
  onOpenChange: (o: boolean) => void;
}) {
  const { t, i18n } = useTranslation();
  const { data: jobPlans = [] } = useJobPlans();
  const { data: machines = [] } = useSiteMachines(site);
  const { data: types = [] } = useLookupOptions("wo_type");
  const save = useSavePmPlan();
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [jobPlan, setJobPlan] = useState("");
  const [asset, setAsset] = useState("");
  const [targetKind, setTargetKind] = useState<"asset" | "route">("asset");
  const [route, setRoute] = useState("");
  const { data: routes = [] } = useRoutes(site);
  const [woType, setWoType] = useState("");
  const [lead, setLead] = useState("7");
  const [kind, setKind] = useState<"TIME" | "METER" | "CONDITION">("TIME");
  const [point, setPoint] = useState("");
  const [level, setLevel] = useState("ALARM");
  const { data: points = [] } = useMeasurementPoints(
    { asset },
    kind === "CONDITION" && Boolean(asset),
  );
  const [interval, setInterval] = useState("1");
  const [unit, setUnit] = useState("MONTH");
  const [mode, setMode] = useState("FIXED");
  const [anchor, setAnchor] = useState("");
  const [meter, setMeter] = useState("");
  const { data: meters = [] } = useMachineMeters(asset);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setError(null);
    const trigger =
      kind === "TIME"
        ? {
            trigger_type: "TIME",
            interval_value: Number(interval),
            interval_unit: unit,
            schedule_mode: mode,
            anchor_date: anchor || null,
          }
        : kind === "CONDITION"
          ? { trigger_type: "CONDITION", measurement_point: point || null, condition_level: level }
          : { trigger_type: "METER", meter: meter || null, meter_interval: interval };
    try {
      await save.mutateAsync({
        body: {
          site,
          code,
          name,
          job_plan: jobPlan,
          asset: targetKind === "asset" ? asset || null : null,
          route: targetKind === "route" ? route || null : null,
          wo_type: woType,
          lead_time_days: Number(lead) || 0,
          triggers: [trigger],
        } as never,
      });
      toast.success(t("preventive.saved"));
      onOpenChange(false);
    } catch (caught) {
      setError(firstError(caught, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t("preventive.newPlan")}</DialogTitle>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          <div className="grid gap-4 sm:grid-cols-3">
            <Field id="pm-code" label={t("preventive.code")}>
              <Input id="pm-code" value={code} onChange={(e) => setCode(e.target.value)} />
            </Field>
            <div className="sm:col-span-2">
              <Field id="pm-name" label={t("preventive.name")}>
                <Input id="pm-name" value={name} onChange={(e) => setName(e.target.value)} />
              </Field>
            </div>
            <Field id="pm-job-plan" label={t("preventive.jobPlan")}>
              <NativeSelect
                id="pm-job-plan"
                className="w-full"
                value={jobPlan}
                onChange={(e) => setJobPlan(e.target.value)}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {jobPlans
                  .filter((row) => row.status === "ACTIVE")
                  .map((row) => (
                    <NativeSelectOption key={row.id} value={row.id}>
                      {`${row.code} · ${row.name}`}
                    </NativeSelectOption>
                  ))}
              </NativeSelect>
            </Field>
            <Field id="pm-target-kind" label={t("preventive.target")}>
              <NativeSelect
                id="pm-target-kind"
                className="w-full"
                value={targetKind}
                onChange={(e) => setTargetKind(e.target.value as "asset" | "route")}
              >
                <NativeSelectOption value="asset">{t("preventive.machine")}</NativeSelectOption>
                <NativeSelectOption value="route">{t("preventive.route")}</NativeSelectOption>
              </NativeSelect>
            </Field>
            {targetKind === "asset" ? (
              <Field id="pm-asset" label={t("preventive.machine")}>
                <NativeSelect
                  id="pm-asset"
                  className="w-full"
                  value={asset}
                  onChange={(e) => setAsset(e.target.value)}
                >
                  <NativeSelectOption value="">—</NativeSelectOption>
                  {machines.map((row) => (
                    <NativeSelectOption key={row.id} value={row.id}>
                      {`${row.code} · ${row.name}`}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
            ) : (
              <Field id="pm-route" label={t("preventive.route")}>
                <NativeSelect
                  id="pm-route"
                  className="w-full"
                  value={route}
                  onChange={(e) => setRoute(e.target.value)}
                >
                  <NativeSelectOption value="">—</NativeSelectOption>
                  {routes.map((row) => (
                    <NativeSelectOption key={row.id} value={row.id}>
                      {`${row.code} · ${row.name}`}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
            )}
            <Field id="pm-type" label={t("preventive.woType")}>
              <NativeSelect
                id="pm-type"
                className="w-full"
                value={woType}
                onChange={(e) => setWoType(e.target.value)}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {types.map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {(i18n.language.startsWith("en") && row.label_en) || row.label_fr || row.code}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
          </div>
          <fieldset className="grid gap-3 rounded-md border p-3">
            <legend className="px-1 text-sm font-medium">{t("preventive.trigger")}</legend>
            <NativeSelect
              aria-label={t("preventive.triggerType")}
              value={kind}
              onChange={(e) => {
                const next = e.target.value as "TIME" | "METER" | "CONDITION";
                setKind(next);
                // Un plan conditionnel crée des OT « Préventif conditionnel » (lot 27.2).
                const conditional = types.find((row) => row.code === "PCOND");
                if (next === "CONDITION" && conditional) setWoType(conditional.id);
              }}
            >
              <NativeSelectOption value="TIME">
                {t("preventive.triggerTypes.TIME")}
              </NativeSelectOption>
              <NativeSelectOption value="METER">
                {t("preventive.triggerTypes.METER")}
              </NativeSelectOption>
              <NativeSelectOption value="CONDITION">
                {t("preventive.triggerTypes.CONDITION")}
              </NativeSelectOption>
            </NativeSelect>
            {kind === "CONDITION" && (
              <div className="grid gap-3 sm:grid-cols-2">
                <Field id="pm-point" label={t("preventive.measurementPoint")}>
                  <NativeSelect
                    id="pm-point"
                    className="w-full"
                    value={point}
                    onChange={(e) => setPoint(e.target.value)}
                  >
                    <NativeSelectOption value="">—</NativeSelectOption>
                    {points.map((row) => (
                      <NativeSelectOption key={row.id} value={row.id}>
                        {`${row.code} · ${row.name}`}
                      </NativeSelectOption>
                    ))}
                  </NativeSelect>
                </Field>
                <Field id="pm-level" label={t("preventive.level")}>
                  <NativeSelect
                    id="pm-level"
                    className="w-full"
                    value={level}
                    onChange={(e) => setLevel(e.target.value)}
                  >
                    <NativeSelectOption value="WARNING">
                      {t("preventive.levels.WARNING")}
                    </NativeSelectOption>
                    <NativeSelectOption value="ALARM">
                      {t("preventive.levels.ALARM")}
                    </NativeSelectOption>
                  </NativeSelect>
                </Field>
              </div>
            )}
            {kind !== "CONDITION" && (
              <div className="grid gap-3 sm:grid-cols-4">
                <Field id="pm-interval" label={t("preventive.every")}>
                  <Input
                    id="pm-interval"
                    inputMode="numeric"
                    value={interval}
                    onChange={(e) => setInterval(e.target.value)}
                  />
                </Field>
                {kind === "TIME" ? (
                  <>
                    <Field id="pm-unit" label={t("preventive.unit")}>
                      <NativeSelect
                        id="pm-unit"
                        className="w-full"
                        value={unit}
                        onChange={(e) => setUnit(e.target.value)}
                      >
                        {(["DAY", "WEEK", "MONTH", "YEAR"] as const).map((value) => (
                          <NativeSelectOption key={value} value={value}>
                            {t(`preventive.units.${value}`)}
                          </NativeSelectOption>
                        ))}
                      </NativeSelect>
                    </Field>
                    <Field id="pm-mode" label={t("preventive.mode")}>
                      <NativeSelect
                        id="pm-mode"
                        className="w-full"
                        value={mode}
                        onChange={(e) => setMode(e.target.value)}
                      >
                        <NativeSelectOption value="FIXED">
                          {t("preventive.modes.FIXED")}
                        </NativeSelectOption>
                        <NativeSelectOption value="FLOATING">
                          {t("preventive.modes.FLOATING")}
                        </NativeSelectOption>
                      </NativeSelect>
                    </Field>
                    <Field id="pm-anchor" label={t("preventive.from")}>
                      <Input
                        id="pm-anchor"
                        type="date"
                        value={anchor}
                        onChange={(e) => setAnchor(e.target.value)}
                      />
                    </Field>
                  </>
                ) : (
                  <Field id="pm-meter" label={t("preventive.meter")}>
                    <NativeSelect
                      id="pm-meter"
                      className="w-full"
                      value={meter}
                      onChange={(e) => setMeter(e.target.value)}
                    >
                      <NativeSelectOption value="">—</NativeSelectOption>
                      {meters.map((row) => (
                        <NativeSelectOption key={row.id} value={row.id}>
                          {`${row.code} · ${row.name}`}
                        </NativeSelectOption>
                      ))}
                    </NativeSelect>
                  </Field>
                )}
              </div>
            )}
          </fieldset>
          <Field id="pm-lead" label={t("preventive.leadTime")}>
            <Input
              id="pm-lead"
              inputMode="numeric"
              value={lead}
              onChange={(e) => setLead(e.target.value)}
            />
          </Field>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={save.isPending || !code.trim() || !jobPlan}>
              {t("common.create")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Jours entre aujourd'hui (local) et une date AAAA-MM-JJ. */
function daysUntil(day: string): number {
  const today = new Date();
  const start = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  const [year, month, date] = day.split("-").map(Number);
  return Math.round((Date.UTC(year, month - 1, date) - start) / 86_400_000);
}

/** Prochaine échéance : pastille rouge en retard, orange sous 7 jours (bloc 5.1, E64). */
function DueCell({ plan }: { plan: PMPlan }) {
  const { t, i18n } = useTranslation();
  if (!plan.next_due_date) return <span className="text-muted-foreground">—</span>;
  const days = daysUntil(plan.next_due_date);
  const active = plan.status === "ACTIVE";
  const pill =
    active && days < 0 ? (
      <Badge variant="destructive">{t("preventive.lateBy", { count: -days })}</Badge>
    ) : active && days <= 7 ? (
      <Badge className="bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-200">
        {days === 0 ? t("preventive.dueToday") : t("preventive.dueIn", { count: days })}
      </Badge>
    ) : null;
  return (
    <span className="flex flex-wrap items-center gap-2">
      <span className="tabular-nums">{formatDay(plan.next_due_date, i18n.language)}</span>
      {pill}
    </span>
  );
}

const ruleOf = (field: string, value: string[]): ConditionTree => ({
  op: "and",
  rules: [{ field, operator: "in", value }],
});
const TILES = {
  overdue: ruleOf("due", ["overdue"]),
  week: ruleOf("due", ["week"]),
  month: ruleOf("due", ["month"]),
  suspended: ruleOf("status", ["SUSPENDED"]),
};

/** Préventif › Plans préventifs : tuiles d'échéance, une barre de filtres, actions « ⋯ »
 * (SPEC 7 ; bloc 5.1, E64). */
export function PmPlansPage() {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [site] = useCurrentSite();
  const [search, setSearch] = useState("");
  const filter = useListFilter("pm_plans", site);
  const { data: plans = [], isPending } = usePmPlans(site, { where: filter.where, search });
  const { data: summary } = usePmSummary(site, { where: filter.where, search });
  const generate = useGenerateNow();
  const act = usePmPlanAction();
  const writableSite = site ?? me?.sites[0]?.id ?? null;
  const canAdd = hasPerm(me, "preventive.add_pmplan", writableSite);
  const [creating, setCreating] = useState(false);
  const [lastGenerated, setLastGenerated] = useState<{ id: string; code: string } | null>(null);
  const [scheduleOf, setScheduleOf] = useState<{ id: string; code: string } | null>(null);

  async function run(action: () => Promise<unknown>) {
    try {
      await action();
      toast.success(t("preventive.saved"));
    } catch (error) {
      toast.error(firstError(error, t("common.unexpectedError")));
    }
  }
  const toggleTile = (target: ConditionTree) =>
    filter.setTree(sameTree(filter.tree, target) ? { op: "and", rules: [] } : target);
  const tileOf = (
    id: keyof typeof TILES,
    tone: "red" | "orange" | "default",
    value: number | undefined,
  ) => ({
    id,
    label: t(`preventive.tiles.${id}`),
    value: value ?? "…",
    tone: value ? tone : ("default" as const),
    active: sameTree(filter.tree, TILES[id]),
    onClick: () => toggleTile(TILES[id]),
  });

  return (
    <div className="grid gap-4">
      <PageHeader
        title={t("preventive.pmPlans")}
        description={t("preventive.pmPlansHint")}
        actions={
          canAdd &&
          writableSite && (
            <Button onClick={() => setCreating(true)}>{t("preventive.newPlan")}</Button>
          )
        }
      ></PageHeader>
      <StatTiles
        tiles={[
          tileOf("overdue", "red", summary?.overdue),
          tileOf("week", "orange", summary?.week),
          tileOf("month", "default", summary?.month),
          tileOf("suspended", "default", summary?.suspended),
        ]}
      />
      <FilterBar
        resource="pm_plans"
        source={filter.source}
        tree={filter.tree}
        onChange={filter.setTree}
        quickFields={["asset", "job_plan", "trigger_type", "team"]}
        count={t("preventive.planCount", { count: plans.length })}
        onText={setSearch}
      />
      {lastGenerated && (
        <p role="status" className="text-sm">
          {t("preventive.generated")}{" "}
          <Link
            to="/work-orders/$workOrderId"
            params={{ workOrderId: lastGenerated.id }}
            className="font-mono underline"
          >
            {lastGenerated.code}
          </Link>
        </p>
      )}
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : plans.length === 0 ? (
        <p className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">
          {t("preventive.noPlan")}
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label={t("preventive.pmPlans")} className="w-full text-sm">
            <thead className="bg-muted/40">
              <tr className="text-left text-muted-foreground">
                <th className="px-3 py-2 font-medium">{t("preventive.plan")}</th>
                <th className="px-3 py-2 font-medium">{t("preventive.target")}</th>
                <th className="px-3 py-2 font-medium">{t("preventive.trigger")}</th>
                <th className="px-3 py-2 font-medium">{t("preventive.nextDue")}</th>
                <th className="px-3 py-2 font-medium">{t("preventive.lastDone")}</th>
                <th className="px-3 py-2 font-medium" />
              </tr>
            </thead>
            <tbody>
              {plans.map((plan) => {
                const canChange = hasPerm(me, "preventive.change_pmplan", plan.site);
                const active = plan.status === "ACTIVE";
                return (
                  <tr
                    key={plan.id}
                    className={cn(
                      "border-t align-top",
                      !active && "bg-muted/30 text-muted-foreground",
                    )}
                  >
                    <td className="px-3 py-2">
                      <button
                        type="button"
                        className="font-mono font-medium underline-offset-2 hover:underline"
                        aria-label={t("preventive.scheduleOf", { code: plan.code })}
                        onClick={() => setScheduleOf({ id: plan.id, code: plan.code })}
                      >
                        {plan.code}
                      </button>
                      {!active && (
                        <Badge variant="outline" className="ml-2">
                          {t("preventive.suspended")}
                        </Badge>
                      )}
                      <span className="block text-xs text-muted-foreground">{plan.name}</span>
                    </td>
                    <td className="px-3 py-2">
                      <span className="font-mono">{plan.target_code}</span>
                      <span className="block text-xs text-muted-foreground">
                        {plan.target_name}
                        {plan.job_plan_code &&
                          ` · ${t("preventive.jobPlan")} ${plan.job_plan_code}`}
                      </span>
                    </td>
                    <td className="px-3 py-2">
                      <TriggerSummary plan={plan} />
                    </td>
                    <td className="px-3 py-2">
                      <DueCell plan={plan} />
                    </td>
                    <td className="px-3 py-2 tabular-nums">
                      {plan.last_completed_on
                        ? formatDay(plan.last_completed_on, i18n.language)
                        : "—"}
                    </td>
                    <td className="px-3 py-2">
                      <span className="flex items-center justify-end gap-1">
                        {canChange && active && (
                          <Button
                            size="sm"
                            variant="outline"
                            aria-label={t("preventive.generateOf", { code: plan.code })}
                            onClick={() =>
                              void run(async () =>
                                setLastGenerated(await generate.mutateAsync(plan.id)),
                              )
                            }
                          >
                            {t("preventive.generate")}
                          </Button>
                        )}
                        <RowActions
                          label={t("preventive.actionsOf", { code: plan.code })}
                          items={[
                            {
                              label: t("preventive.schedule"),
                              onSelect: () => setScheduleOf({ id: plan.id, code: plan.code }),
                            },
                            ...(canChange
                              ? [
                                  {
                                    label: t(active ? "preventive.suspend" : "preventive.resume"),
                                    onSelect: () =>
                                      void run(() =>
                                        act.mutateAsync({
                                          id: plan.id,
                                          verb: active ? "suspend" : "resume",
                                        }),
                                      ),
                                  },
                                ]
                              : []),
                          ]}
                        />
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {scheduleOf && (
        <PlanScheduleDialog
          plan={scheduleOf}
          onOpenChange={(open) => !open && setScheduleOf(null)}
        />
      )}
      {creating && writableSite && (
        <PmPlanEditor site={writableSite} onOpenChange={(open) => !open && setCreating(false)} />
      )}
    </div>
  );
}
