import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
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
import type { WorkOrder } from "./api";
import { failedTransition, transitionLabelKey } from "./transitions";
import { useApplyTransition, type TransitionRow } from "./sheet-api";

/** Changement de statut qui exige un commentaire (historisé avec la transition). */
export function TransitionDialog({
  workOrder,
  transition,
  onOpenChange,
}: {
  workOrder: WorkOrder;
  transition: TransitionRow;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const apply = useApplyTransition(workOrder.id);
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const action = t(transitionLabelKey(transition, workOrder.base_state));

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (transition.comment_required && !comment.trim()) {
      setError(t("workOrders.commentRequired"));
      return;
    }
    try {
      await apply.mutateAsync({ to_status: transition.to_status, comment: comment.trim() });
      toast.success(t("workOrders.statusChanged", { status: transition.label }));
      onOpenChange(false);
    } catch (failure) {
      failedTransition(failure, t("common.unexpectedError"));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {action} — {workOrder.code}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <Field id="transition-comment" label={t("workOrders.comment")} error={error ?? undefined}>
            <Textarea
              id="transition-comment"
              rows={3}
              value={comment}
              onChange={(event) => setComment(event.target.value)}
            />
          </Field>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={apply.isPending}>
              {t("workOrders.confirm")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
