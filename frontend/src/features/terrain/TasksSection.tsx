import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import type { ViewTask, ViewWorkOrder } from "./offline/overlay";
import { isOutOfRange, number } from "./format";
import type { Entry } from "./types";

function original(task: ViewTask) {
  return { result: task.result, measured_value: task.measured_value, comment: task.comment };
}

function TaskRow({ task, enabled, entry }: { task: ViewTask; enabled: boolean; entry: Entry }) {
  const { t } = useTranslation();
  const [value, setValue] = useState(number(task.measured_value));
  const [comment, setComment] = useState(task.comment);
  const save = (result: string, measured: string | null = null) =>
    entry("task.result", {
      task: task.id,
      result,
      measured_value: measured,
      comment: comment.trim(),
      original: original(task),
    });
  const label = task.description;
  return (
    <li className="grid gap-2 rounded-md border p-2" aria-label={label}>
      <div className="flex items-start gap-2">
        <p className="flex-1 text-sm font-medium">
          {task.sequence}. {label}
        </p>
        {task.result && (
          <span
            className={
              task.result === "NOK"
                ? "text-xs font-semibold text-red-700"
                : "text-xs font-semibold text-emerald-700"
            }
          >
            {t("terrain.tasks.result", { result: t(`terrain.tasks.${task.result.toLowerCase()}`) })}
          </span>
        )}
      </div>
      {task.result_type === "MEASURE" && (
        <>
          {(task.expected_min != null || task.expected_max != null) && (
            <p className="text-xs text-muted-foreground">
              {t("terrain.tasks.expected", {
                min: number(task.expected_min) || "—",
                max: number(task.expected_max) || "—",
                unit: task.unit,
              })}
            </p>
          )}
          <div className="flex gap-2">
            <Input
              type="number"
              inputMode="decimal"
              step="any"
              aria-label={`${t("terrain.tasks.value")} : ${label}`}
              value={value}
              disabled={!enabled}
              onChange={(event) => setValue(event.target.value)}
            />
            <Button
              disabled={!enabled || value.trim() === ""}
              onClick={() => save(isOutOfRange(task, Number(value)) ? "NOK" : "OK", value.trim())}
            >
              {t("terrain.tasks.save")}
            </Button>
          </div>
        </>
      )}
      {task.result_type === "TEXT" ? (
        <div className="grid gap-2">
          <Textarea
            aria-label={`${t("terrain.tasks.observation")} : ${label}`}
            value={comment}
            disabled={!enabled}
            onChange={(event) => setComment(event.target.value)}
          />
          <Button disabled={!enabled || !comment.trim()} onClick={() => save("OK")}>
            {t("terrain.tasks.save")}
          </Button>
        </div>
      ) : (
        <>
          {task.result_type !== "MEASURE" && (
            <div className="grid grid-cols-3 gap-2">
              {(["OK", "NOK", "NA"] as const).map((result) => (
                <Button
                  key={result}
                  variant={task.result === result ? "default" : "outline"}
                  disabled={!enabled}
                  aria-label={`${t(`terrain.tasks.${result.toLowerCase()}`)} : ${label}`}
                  onClick={() => save(result)}
                >
                  {t(`terrain.tasks.${result.toLowerCase()}`)}
                </Button>
              ))}
            </div>
          )}
          <Input
            aria-label={`${t("terrain.tasks.comment")} : ${label}`}
            placeholder={t("terrain.tasks.comment")}
            value={comment}
            disabled={!enabled}
            onChange={(event) => setComment(event.target.value)}
          />
        </>
      )}
    </li>
  );
}

/** Tâches (checklist) : OK, NOK, sans objet, mesure (NOK hors tolérance), observation. */
export function TasksSection({ wo, entry }: { wo: ViewWorkOrder; entry: Entry }) {
  const { t } = useTranslation();
  const enabled = wo.base_state === "IN_PROGRESS" && wo.can_execute;
  return (
    <section aria-label={t("terrain.tasks.title")} className="grid gap-2">
      <h2 className="font-semibold">{t("terrain.tasks.title")}</h2>
      {wo.tasks.length === 0 && (
        <p className="text-sm text-muted-foreground">{t("terrain.tasks.none")}</p>
      )}
      {wo.tasks.length > 0 && !enabled && wo.base_state !== "COMPLETED" && (
        <p className="text-xs text-muted-foreground">{t("terrain.tasks.needsStart")}</p>
      )}
      <ul className="grid gap-2">
        {wo.tasks.map((task) => (
          <TaskRow key={`${task.id}-${task.result}`} task={task} enabled={enabled} entry={entry} />
        ))}
      </ul>
    </section>
  );
}
