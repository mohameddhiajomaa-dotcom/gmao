import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { api } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { formatDay } from "@/lib/format";

type Opportunities = components["schemas"]["WorkOrderOpportunities"];
type Candidate = Opportunities["candidates"][number];

const key = (id: string) => ["work-orders", "opportunities", id] as const;

function useOpportunities(id: string) {
  return useQuery({
    queryKey: key(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{id}/opportunities/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Préventives indisponibles");
      return data;
    },
  });
}

function useAccept(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { pm_plan: string; keep_anchor: boolean }) => {
      const { data, error } = await api.POST("/api/v1/work-orders/{id}/opportunities/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Ajout impossible");
      return data;
    },
    onSuccess: (data) => {
      queryClient.setQueryData(key(id), data);
      // Tâches, pièces, outillage et compétences de la gamme ont rejoint l'OT.
      void queryClient.invalidateQueries({ queryKey: ["work-orders"] });
    },
  });
}

/** Bloc 3.2 (E58) : préventives de la machine dont l'échéance tombe dans la marge de leur plan
 *  (ou est dépassée) — les faire pendant cet arrêt évite un second arrêt. */
export function OpportunityBanner({ workOrderId }: { workOrderId: string }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data } = useOpportunities(workOrderId);
  const [chosen, setChosen] = useState<Candidate | null>(null);
  if (!data || (data.candidates.length === 0 && data.accepted.length === 0)) return null;
  const title = t("workOrders.opportunity.title");

  return (
    <section
      aria-label={title}
      className="grid gap-2 rounded-lg border-2 border-amber-500 bg-amber-50 p-4 dark:bg-amber-950/30"
    >
      {data.candidates.length > 0 && (
        <>
          <h2 className="font-semibold">⚑ {title}</h2>
          <p className="text-sm">{t("workOrders.opportunity.why")}</p>
          <ul className="grid gap-2">
            {data.candidates.map((row) => (
              <li key={row.pm_plan} className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-sm">
                  <span className="font-mono">{row.code}</span> {row.name} · {row.target_code} —{" "}
                  {t("workOrders.opportunity.due", { date: formatDay(row.due_date, language) })} (
                  {row.overdue
                    ? t("workOrders.opportunity.overdue", { count: -row.days_left })
                    : t("workOrders.opportunity.daysLeft", { count: row.days_left })}
                  )
                </span>
                {data.can_accept && (
                  <Button size="sm" onClick={() => setChosen(row)}>
                    {t("workOrders.opportunity.accept")}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
      {data.accepted.length > 0 && (
        <ul className="grid gap-1 text-sm">
          {data.accepted.map((row) => (
            <li key={row.pm_plan}>
              ✓{" "}
              {t("workOrders.opportunity.added", {
                code: row.code,
                date: formatDay(row.due_date, language),
                mode: t(
                  row.keep_anchor ? "workOrders.opportunity.kept" : "workOrders.opportunity.reset",
                ),
              })}
            </li>
          ))}
        </ul>
      )}
      {chosen && (
        <AcceptDialog
          workOrderId={workOrderId}
          candidate={chosen}
          onClose={() => setChosen(null)}
        />
      )}
    </section>
  );
}

function AcceptDialog({
  workOrderId,
  candidate,
  onClose,
}: {
  workOrderId: string;
  candidate: Candidate;
  onClose: () => void;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const accept = useAccept(workOrderId);
  const [keep, setKeep] = useState(true);
  const day = (value: string | null | undefined) => (value ? formatDay(value, language) : "—");

  async function confirm() {
    try {
      await accept.mutateAsync({ pm_plan: candidate.pm_plan, keep_anchor: keep });
      toast.success(t("workOrders.opportunity.done", { code: candidate.code }));
      onClose();
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {t("workOrders.opportunity.dialogTitle", { code: candidate.code })}
          </DialogTitle>
        </DialogHeader>
        <p className="text-sm">{t("workOrders.opportunity.question")}</p>
        <fieldset className="grid gap-3">
          <label className="flex items-start gap-2 rounded-md border p-3 text-sm">
            <input
              type="radio"
              name="anchor"
              checked={keep}
              onChange={() => setKeep(true)}
              className="mt-1"
            />
            <span>
              <span className="font-medium">{t("workOrders.opportunity.keepLabel")}</span>
              <br />
              {t("workOrders.opportunity.keepHint", { date: day(candidate.next_if_kept) })}
            </span>
          </label>
          <label className="flex items-start gap-2 rounded-md border p-3 text-sm">
            <input
              type="radio"
              name="anchor"
              checked={!keep}
              onChange={() => setKeep(false)}
              className="mt-1"
            />
            <span>
              <span className="font-medium">{t("workOrders.opportunity.resetLabel")}</span>
              <br />
              {t("workOrders.opportunity.resetHint", { date: day(candidate.next_if_reset) })}
            </span>
          </label>
        </fieldset>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button onClick={() => void confirm()} disabled={accept.isPending}>
            {t("workOrders.opportunity.confirm")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
