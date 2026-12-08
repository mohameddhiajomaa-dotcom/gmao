import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { OverrideDialog } from "@/features/certifications/OverrideDialog";
import { isApiError } from "@/lib/api/errors";
import { isConfirmationNeeded, useSchedule, type ScheduleInput } from "./api";
import { MoveConfirmDialog, type MoveChecks } from "./MoveConfirmDialog";

type Pending = { input: ScheduleInput; issues: string[]; resolve: (done: boolean) => void };
type PendingConfirm = {
  input: ScheduleInput;
  checks: MoveChecks;
  resolve: (done: boolean) => void;
};

function employeeIssues(error: unknown): string[] {
  if (!isApiError(error)) return [];
  const value = error.errors?.employee;
  return Array.isArray(value) ? value.map(String) : [];
}

function firstError(error: unknown, fallback: string): string {
  if (!isApiError(error)) return fallback;
  const first = Object.values(error.errors ?? {})[0];
  return Array.isArray(first) ? String(first[0]) : error.detail;
}

/** Dépôt, déplacement ou affectation d'un candidat : avertissements affichés ; un déplacement
 * contrôlé (bloc 6.2 : hors semaine d'échéance, changement d'équipe) ouvre la fiche de
 * confirmation ; un refus de la règle 13 ouvre le forçage motivé pour le planificateur.
 * Renvoie `true` si c'est enregistré, `false` si c'est annulé ou refusé. */
export function useAssign(canOverride: boolean): {
  assign: (input: ScheduleInput) => Promise<boolean>;
  force: (input: ScheduleInput, issues: string[]) => Promise<boolean>;
  dialog: ReactNode;
} {
  const { t } = useTranslation();
  const schedule = useSchedule();
  const [pending, setPending] = useState<Pending | null>(null);
  const [confirming, setConfirming] = useState<PendingConfirm | null>(null);

  function report(warnings: string[]) {
    if (warnings.length) toast.warning(warnings.join(" "));
    else toast.success(t("planning.assigned"));
  }

  function force(input: ScheduleInput, issues: string[]) {
    return new Promise<boolean>((resolve) => setPending({ input, issues, resolve }));
  }

  async function assign(input: ScheduleInput): Promise<boolean> {
    try {
      const result = await schedule.mutateAsync(input);
      report(result.warnings);
      return true;
    } catch (error) {
      if (isConfirmationNeeded(error))
        return new Promise<boolean>((resolve) =>
          setConfirming({ input, checks: error.confirmation, resolve }),
        );
      const issues = employeeIssues(error);
      if (issues.length && canOverride) return force(input, issues);
      toast.error(firstError(error, t("common.unexpectedError")));
      return false;
    }
  }

  const dialog = (
    <>
      {confirming && (
        <MoveConfirmDialog
          label={confirming.input.label}
          checks={confirming.checks}
          onCancel={() => {
            confirming.resolve(false);
            setConfirming(null);
          }}
          onConfirm={async (reason) => {
            const current = confirming;
            setConfirming(null);
            current.resolve(await assign({ ...current.input, confirm_reason: reason }));
          }}
        />
      )}
      {pending && (
        <OverrideDialog
          issues={pending.issues}
          onConfirm={async (reason) => {
            // Le forçage repasse par assign : une confirmation de déplacement peut suivre.
            const current = pending;
            setPending(null);
            current.resolve(await assign({ ...current.input, override_reason: reason }));
          }}
          onOpenChange={(open) => {
            if (!open) {
              pending.resolve(false);
              setPending(null);
            }
          }}
        />
      )}
    </>
  );
  return { assign, force, dialog };
}
