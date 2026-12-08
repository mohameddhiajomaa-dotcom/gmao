import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useCandidates, type ScheduleInput } from "./api";
import { initialSlot } from "./slot";

export type CandidateTarget = {
  workOrder: string;
  code: string;
  title: string;
  hours: number;
  /** Affectation à réaffecter (liste « à réaffecter ») ; absent : dépôt d'un OT du backlog. */
  assignment?: string;
  /** Début proposé (dépôt dans une vue sans personnes : audit, défaut 139). */
  start?: Date;
};

const REQUIREMENTS = new Set([
  "SKILL",
  "CERTIFICATION",
  "QUALIFICATION",
  // Lot 23.1 : intervenant externe hors période ou plan de prévention expiré (comme la règle 13).
  "PERIOD",
  "PREVENTION_PLAN",
]);
/** Règle 14 : aucun forçage ne permet d'affecter un externe sans accueil sécurité valide. */
const ABSOLUTE = new Set(["INDUCTION"]);

function slot(day: string, time: string, hours: number) {
  const start = new Date(`${day}T${time}`);
  if (Number.isNaN(start.getTime()) || !(hours > 0)) return null;
  return {
    start: start.toISOString(),
    end: new Date(start.getTime() + hours * 3_600_000).toISOString(),
  };
}

/** Panneau des candidats (SPEC 9.9, 04 § 3.7) : qui remplit toutes les conditions, trié par charge. */
export function CandidatesDialog({
  target,
  canOverride,
  assign,
  force,
  onOpenChange,
}: {
  target: CandidateTarget;
  canOverride: boolean;
  assign: (input: ScheduleInput) => Promise<boolean>;
  force: (input: ScheduleInput, issues: string[]) => Promise<boolean>;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const [day, setDay] = useState(() => initialSlot(target.start).day);
  const [time, setTime] = useState(() => initialSlot(target.start).time);
  const [hours, setHours] = useState(String(target.hours > 0 ? target.hours : 1));
  const range = slot(day, time, Number(hours.replace(",", ".")));
  const { data: rows = [], isFetching } = useCandidates(
    target.workOrder,
    range?.start ?? null,
    range?.end ?? null,
  );

  async function run(employee: string, issues: string[]) {
    if (!range) return;
    const input: ScheduleInput = target.assignment
      ? { assignment: target.assignment, employee, ...range }
      : { work_order: target.workOrder, employee, ...range };
    input.label = `${target.code} · ${target.title}`;
    const done = issues.length ? await force(input, issues) : await assign(input);
    if (done) onOpenChange(false);
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t("planning.candidatesFor", { code: target.code })}</DialogTitle>
        </DialogHeader>
        <p className="text-sm text-muted-foreground">{target.title}</p>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field id="cand-day" label={t("planning.day")}>
            <Input id="cand-day" type="date" value={day} onChange={(e) => setDay(e.target.value)} />
          </Field>
          <Field id="cand-time" label={t("planning.start")}>
            <Input
              id="cand-time"
              type="time"
              value={time}
              onChange={(e) => setTime(e.target.value)}
            />
          </Field>
          <Field id="cand-hours" label={t("planning.duration")}>
            <Input
              id="cand-hours"
              inputMode="decimal"
              value={hours}
              onChange={(e) => setHours(e.target.value)}
            />
          </Field>
        </div>
        {isFetching && !rows.length ? (
          <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
        ) : (
          <ul className="grid max-h-96 gap-2 overflow-y-auto">
            {rows.map((row) => {
              const blocking = row.issues.filter((issue) => REQUIREMENTS.has(issue.kind));
              return (
                <li
                  key={row.employee}
                  aria-label={row.name}
                  className={`grid gap-1 rounded-md border p-2 text-sm ${row.ok ? "" : "bg-muted/40"}`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium">
                      {row.ok ? "✔ " : "✖ "}
                      {row.name}
                      {row.team_name && (
                        <span className="font-normal text-muted-foreground">
                          {` · ${row.team_name}`}
                        </span>
                      )}
                    </span>
                    <span className="text-muted-foreground">
                      {t("planning.load", {
                        load: Number(row.load_hours),
                        capacity: Number(row.capacity_hours),
                      })}
                    </span>
                  </div>
                  {row.issues.length > 0 && (
                    <ul className="list-disc pl-5 text-muted-foreground">
                      {row.issues.map((issue) => (
                        <li key={issue.message}>{issue.message}</li>
                      ))}
                    </ul>
                  )}
                  <div>
                    {row.issues.some((issue) => ABSOLUTE.has(issue.kind)) ? (
                      <span className="text-xs font-medium text-destructive">
                        {t("planning.notAssignable")}
                      </span>
                    ) : blocking.length === 0 ? (
                      <Button
                        size="sm"
                        variant={row.ok ? "default" : "outline"}
                        disabled={!range}
                        aria-label={t("planning.assignTo", { name: row.name })}
                        onClick={() => void run(row.employee, [])}
                      >
                        {t("planning.assign")}
                      </Button>
                    ) : canOverride ? (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={!range}
                        aria-label={t("planning.forceTo", { name: row.name })}
                        onClick={() =>
                          void run(
                            row.employee,
                            blocking.map((issue) => issue.message),
                          )
                        }
                      >
                        {t("planning.force")}
                      </Button>
                    ) : (
                      <span className="text-xs text-muted-foreground">
                        {t("planning.cannotForce")}
                      </span>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </DialogContent>
    </Dialog>
  );
}
