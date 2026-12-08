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

/** Règle 13 : l'affectation ne respecte pas les exigences ; un planificateur peut la forcer
 * avec un motif, historisé sur l'affectation. */
export function OverrideDialog({
  issues,
  onConfirm,
  onOpenChange,
}: {
  issues: string[];
  onConfirm: (reason: string) => Promise<void>;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const [reason, setReason] = useState("");
  const [sending, setSending] = useState(false);
  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("certifications.overrideTitle")}</DialogTitle>
        </DialogHeader>
        <ul className="grid list-disc gap-1 pl-5 text-sm">
          {issues.map((issue) => (
            <li key={issue}>{issue}</li>
          ))}
        </ul>
        <Field id="override-reason" label={t("certifications.overrideReason")}>
          <Textarea
            id="override-reason"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </Field>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t("common.cancel")}
          </Button>
          <Button
            variant="destructive"
            disabled={!reason.trim() || sending}
            onClick={async () => {
              setSending(true);
              try {
                await onConfirm(reason.trim());
                onOpenChange(false);
              } finally {
                setSending(false);
              }
            }}
          >
            {t("certifications.override")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
