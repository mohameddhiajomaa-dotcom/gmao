import { AlertTriangle } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import type { components } from "@/lib/api/schema";

export type MoveChecks = components["schemas"]["MoveChecks"];

function local(day: string): Date {
  const [year, month, date] = day.split("-").map(Number);
  return new Date(year, month - 1, date);
}

/** Bloc 6.2 (E61) : préventif hors de sa semaine d'échéance (motif obligatoire) et / ou
 * changement d'équipe (motif facultatif). Annuler laisse l'OT à sa place. */
export function MoveConfirmDialog({
  label,
  checks,
  onConfirm,
  onCancel,
}: {
  label?: string;
  checks: MoveChecks;
  onConfirm: (reason: string) => Promise<void>;
  onCancel: () => void;
}) {
  const { t, i18n } = useTranslation();
  const [reason, setReason] = useState("");
  const [sending, setSending] = useState(false);
  const language = i18n.resolvedLanguage ?? "fr";
  const weekday = new Intl.DateTimeFormat(language, {
    weekday: "short",
    day: "2-digit",
    month: "2-digit",
  });
  const short = new Intl.DateTimeFormat(language, { day: "2-digit", month: "2-digit" });
  const number = new Intl.NumberFormat(language, { maximumFractionDigits: 1 });
  const hours = (value: string) => number.format(Number(value));
  const week = checks.out_of_week;
  const team = checks.team_change;
  const blocked = !checks.can_confirm || (checks.reason_required && !reason.trim());

  return (
    <Dialog open onOpenChange={(open) => !open && onCancel()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("planning.confirm.title")}</DialogTitle>
        </DialogHeader>
        {label && <p className="font-medium">{label}</p>}
        {week && (
          <section className="grid gap-1 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-700 dark:bg-amber-950/40">
            <p className="flex items-center gap-2 font-medium">
              <AlertTriangle className="size-4 text-amber-600" aria-hidden />
              {t("planning.confirm.outOfWeek")}
            </p>
            <p>
              {t("planning.confirm.due", {
                day: weekday.format(local(week.due_date)),
                week: week.week_number,
                placed: weekday.format(local(week.placed_on)),
              })}
            </p>
            <p>
              {t("planning.confirm.gap", {
                gap: week.gap_days > 0 ? `+${week.gap_days}` : String(week.gap_days),
                anchor: short.format(local(week.due_date)),
              })}
            </p>
          </section>
        )}
        {team && (
          <section className="grid gap-1 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-700 dark:bg-amber-950/40">
            <p className="flex items-center gap-2 font-medium">
              <AlertTriangle className="size-4 text-amber-600" aria-hidden />
              {t("planning.confirm.teamChange")}
            </p>
            <p>
              {t("planning.confirm.teams", { from: team.from_team_name, to: team.to_team_name })}
            </p>
            {team.from_employee_name && (
              <p>
                {t("planning.confirm.people", {
                  from: team.from_employee_name,
                  to: team.to_employee_name,
                })}
              </p>
            )}
          </section>
        )}
        <p className="text-sm text-muted-foreground">
          {t("planning.confirm.load", {
            day: short.format(local(checks.load.day)),
            before: hours(checks.load.before),
            after: hours(checks.load.after),
            capacity: hours(checks.load.capacity),
          })}
        </p>
        {!checks.can_confirm && (
          <p className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-900 dark:border-red-800 dark:bg-red-950/40 dark:text-red-100">
            {t("planning.confirm.plannerOnly")}
          </p>
        )}
        <Field
          id="move-reason"
          label={
            checks.reason_required
              ? t("planning.confirm.reasonRequired")
              : t("planning.confirm.reasonOptional")
          }
        >
          <Textarea
            id="move-reason"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </Field>
        <DialogFooter>
          <Button variant="outline" onClick={onCancel}>
            {t("common.cancel")}
          </Button>
          <Button
            disabled={blocked || sending}
            onClick={async () => {
              setSending(true);
              try {
                await onConfirm(reason.trim());
              } finally {
                setSending(false);
              }
            }}
          >
            {t("planning.confirm.submit")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
