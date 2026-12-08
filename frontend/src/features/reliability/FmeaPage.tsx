import { Link, useNavigate } from "@tanstack/react-router";
import { Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CommentsPanel } from "@/features/attachments/CommentsPanel";
import { DocumentsPanel } from "@/features/attachments/DocumentsPanel";
import { HistoryList } from "@/features/audit/HistoryList";
import { errorMessage } from "@/features/purchasing/messages";
import { formatDay } from "@/lib/format";
import {
  downloadFmea,
  useFmea,
  useFmeaActions,
  useFmeaGrid,
  type Fmea,
  type FmeaLine,
} from "./api";
import { ConvertDialog } from "./ConvertDialog";
import { FmeaLineDialog } from "./FmeaLineDialog";
import { fmeaTarget } from "./format";
import { ActionStatusBadge, CriticalityPill, FmeaStatusBadge } from "./labels";

/** Fiche d'une AMDEC (lot 22.1) : éditeur en grille, suivi des actions, plan préventif. */
export function FmeaPage({ fmeaId }: { fmeaId: string }) {
  const { t } = useTranslation();
  const { data: fmea, isPending, isError } = useFmea(fmeaId);
  if (isPending) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  if (isError || !fmea) return <p role="alert">{t("reliability.notFound")}</p>;
  return (
    <div className="grid gap-4">
      <Link to="/reliability/fmeas" className="text-sm text-muted-foreground hover:underline">
        ‹ {t("reliability.pageTitle")}
      </Link>
      <FmeaHeader fmea={fmea} />
      <Tabs defaultValue="lines">
        <TabsList>
          <TabsTrigger value="lines">{t("reliability.tabs.lines")}</TabsTrigger>
          <TabsTrigger value="documents">{t("reliability.tabs.documents")}</TabsTrigger>
        </TabsList>
        <TabsContent value="lines" className="pt-2">
          <FmeaLinesTable fmea={fmea} />
        </TabsContent>
        <TabsContent value="documents" className="grid gap-6 pt-2">
          <DocumentsPanel target={`reliability.fmea:${fmea.id}`} canEdit={fmea.can_edit_tracking} />
          <CommentsPanel target={`reliability.fmea:${fmea.id}`} />
          <HistoryList resource="fmeas" id={fmea.id} />
        </TabsContent>
      </Tabs>
    </div>
  );
}

function FmeaHeader({ fmea }: { fmea: Fmea }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const navigate = useNavigate();
  const actions = useFmeaActions(fmea.id);
  const [confirming, setConfirming] = useState<"validate" | "revision" | null>(null);
  const writable = fmea.can_edit_tracking;

  async function run(action: () => Promise<Fmea>, done: string, open = false) {
    try {
      const result = await action();
      toast.success(done);
      if (open) void navigate({ to: "/reliability/fmeas/$fmeaId", params: { fmeaId: result.id } });
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div className="grid gap-1">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-semibold">
            <span className="font-mono">{fmea.code}</span>{" "}
            {t("reliability.revisionShort", { revision: fmea.revision })}
          </h1>
          <FmeaStatusBadge status={fmea.status} />
        </div>
        <p className="text-sm">
          {fmea.title} ·{" "}
          {fmea.is_generic ? (
            t("reliability.genericOf", { type: fmeaTarget(fmea) })
          ) : (
            <Link
              to="/assets/$assetId"
              params={{ assetId: fmea.asset as string }}
              className="underline-offset-4 hover:underline"
            >
              {fmeaTarget(fmea)}
            </Link>
          )}
        </p>
        <p className="text-sm text-muted-foreground">
          {fmea.site_code ?? t("reliability.allSites")}
          {fmea.team ? ` · ${t("reliability.team")} : ${fmea.team}` : ""}
          {fmea.analysed_on ? ` · ${formatDay(fmea.analysed_on, language)}` : ""}
          {fmea.validated_by_name
            ? ` · ${t("reliability.validatedBy", { name: fmea.validated_by_name })}`
            : ""}
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button
          variant="outline"
          onClick={() =>
            void downloadFmea(fmea).catch(() => toast.error(t("common.unexpectedError")))
          }
        >
          {t("reliability.export")}
        </Button>
        {writable && fmea.status === "DRAFT" && (
          <Button onClick={() => setConfirming("validate")}>{t("reliability.validate")}</Button>
        )}
        {writable && fmea.status === "VALIDATED" && (
          <Button variant="outline" onClick={() => setConfirming("revision")}>
            {t("reliability.newRevision")}
          </Button>
        )}
      </div>
      <ConfirmDialog
        open={confirming === "validate"}
        onOpenChange={(open) => !open && setConfirming(null)}
        title={t("reliability.validateTitle", { code: fmea.code })}
        description={t("reliability.validateDescription")}
        confirmLabel={t("reliability.validate")}
        onConfirm={() =>
          run(() => actions.validate.mutateAsync(undefined), t("reliability.validated"))
        }
      />
      <ConfirmDialog
        open={confirming === "revision"}
        onOpenChange={(open) => !open && setConfirming(null)}
        title={t("reliability.newRevision")}
        description={t("reliability.newRevisionDescription", { revision: fmea.revision + 1 })}
        confirmLabel={t("reliability.newRevision")}
        onConfirm={() =>
          run(
            () => actions.newRevision.mutateAsync(undefined),
            t("reliability.revisionCreated"),
            true,
          )
        }
      />
    </div>
  );
}

function FmeaLinesTable({ fmea }: { fmea: Fmea }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: grid } = useFmeaGrid();
  const actions = useFmeaActions(fmea.id);
  const [editing, setEditing] = useState<FmeaLine | "new" | null>(null);
  const [converting, setConverting] = useState<FmeaLine | null>(null);

  return (
    <section className="grid gap-3">
      {grid && (
        <p className="text-xs text-muted-foreground">
          {t("reliability.gridHint", {
            acceptable: grid.acceptable_threshold,
            critical: grid.critical_threshold,
            max: grid.max_criticality,
          })}
        </p>
      )}
      <div className="overflow-x-auto">
        <table className="w-full min-w-[64rem] text-sm" aria-label={t("reliability.linesTable")}>
          <thead>
            <tr className="border-b text-left align-bottom text-muted-foreground">
              <th className="py-2 pr-2 font-medium">#</th>
              <th className="py-2 pr-2 font-medium">{t("reliability.fields.function")}</th>
              <th className="py-2 pr-2 font-medium">{t("reliability.fields.failure_mode")}</th>
              <th className="py-2 pr-2 font-medium">{t("reliability.fields.effect")}</th>
              <th className="py-2 pr-2 font-medium">{t("reliability.fields.cause")}</th>
              <th className="py-2 pr-2 font-medium">{t("reliability.fields.detection_means")}</th>
              <th className="py-2 pr-1 text-center font-medium">G</th>
              <th className="py-2 pr-1 text-center font-medium">F</th>
              <th className="py-2 pr-1 text-center font-medium">D</th>
              <th className="py-2 pr-2 text-center font-medium">C</th>
              <th className="py-2 pr-2 font-medium">
                {t("reliability.fields.recommended_action")}
              </th>
              <th className="py-2 pr-2 font-medium">{t("reliability.followUp")}</th>
              <th className="py-2 pr-2 text-center font-medium">C&apos;</th>
              <th className="py-2 font-medium">
                <span className="sr-only">{t("reliability.actions")}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {fmea.lines.map((line) => (
              <tr key={line.id} className="border-b align-top">
                <td className="py-2 pr-2 tabular-nums">{line.sequence}</td>
                <td className="py-2 pr-2">{line.function}</td>
                <td className="py-2 pr-2">
                  {line.failure_mode}
                  {line.failure_code_label && (
                    <div className="text-xs text-muted-foreground">{line.failure_code_label}</div>
                  )}
                </td>
                <td className="py-2 pr-2">{line.effect}</td>
                <td className="py-2 pr-2">{line.cause}</td>
                <td className="py-2 pr-2">{line.detection_means}</td>
                <td className="py-2 pr-1 text-center tabular-nums">{line.severity ?? "—"}</td>
                <td className="py-2 pr-1 text-center tabular-nums">{line.occurrence ?? "—"}</td>
                <td className="py-2 pr-1 text-center tabular-nums">{line.detection ?? "—"}</td>
                <td className="py-2 pr-2 text-center">
                  <CriticalityPill value={line.criticality} band={line.band} />
                </td>
                <td className="py-2 pr-2">
                  {line.recommended_action || "—"}
                  {line.pm_plan_code && (
                    <div className="text-xs text-emerald-700">
                      {t("reliability.planCreated", { code: line.pm_plan_code })}
                    </div>
                  )}
                </td>
                <td className="py-2 pr-2">
                  {line.recommended_action ? (
                    <div className="grid gap-1 text-xs">
                      <ActionStatusBadge status={line.action_status} />
                      {line.action_owner_name && <span>{line.action_owner_name}</span>}
                      {line.action_due_on && (
                        <span
                          className={line.is_overdue ? "font-medium text-destructive" : undefined}
                        >
                          {formatDay(line.action_due_on, language)}
                          {line.is_overdue ? ` · ${t("reliability.late")}` : ""}
                        </span>
                      )}
                    </div>
                  ) : (
                    "—"
                  )}
                </td>
                <td className="py-2 pr-2 text-center">
                  <CriticalityPill value={line.criticality_after} band={line.band_after} />
                </td>
                <td className="py-2 text-right">
                  <div className="flex flex-wrap justify-end gap-1">
                    {fmea.can_edit_tracking && (
                      <Button size="sm" variant="ghost" onClick={() => setEditing(line)}>
                        {t("common.edit")}
                      </Button>
                    )}
                    {fmea.can_edit_tracking && line.recommended_action && !line.pm_plan && (
                      <Button size="sm" variant="outline" onClick={() => setConverting(line)}>
                        {t("reliability.createPlan")}
                      </Button>
                    )}
                    {fmea.can_edit_analysis && (
                      <Button
                        size="icon"
                        variant="ghost"
                        aria-label={t("reliability.deleteLine", { sequence: line.sequence })}
                        onClick={() =>
                          void actions.deleteLine
                            .mutateAsync(line.id)
                            .catch((failure) =>
                              toast.error(errorMessage(failure, t("common.unexpectedError"))),
                            )
                        }
                      >
                        <Trash2 className="size-4" />
                      </Button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {fmea.lines.length === 0 && (
        <p className="text-sm text-muted-foreground">{t("reliability.noLine")}</p>
      )}
      {fmea.can_edit_analysis && (
        <div>
          <Button variant="outline" onClick={() => setEditing("new")}>
            {t("reliability.addLine")}
          </Button>
        </div>
      )}
      {editing && grid && (
        <FmeaLineDialog
          fmea={fmea}
          grid={grid}
          line={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
        />
      )}
      {converting && (
        <ConvertDialog fmea={fmea} line={converting} onClose={() => setConverting(null)} />
      )}
    </section>
  );
}
