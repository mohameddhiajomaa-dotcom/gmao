import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { PageHeader } from "@/components/page/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { formatTimestamp } from "@/features/audit/format";
import { errorMessage } from "@/features/purchasing/messages";
import { useMe } from "@/lib/auth/session";
import { useDecideChange, usePendingChanges, type ParameterChange } from "./api";
import { num } from "./format";

/** Modifications de paramètres critiques à approuver (règle 4, lot 18). */
export function ParameterChangesPage() {
  const { t } = useTranslation();
  const { data: rows = [], isPending } = usePendingChanges();
  return (
    <div className="grid gap-4">
      <PageHeader title={t("parameterChanges.title")} description={t("parameterChanges.hint")} />
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : rows.length === 0 ? (
        <p className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">
          {t("parameterChanges.empty")}
        </p>
      ) : (
        <ul className="grid gap-3" aria-label={t("parameterChanges.title")}>
          {rows.map((row) => (
            <ChangeCard key={row.id} change={row} />
          ))}
        </ul>
      )}
    </div>
  );
}

function ChangeCard({ change }: { change: ParameterChange }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const zone = me?.organisation?.timezone ?? "Africa/Tunis";
  const decide = useDecideChange();
  const [comment, setComment] = useState("");
  const run = async (approve: boolean) => {
    try {
      await decide.mutateAsync({ id: change.id, approve, comment });
      toast.success(approve ? t("parameterChanges.approved") : t("parameterChanges.rejected"));
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    }
  };
  return (
    <li
      className="grid gap-2 rounded-xl border bg-card p-4"
      aria-label={`${change.asset_code} · ${change.parameter_name}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="flex flex-wrap items-center gap-2">
          <Link
            to="/assets/$assetId"
            params={{ assetId: change.asset }}
            search={{ tab: "parameters" }}
            className="font-mono font-semibold underline-offset-4 hover:underline"
          >
            {change.asset_code}
          </Link>
          <span>{change.asset_name}</span>
          <Badge variant="destructive">{t("parameters.critical")}</Badge>
          {change.recipe_label && <Badge variant="outline">{change.recipe_label}</Badge>}
        </span>
        <span className="text-xs text-muted-foreground">
          {change.requested_by_name} · {formatTimestamp(change.requested_at, language, zone)}
        </span>
      </div>
      <p className="text-lg">
        <span className="font-medium">{change.parameter_name}</span> —{" "}
        {t(`parameters.fields.${change.field}`)} :{" "}
        <span className="tabular-nums">{num(change.old_value, language)}</span> →{" "}
        <span className="font-semibold tabular-nums">{num(change.new_value, language)}</span>
      </p>
      <p className="text-sm text-muted-foreground">{change.reason}</p>
      {change.can_decide ? (
        <div className="grid gap-2">
          <Textarea
            rows={2}
            aria-label={t("parameterChanges.comment")}
            placeholder={t("parameterChanges.comment")}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
          />
          <span className="flex gap-2">
            <Button disabled={decide.isPending} onClick={() => void run(true)}>
              {t("parameterChanges.approve")}
            </Button>
            <Button variant="outline" disabled={decide.isPending} onClick={() => void run(false)}>
              {t("parameterChanges.reject")}
            </Button>
          </span>
        </div>
      ) : (
        <p className="text-xs text-muted-foreground">{t("parameterChanges.cannotDecide")}</p>
      )}
    </li>
  );
}
