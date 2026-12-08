import { ArrowDown, ArrowUp } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { formatTimestamp } from "@/features/audit/format";
import { isApiError } from "@/lib/api/errors";
import { useMe } from "@/lib/auth/session";
import { toDecimal } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { WorkOrder } from "./api";
import {
  useAddTask,
  useClearTask,
  useDeleteTask,
  useReorderTasks,
  useTasks,
  useUpdateTask,
  type WorkOrderTask,
} from "./sheet-api";

type ResultType = "CHECK" | "MEASURE" | "TEXT";

function failed(error: unknown, fallback: string) {
  toast.error(isApiError(error) ? error.detail : fallback);
}

function ResultBadge({ result }: { result: string }) {
  const { t } = useTranslation();
  if (!result) return null;
  return (
    <Badge
      variant="outline"
      className={cn(
        result === "OK" && "border-green-600 text-green-700 dark:text-green-400",
        result === "NOK" && "border-red-600 text-red-700 dark:text-red-400",
      )}
    >
      {t(`workOrders.results.${result}`)}
    </Badge>
  );
}

/** Checklist de l'OT (SPEC 6) : résultat OK, NOK ou valeur mesurée, saisi en « En cours ». */
export function TasksTab({ workOrder }: { workOrder: WorkOrder }) {
  const { t } = useTranslation();
  const { data: tasks = [], isPending } = useTasks(workOrder.id);
  const reorder = useReorderTasks(workOrder.id);
  const remove = useDeleteTask(workOrder.id);
  const canDefine = workOrder.can_change || workOrder.can_execute;
  const canRecord = workOrder.can_execute && workOrder.base_state === "IN_PROGRESS";

  async function move(index: number, offset: number) {
    const ids = tasks.map((task) => task.id);
    const [moved] = ids.splice(index, 1);
    ids.splice(index + offset, 0, moved);
    try {
      await reorder.mutateAsync(ids);
    } catch (error) {
      failed(error, t("common.unexpectedError"));
    }
  }

  async function handleDelete(task: WorkOrderTask) {
    try {
      await remove.mutateAsync(task.id);
    } catch (error) {
      failed(error, t("common.unexpectedError"));
    }
  }

  return (
    <div className="grid gap-4">
      {!canRecord && workOrder.can_execute && (
        <p className="text-sm text-muted-foreground">{t("workOrders.tasksWhenStarted")}</p>
      )}
      {isPending ? (
        <p className="text-muted-foreground">{t("common.loading")}</p>
      ) : tasks.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("workOrders.noTasks")}</p>
      ) : (
        <ol className="grid max-w-4xl gap-2">
          {tasks.map((task, index) => (
            <li key={task.id} className="grid gap-2 rounded-md border p-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="grid gap-0.5">
                  <p className="font-medium">
                    <span className="text-muted-foreground">{task.sequence}.</span>{" "}
                    <span>{task.description}</span>
                  </p>
                  {task.result_type === "MEASURE" && (
                    <p className="text-xs text-muted-foreground">
                      {t("workOrders.expected", {
                        min: task.expected_min ? Number(task.expected_min) : "—",
                        max: task.expected_max ? Number(task.expected_max) : "—",
                        unit: task.unit_code ?? "",
                      })}
                    </p>
                  )}
                </div>
                <div className="flex items-center gap-1">
                  <ResultBadge result={task.result ?? ""} />
                  {canDefine && !workOrder.base_state.match(/CLOSED|CANCELLED/) && (
                    <>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={t("workOrders.moveUp", { sequence: task.sequence })}
                        disabled={index === 0}
                        onClick={() => move(index, -1)}
                      >
                        <ArrowUp className="size-4" aria-hidden />
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={t("workOrders.moveDown", { sequence: task.sequence })}
                        disabled={index === tasks.length - 1}
                        onClick={() => move(index, 1)}
                      >
                        <ArrowDown className="size-4" aria-hidden />
                      </Button>
                      {!task.result && (
                        <Button variant="ghost" size="sm" onClick={() => handleDelete(task)}>
                          {t("common.delete")}
                        </Button>
                      )}
                    </>
                  )}
                </div>
              </div>
              <TaskResult workOrder={workOrder} task={task} canRecord={canRecord} />
            </li>
          ))}
        </ol>
      )}
      {canDefine && !["CLOSED", "CANCELLED"].includes(workOrder.base_state) && (
        <AddTaskForm workOrderId={workOrder.id} />
      )}
    </div>
  );
}

function TaskResult({
  workOrder,
  task,
  canRecord,
}: {
  workOrder: WorkOrder;
  task: WorkOrderTask;
  canRecord: boolean;
}) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const update = useUpdateTask(workOrder.id);
  const clear = useClearTask(workOrder.id);
  const [value, setValue] = useState("");
  const [note, setNote] = useState(task.comment ?? "");
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";

  async function record(body: Parameters<typeof update.mutateAsync>[0]["body"]) {
    try {
      await update.mutateAsync({ taskId: task.id, body });
    } catch (error) {
      failed(error, t("common.unexpectedError"));
    }
  }

  return (
    <div className="grid gap-2 text-sm">
      {task.result && (
        <p className="text-muted-foreground">
          {task.measured_value !== null && task.measured_value !== undefined && (
            <span className={cn("font-mono", task.is_out_of_range && "text-destructive")}>
              {Number(task.measured_value)} {task.unit_code}
              {" · "}
            </span>
          )}
          {task.comment && <span>{task.comment} · </span>}
          {task.done_by_name}
          {task.done_at && ` · ${formatTimestamp(task.done_at, language, timeZone)}`}
        </p>
      )}
      {canRecord && (
        <div className="flex flex-wrap items-center gap-2">
          {task.result_type === "CHECK" &&
            (["OK", "NOK", "NA"] as const).map((result) => (
              <Button
                key={result}
                size="sm"
                variant={task.result === result ? "default" : "outline"}
                aria-label={`${t(`workOrders.results.${result}`)} : ${task.description}`}
                onClick={() => record({ result })}
              >
                {t(`workOrders.results.${result}`)}
              </Button>
            ))}
          {task.result_type === "MEASURE" && (
            <>
              <Input
                className="w-32"
                inputMode="decimal"
                aria-label={t("workOrders.measuredValueOf", { task: task.description })}
                value={value}
                onChange={(event) => setValue(event.target.value)}
              />
              <Button
                size="sm"
                disabled={!value.trim() || update.isPending}
                onClick={() => record({ measured_value: toDecimal(value) })}
              >
                {t("workOrders.saveMeasure")}
              </Button>
              <Button size="sm" variant="outline" onClick={() => record({ result: "NA" })}>
                {t("workOrders.results.NA")}
              </Button>
            </>
          )}
          {task.result_type === "TEXT" && (
            <>
              <Input
                className="w-80"
                aria-label={t("workOrders.observationOf", { task: task.description })}
                value={note}
                onChange={(event) => setNote(event.target.value)}
              />
              <Button
                size="sm"
                disabled={!note.trim() || update.isPending}
                onClick={() => record({ comment: note.trim() })}
              >
                {t("workOrders.saveObservation")}
              </Button>
            </>
          )}
          {task.result && (
            <Button
              size="sm"
              variant="ghost"
              onClick={async () => {
                try {
                  await clear.mutateAsync(task.id);
                } catch (error) {
                  failed(error, t("common.unexpectedError"));
                }
              }}
            >
              {t("workOrders.clearResult")}
            </Button>
          )}
        </div>
      )}
    </div>
  );
}

function AddTaskForm({ workOrderId }: { workOrderId: string }) {
  const { t } = useTranslation();
  const add = useAddTask(workOrderId);
  const [description, setDescription] = useState("");
  const [resultType, setResultType] = useState<ResultType>("CHECK");
  const [min, setMin] = useState("");
  const [max, setMax] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!description.trim()) {
      setError(t("validation.required"));
      return;
    }
    setError(null);
    try {
      await add.mutateAsync({
        description: description.trim(),
        result_type: resultType,
        expected_min: resultType === "MEASURE" && min ? toDecimal(min) : null,
        expected_max: resultType === "MEASURE" && max ? toDecimal(max) : null,
      });
      setDescription("");
      setMin("");
      setMax("");
    } catch (failure) {
      if (isApiError(failure)) {
        const messages = Object.values(failure.errors ?? {})[0] as string[] | undefined;
        setError(messages?.[0] ?? failure.detail);
      } else {
        setError(t("common.unexpectedError"));
      }
    }
  }

  return (
    <form onSubmit={onSubmit} noValidate className="grid max-w-4xl gap-3 rounded-md border p-3">
      <div className="grid gap-3 sm:grid-cols-[2fr_1fr]">
        <Field
          id="task-description"
          label={t("workOrders.taskDescription")}
          error={error ?? undefined}
        >
          <Input
            id="task-description"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </Field>
        <Field id="task-type" label={t("workOrders.taskType")}>
          <NativeSelect
            id="task-type"
            className="w-full"
            value={resultType}
            onChange={(event) => setResultType(event.target.value as ResultType)}
          >
            {(["CHECK", "MEASURE", "TEXT"] as const).map((type) => (
              <NativeSelectOption key={type} value={type}>
                {t(`workOrders.taskTypes.${type}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
      </div>
      {resultType === "MEASURE" && (
        <div className="grid gap-3 sm:grid-cols-2">
          <Field id="task-min" label={t("workOrders.expectedMin")}>
            <Input
              id="task-min"
              inputMode="decimal"
              value={min}
              onChange={(e) => setMin(e.target.value)}
            />
          </Field>
          <Field id="task-max" label={t("workOrders.expectedMax")}>
            <Input
              id="task-max"
              inputMode="decimal"
              value={max}
              onChange={(e) => setMax(e.target.value)}
            />
          </Field>
        </div>
      )}
      <div>
        <Button type="submit" variant="outline" disabled={add.isPending}>
          {t("workOrders.addTask")}
        </Button>
      </div>
    </form>
  );
}
