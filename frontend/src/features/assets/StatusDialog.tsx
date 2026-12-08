import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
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
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { isApiError } from "@/lib/api/errors";
import { assetStatusEnumValues } from "@/lib/api/schema";
import { useChangeStatus, type Asset, type AssetStatus } from "./api";

/** Changement de statut avec son motif ; la réforme est définitive (et motivée). */
export function StatusDialog({
  asset,
  onOpenChange,
}: {
  asset: Asset;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const options = assetStatusEnumValues.filter((value) => value !== asset.status);
  const [status, setStatus] = useState<AssetStatus>(options[0]);
  const [reason, setReason] = useState("");
  const [reasonError, setReasonError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const change = useChangeStatus(asset.id);
  const queryClient = useQueryClient();
  const decommission = status === "DECOMMISSIONED";

  async function submit() {
    setReasonError(null);
    setError(null);
    if (decommission && !reason.trim()) {
      setReasonError(t("assets.decommissionReasonRequired"));
      return;
    }
    try {
      await change.mutateAsync({ status, reason: reason.trim() });
      // Règle 12 : des articles ont pu passer « à revoir ».
      if (decommission) await queryClient.invalidateQueries({ queryKey: ["items"] });
      toast.success(t("assets.statusChanged"));
      onOpenChange(false);
    } catch (failure) {
      setError(isApiError(failure) ? failure.detail : t("common.unexpectedError"));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("assets.changeStatusTitle", { code: asset.code })}</DialogTitle>
        </DialogHeader>
        <div className="grid gap-4">
          <Field id="status-value" label={t("assets.newStatus")}>
            <NativeSelect
              id="status-value"
              className="w-full"
              value={status}
              onChange={(event) => setStatus(event.target.value as AssetStatus)}
            >
              {options.map((value) => (
                <NativeSelectOption key={value} value={value}>
                  {t(`assets.statuses.${value}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          {decommission && (
            <p className="rounded-md border border-destructive/40 bg-destructive/5 p-3 text-sm">
              {t("assets.decommissionWarning")}
              <span className="block pt-1">{t("assets.decommissionPartsWarning")}</span>
            </p>
          )}
          <Field id="status-reason" label={t("assets.reason")} error={reasonError ?? undefined}>
            <Textarea
              id="status-reason"
              rows={3}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </Field>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            {t("common.cancel")}
          </Button>
          <Button
            type="button"
            variant={decommission ? "destructive" : "default"}
            disabled={change.isPending}
            onClick={() => void submit()}
          >
            {t("common.save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
