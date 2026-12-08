import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { useTrades } from "@/features/people-settings/api";
import { isApiError } from "@/lib/api/errors";
import { usePermission } from "@/lib/auth/permissions";
import { toDecimal } from "@/lib/format";
import { useJobPlanAction, useJobPlans, useSaveJobPlan, type JobPlan } from "./api";
import { useLookupOptions } from "@/features/work-orders/api";

type TaskRow = {
  description: string;
  duration: string;
  trade: string;
  resultType: string;
  tool: string;
  priority: string;
};

function firstError(error: unknown, fallback: string): string {
  if (!isApiError(error)) return fallback;
  const first = Object.values(error.errors ?? {})[0];
  return Array.isArray(first) ? String(first[0]) : error.detail;
}

function JobPlanEditor({
  plan,
  onOpenChange,
}: {
  plan?: JobPlan;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const { data: trades = [] } = useTrades();
  const { data: tools = [] } = useLookupOptions("tool");
  const save = useSaveJobPlan();
  const [code, setCode] = useState(plan?.code ?? "");
  const [name, setName] = useState(plan?.name ?? "");
  const [description, setDescription] = useState(plan?.description ?? "");
  const [safety, setSafety] = useState(plan?.safety_instructions ?? "");
  const [loto, setLoto] = useState(plan?.requires_loto ?? false);
  const [tasks, setTasks] = useState<TaskRow[]>(
    (plan?.tasks ?? []).map((task) => ({
      description: task.description,
      duration: task.duration_hours ?? "",
      trade: task.trade ?? "",
      resultType: task.result_type ?? "CHECK",
      tool: task.tool ?? "",
      priority: task.priority ? String(task.priority) : "",
    })),
  );
  const [error, setError] = useState<string | null>(null);
  const update = (index: number, patch: Partial<TaskRow>) =>
    setTasks((rows) => rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));

  async function submit() {
    setError(null);
    try {
      await save.mutateAsync({
        id: plan?.id,
        body: {
          code,
          name,
          description,
          safety_instructions: safety,
          requires_loto: loto,
          tasks: tasks.map((task) => ({
            description: task.description,
            duration_hours: task.duration ? toDecimal(task.duration) : "0",
            trade: task.trade || null,
            result_type: task.resultType as "CHECK",
            tool: task.tool || null,
            priority: task.priority ? Number(task.priority) : null,
          })),
          ...(plan ? {} : { parts: [], skills: [] }),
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
      <DialogContent className="sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>
            {plan ? t("preventive.editJobPlan") : t("preventive.newJobPlan")}
          </DialogTitle>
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
            <Field id="jp-code" label={t("preventive.code")}>
              <Input id="jp-code" value={code} onChange={(e) => setCode(e.target.value)} />
            </Field>
            <div className="sm:col-span-2">
              <Field id="jp-name" label={t("preventive.name")}>
                <Input id="jp-name" value={name} onChange={(e) => setName(e.target.value)} />
              </Field>
            </div>
          </div>
          <Field id="jp-description" label={t("preventive.description")}>
            <Textarea
              id="jp-description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </Field>
          <Field id="jp-safety" label={t("preventive.safety")}>
            <Textarea id="jp-safety" value={safety} onChange={(e) => setSafety(e.target.value)} />
          </Field>
          <label className="flex items-center gap-2 text-sm">
            <Checkbox checked={loto} onCheckedChange={(value) => setLoto(value === true)} />
            {t("preventive.requiresLoto")}
          </label>
          <fieldset className="grid gap-2">
            <legend className="text-sm font-medium">{t("preventive.tasks")}</legend>
            {tasks.map((task, index) => (
              <div
                key={index}
                className="grid gap-2 sm:grid-cols-[1fr_5rem_8rem_8rem_8rem_5rem_auto]"
              >
                <Input
                  aria-label={t("preventive.taskN", { number: index + 1 })}
                  value={task.description}
                  onChange={(e) => update(index, { description: e.target.value })}
                />
                <Input
                  aria-label={t("preventive.taskDuration", { number: index + 1 })}
                  inputMode="decimal"
                  value={task.duration}
                  onChange={(e) => update(index, { duration: e.target.value })}
                />
                <NativeSelect
                  aria-label={t("preventive.taskTrade", { number: index + 1 })}
                  value={task.trade}
                  onChange={(e) => update(index, { trade: e.target.value })}
                >
                  <NativeSelectOption value="">—</NativeSelectOption>
                  {trades.map((trade) => (
                    <NativeSelectOption key={trade.id} value={trade.id}>
                      {trade.name}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
                <NativeSelect
                  aria-label={t("preventive.taskTool", { number: index + 1 })}
                  value={task.tool}
                  onChange={(e) => update(index, { tool: e.target.value })}
                >
                  <NativeSelectOption value="">{t("preventive.noTool")}</NativeSelectOption>
                  {tools.map((tool) => (
                    <NativeSelectOption key={tool.id} value={tool.id}>
                      {tool.label_fr}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
                <NativeSelect
                  aria-label={t("preventive.taskPriority", { number: index + 1 })}
                  value={task.priority}
                  onChange={(e) => update(index, { priority: e.target.value })}
                >
                  <NativeSelectOption value="">—</NativeSelectOption>
                  {["1", "2", "3", "4"].map((value) => (
                    <NativeSelectOption key={value} value={value}>
                      {value}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
                <NativeSelect
                  aria-label={t("preventive.taskResult", { number: index + 1 })}
                  value={task.resultType}
                  onChange={(e) => update(index, { resultType: e.target.value })}
                >
                  {(["CHECK", "MEASURE", "TEXT"] as const).map((value) => (
                    <NativeSelectOption key={value} value={value}>
                      {t(`preventive.resultTypes.${value}`)}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label={t("preventive.removeTask", { number: index + 1 })}
                  onClick={() => setTasks((rows) => rows.filter((_row, i) => i !== index))}
                >
                  <Trash2 className="size-4" aria-hidden />
                </Button>
              </div>
            ))}
            <div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() =>
                  setTasks((rows) => [
                    ...rows,
                    {
                      description: "",
                      duration: "",
                      trade: "",
                      resultType: "CHECK",
                      tool: "",
                      priority: "",
                    },
                  ])
                }
              >
                <Plus className="size-4" aria-hidden />
                {t("preventive.addTask")}
              </Button>
            </div>
          </fieldset>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={save.isPending || !code.trim() || !name.trim()}>
              {plan ? t("common.save") : t("common.create")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Préventif › Gammes (SPEC 7) : tâches, durée, consignes, kit et compétences. */
export function JobPlansPage() {
  const { t } = useTranslation();
  const { data: plans = [], isPending } = useJobPlans();
  const act = useJobPlanAction();
  const canAdd = usePermission("preventive.add_jobplan");
  const canEdit = usePermission("preventive.change_jobplan");
  const [editing, setEditing] = useState<JobPlan | "new" | null>(null);

  async function run(id: string, verb: "activate" | "obsolete") {
    try {
      await act.mutateAsync({ id, verb });
      toast.success(t("preventive.saved"));
    } catch (error) {
      toast.error(firstError(error, t("common.unexpectedError")));
    }
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("preventive.jobPlans")}</h1>
        {canAdd && <Button onClick={() => setEditing("new")}>{t("preventive.newJobPlan")}</Button>}
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : (
        <table aria-label={t("preventive.jobPlans")} className="w-full max-w-5xl text-sm">
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="p-2 font-normal">{t("preventive.code")}</th>
              <th className="p-2 font-normal">{t("preventive.name")}</th>
              <th className="p-2 font-normal">{t("preventive.duration")}</th>
              <th className="p-2 font-normal">{t("preventive.plans")}</th>
              <th className="p-2 font-normal">{t("preventive.status")}</th>
              <th className="p-2 font-normal" />
            </tr>
          </thead>
          <tbody>
            {plans.map((plan) => (
              <tr key={plan.id} className="border-b last:border-0">
                <td className="p-2 font-mono">{plan.code}</td>
                <td className="p-2">
                  {plan.name}
                  {plan.requires_loto && (
                    <Badge variant="outline" className="ml-2">
                      LOTO
                    </Badge>
                  )}
                </td>
                <td className="p-2">{`${Number(plan.estimated_hours)} h`}</td>
                <td className="p-2">{plan.plan_count}</td>
                <td className="p-2">{t(`preventive.jobPlanStatuses.${plan.status}`)}</td>
                <td className="flex gap-1 p-2">
                  {canEdit && plan.status !== "OBSOLETE" && (
                    <Button variant="ghost" size="sm" onClick={() => setEditing(plan)}>
                      {t("common.edit")}
                    </Button>
                  )}
                  {canEdit && plan.status === "DRAFT" && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => void run(plan.id, "activate")}
                    >
                      {t("preventive.activate")}
                    </Button>
                  )}
                  {canEdit && plan.status === "ACTIVE" && (
                    <Button variant="ghost" size="sm" onClick={() => void run(plan.id, "obsolete")}>
                      {t("preventive.makeObsolete")}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {editing && (
        <JobPlanEditor
          plan={editing === "new" ? undefined : editing}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
    </div>
  );
}
