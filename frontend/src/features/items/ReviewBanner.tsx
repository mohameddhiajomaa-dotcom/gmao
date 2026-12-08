import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { isApiError } from "@/lib/api/errors";
import { useOrgPermission } from "@/lib/auth/permissions";
import { useMarkReviewed, type Item } from "./api";

/** Règle 12 : article « à revoir », avec son motif ; « Marquer comme revu » (note facultative). */
export function ReviewBanner({ item }: { item: Item }) {
  const { t } = useTranslation();
  const canEdit = useOrgPermission("inventory.change_item");
  const markReviewed = useMarkReviewed(item.id);
  const [note, setNote] = useState("");
  if (item.review_status !== "TO_REVIEW") return null;

  async function submit() {
    try {
      await markReviewed.mutateAsync(note.trim());
      toast.success(t("items.reviewBanner.done"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <div
      role="status"
      aria-label={t("items.reviewBanner.title")}
      className="grid gap-2 rounded-md border border-orange-400 bg-orange-50 p-3 text-sm dark:bg-orange-950/30"
    >
      <p className="font-medium">{t("items.reviewBanner.title")}</p>
      <p>{item.review_reason}</p>
      {canEdit && (
        <div className="flex flex-wrap items-end gap-2">
          <div className="grid flex-1 gap-1">
            <Label htmlFor="review-note">{t("items.reviewBanner.note")}</Label>
            <Input
              id="review-note"
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          </div>
          <Button
            type="button"
            variant="outline"
            disabled={markReviewed.isPending}
            onClick={() => void submit()}
          >
            {t("items.reviewBanner.action")}
          </Button>
        </div>
      )}
    </div>
  );
}
