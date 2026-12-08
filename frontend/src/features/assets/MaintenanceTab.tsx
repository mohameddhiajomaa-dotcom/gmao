import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { formatDay } from "@/lib/format";

type Maintenance = components["schemas"]["MachineMaintenance"];
type Plan = Maintenance["plans"][number];

const key = (id: string) => ["assets", id, "maintenance"] as const;

function useMaintenance(id: string) {
  return useQuery({
    queryKey: key(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/{id}/maintenance/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Gamme indisponible");
      return data;
    },
  });
}

function useSaveMargin(assetId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, days }: { id: string; days: number | null }) => {
      const { error } = await api.PATCH("/api/v1/pm-plans/{id}/opportunity/", {
        params: { path: { id } },
        body: { opportunity_days: days },
      });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key(assetId) }),
  });
}

/** Bloc 3.2 (E58), mis en colonnes au bloc 6.2 (E61) : un tableau, une ligne par plan de la
 *  machine et de ses composants — échéancier, gamme, actions, pièces de rechange, métiers,
 *  outillage, marge avant échéance (maintenance opportuniste). */
export function MaintenanceTab({ assetId }: { assetId: string }) {
  const { t } = useTranslation();
  const { data, isPending } = useMaintenance(assetId);
  if (isPending || !data) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  if (data.plans.length === 0)
    return <p className="text-muted-foreground">{t("assets.maintenance.empty")}</p>;
  const columns = ["schedule", "jobPlan", "actions", "parts", "trades", "tools", "margin"];

  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted-foreground">{t("assets.maintenance.marginHelp")}</p>
      <div className="overflow-x-auto rounded-lg border">
        <table
          aria-label={t("assets.maintenance.schedule")}
          className="w-full min-w-[64rem] text-sm"
        >
          <thead className="bg-muted/50 text-left text-muted-foreground">
            <tr>
              {columns.map((column) => (
                <th key={column} scope="col" className="px-3 py-2 font-medium">
                  {t(`assets.maintenance.columns.${column}`)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.plans.map((plan) => (
              <PlanRow key={plan.id} assetId={assetId} plan={plan} canEdit={data.can_edit} />
            ))}
          </tbody>
        </table>
      </div>
      <Link to="/preventive/plans" className="text-sm underline-offset-4 hover:underline">
        {t("assets.maintenance.allPlans")}
      </Link>
    </div>
  );
}

/** Métiers de la gamme : chacun une fois, effectif maximal et total des heures. */
function tradesOf(plan: Plan) {
  const rows = new Map<string, { name: string; headcount: number; hours: number }>();
  for (const task of plan.tasks) {
    if (!task.trade_name) continue;
    const row = rows.get(task.trade_name) ?? { name: task.trade_name, headcount: 0, hours: 0 };
    row.headcount = Math.max(row.headcount, task.headcount);
    row.hours += Number(task.duration_hours);
    rows.set(task.trade_name, row);
  }
  return [...rows.values()];
}

function List({ items }: { items: string[] }) {
  const { t } = useTranslation();
  if (items.length === 0)
    return <span className="text-muted-foreground">{t("assets.maintenance.noValue")}</span>;
  return (
    <ul className="grid gap-0.5">
      {items.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </ul>
  );
}

function PlanRow({ assetId, plan, canEdit }: { assetId: string; plan: Plan; canEdit: boolean }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const hours = (value: number) => value.toLocaleString(language, { maximumFractionDigits: 2 });
  const quantity = (value: string) =>
    Number(value).toLocaleString(language, { maximumFractionDigits: 3 });
  const today = new Date().toISOString().slice(0, 10);
  const late = plan.next_due_date !== null && plan.next_due_date < today;
  const tools = [...new Set(plan.tasks.map((task) => task.tool_label).filter(Boolean))] as string[];
  const save = useSaveMargin(assetId);
  const [margin, setMargin] = useState(plan.opportunity_days?.toString() ?? "");
  const value = margin.trim() === "" ? null : Number(margin);
  const tooLarge =
    value !== null && plan.periodicity_days != null && value > plan.periodicity_days * 0.15;

  async function submit() {
    try {
      await save.mutateAsync({ id: plan.id, days: value });
      toast.success(t("assets.maintenance.marginSaved"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <tr className="border-t align-top">
      <th scope="row" className="px-3 py-2 text-left font-normal">
        <p>
          {plan.next_due_date ? (
            <span className={`font-semibold ${late ? "text-destructive" : ""}`}>
              {formatDay(plan.next_due_date, language)}
            </span>
          ) : (
            "—"
          )}
        </p>
        <p className="text-muted-foreground">
          {plan.last_completed_on
            ? t("assets.maintenance.lastOn", { day: formatDay(plan.last_completed_on, language) })
            : t("assets.maintenance.neverDone")}
        </p>
        <p>{plan.periodicity}</p>
        <p className="mt-1 text-xs text-muted-foreground">
          <span className="font-mono">{plan.code}</span> {plan.name}
        </p>
      </th>
      <td className="px-3 py-2">
        <p>
          <span className="font-mono">{plan.job_plan_code}</span> {plan.job_plan_name}
        </p>
        {plan.target_code && <p className="text-muted-foreground">{plan.target_code}</p>}
      </td>
      <td className="px-3 py-2">
        <List
          items={plan.tasks.map((task) =>
            t("assets.maintenance.taskLine", {
              sequence: task.sequence,
              description: task.description,
              hours: hours(Number(task.duration_hours)),
            }),
          )}
        />
      </td>
      <td className="px-3 py-2">
        <List
          items={plan.parts.map((part) =>
            t("assets.maintenance.partLine", {
              code: part.item_code,
              name: part.item_name,
              quantity: quantity(part.quantity),
              unit: part.unit,
            }).trim(),
          )}
        />
      </td>
      <td className="px-3 py-2">
        <List
          items={tradesOf(plan).map((row) =>
            t("assets.maintenance.tradeLine", {
              name: row.name,
              headcount: row.headcount,
              hours: hours(row.hours),
            }),
          )}
        />
      </td>
      <td className="px-3 py-2">
        <List items={tools} />
      </td>
      <td className="px-3 py-2">
        {canEdit ? (
          <div className="grid gap-1">
            <div className="flex items-center gap-1">
              <Input
                aria-label={t("assets.maintenance.marginInput", { code: plan.code })}
                inputMode="numeric"
                className="h-8 w-16"
                value={margin}
                onChange={(e) => setMargin(e.target.value.replace(/\D/g, ""))}
              />
              <span>{t("assets.maintenance.days")}</span>
              <Button
                size="sm"
                variant="outline"
                aria-label={t("assets.maintenance.saveMargin", { code: plan.code })}
                disabled={save.isPending || (plan.opportunity_days ?? null) === value}
                onClick={() => void submit()}
              >
                ✓
              </Button>
            </div>
            {tooLarge && (
              <p className="text-xs text-amber-700 dark:text-amber-400">
                {t("assets.maintenance.tooLarge")}
              </p>
            )}
          </div>
        ) : plan.opportunity_days != null ? (
          t("assets.maintenance.marginValue", { count: plan.opportunity_days })
        ) : (
          <span className="text-muted-foreground">{t("assets.maintenance.noMargin")}</span>
        )}
      </td>
    </tr>
  );
}
