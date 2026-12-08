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
import { useCriticalityGrid, type CriticalityGrid } from "@/features/asset-classes/api";
import { formatTimestamp } from "@/features/audit/format";
import { isApiError } from "@/lib/api/errors";
import { useMe } from "@/lib/auth/session";
import { useAssess, useAssessments, type Asset } from "./api";
import { CriticalityBadge } from "./labels";

const NOTES = ["1", "2", "3", "4"];

/** Même calcul que l'API : note pondérée arrondie au centième, puis classe A, B ou C. */
function preview(grid: CriticalityGrid, scores: Record<string, string>) {
  let weighted = 0;
  let total = 0;
  for (const criterion of grid.criteria) {
    weighted += criterion.weight * Number(scores[criterion.code]);
    total += criterion.weight;
  }
  const score = total > 0 ? Math.round((weighted / total) * 100) / 100 : 0;
  const result =
    score >= Number(grid.threshold_a) ? "A" : score >= Number(grid.threshold_b) ? "B" : "C";
  return { score, result };
}

export function CriticalityDialog({
  asset,
  onOpenChange,
}: {
  asset: Asset;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const { data: grid } = useCriticalityGrid();
  const { data: history = [] } = useAssessments(asset.id);
  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{t("assets.assessTitle", { code: asset.code })}</DialogTitle>
        </DialogHeader>
        {grid ? (
          <AssessmentForm
            asset={asset}
            grid={grid}
            initial={history[0]?.scores}
            onDone={() => onOpenChange(false)}
          />
        ) : (
          <p className="text-muted-foreground">{t("common.loading")}</p>
        )}
        {history.length > 0 && <AssessmentHistory rows={history} />}
      </DialogContent>
    </Dialog>
  );
}

function AssessmentForm({
  asset,
  grid,
  initial,
  onDone,
}: {
  asset: Asset;
  grid: CriticalityGrid;
  initial?: Record<string, number>;
  onDone: () => void;
}) {
  const { t, i18n } = useTranslation();
  const assess = useAssess(asset.id);
  const [scores, setScores] = useState<Record<string, string>>(() =>
    Object.fromEntries(grid.criteria.map((c) => [c.code, String(initial?.[c.code] ?? 2)])),
  );
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const { score, result } = preview(grid, scores);
  const formatted = new Intl.NumberFormat(i18n.resolvedLanguage ?? "fr", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(score);

  async function submit() {
    setError(null);
    try {
      await assess.mutateAsync({
        scores: Object.fromEntries(grid.criteria.map((c) => [c.code, Number(scores[c.code])])),
        comment: comment.trim(),
      });
      toast.success(t("assets.assessed"));
      onDone();
    } catch (failure) {
      setError(isApiError(failure) ? failure.detail : t("common.unexpectedError"));
    }
  }

  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted-foreground">{t("assets.assessHint")}</p>
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
        {grid.criteria.map((criterion) => (
          <Field key={criterion.code} id={`score-${criterion.code}`} label={criterion.label}>
            <NativeSelect
              id={`score-${criterion.code}`}
              className="w-full"
              value={scores[criterion.code]}
              onChange={(event) => setScores({ ...scores, [criterion.code]: event.target.value })}
            >
              {NOTES.map((note) => (
                <NativeSelectOption key={note} value={note}>
                  {note}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
        ))}
      </div>
      <p className="flex items-center gap-2 text-sm" aria-live="polite">
        <span className="text-muted-foreground">{t("assets.weightedScore")}</span>
        <span className="font-medium">{`${formatted} — ${result}`}</span>
      </p>
      <Field id="assessment-comment" label={t("assets.comment")}>
        <Textarea
          id="assessment-comment"
          rows={2}
          value={comment}
          onChange={(event) => setComment(event.target.value)}
        />
      </Field>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onDone}>
          {t("common.cancel")}
        </Button>
        <Button type="button" disabled={assess.isPending} onClick={() => void submit()}>
          {t("common.save")}
        </Button>
      </DialogFooter>
    </div>
  );
}

function AssessmentHistory({ rows }: { rows: ReturnType<typeof useAssessments>["data"] & {} }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  return (
    <section className="grid gap-2 border-t pt-3" aria-labelledby="assessment-history">
      <h3 id="assessment-history" className="text-sm font-medium">
        {t("assets.assessmentHistory")}
      </h3>
      <ul className="grid gap-1 text-sm">
        {rows.map((row) => (
          <li key={row.id} className="flex flex-wrap items-center gap-2">
            <CriticalityBadge criticality={row.result} />
            <span>{row.weighted_score}</span>
            <span className="text-muted-foreground">
              {formatTimestamp(row.assessed_at, i18n.resolvedLanguage ?? "fr", timeZone)}
              {row.assessed_by ? ` · ${row.assessed_by.full_name}` : ""}
            </span>
            {row.comment && <span className="italic">{row.comment}</span>}
          </li>
        ))}
      </ul>
    </section>
  );
}
