import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useFailureTree, type FailureNode } from "@/features/work-orders/closure-api";
import { errorMessage } from "@/features/purchasing/messages";
import { formatDay } from "@/lib/format";
import { useClassify, useToClassify, type ToClassifyRow } from "./api";

function ClassifyDialog({ row, onClose }: { row: ToClassifyRow; onClose: () => void }) {
  const { t } = useTranslation();
  const { data: tree = [] } = useFailureTree(row.asset ?? undefined);
  const classify = useClassify();
  const [mode, setMode] = useState("");
  const [cause, setCause] = useState("");
  const [remedy, setRemedy] = useState("");
  const [addSynonym, setAddSynonym] = useState(true);
  const modes = tree.flatMap((cls) => cls.children.map((node) => ({ cls, node })));
  const chosen = modes.find((row) => row.node.id === mode)?.node;
  const causes: FailureNode[] = chosen?.children ?? [];
  const remedies: FailureNode[] = causes.find((node) => node.id === cause)?.children ?? [];

  async function submit() {
    try {
      await classify.mutateAsync({
        id: row.id,
        body: {
          failure_problem: mode,
          failure_cause: cause,
          failure_remedy: remedy,
          add_synonym: addSynonym,
        },
      });
      toast.success(t("failures.classified", { code: row.code }));
      onClose();
    } catch (error) {
      toast.error(errorMessage(error, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("failures.classifyTitle", { code: row.code })}</DialogTitle>
        </DialogHeader>
        <blockquote className="border-l-2 pl-3 text-sm italic">{row.failure_observed}</blockquote>
        <div className="grid gap-3">
          <Field id="classify-mode" label={t("failures.mode")}>
            <NativeSelect
              id="classify-mode"
              className="w-full"
              value={mode}
              onChange={(event) => {
                setMode(event.target.value);
                setCause("");
                setRemedy("");
              }}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {modes.map(({ cls, node }) => (
                <NativeSelectOption key={node.id} value={node.id}>
                  {`${cls.label} › ${node.code} · ${node.label}`}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="classify-cause" label={t("failures.cause")}>
            <NativeSelect
              id="classify-cause"
              className="w-full"
              disabled={!mode}
              value={cause}
              onChange={(event) => {
                setCause(event.target.value);
                setRemedy("");
              }}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {causes.map((node) => (
                <NativeSelectOption key={node.id} value={node.id}>
                  {`${node.code} · ${node.label}`}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="classify-remedy" label={t("failures.remedy")}>
            <NativeSelect
              id="classify-remedy"
              className="w-full"
              disabled={!cause}
              value={remedy}
              onChange={(event) => setRemedy(event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {remedies.map((node) => (
                <NativeSelectOption key={node.id} value={node.id}>
                  {`${node.code} · ${node.label}`}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <label className="flex items-center gap-2 text-sm">
            <Checkbox
              checked={addSynonym}
              onCheckedChange={(value) => setAddSynonym(value === true)}
              aria-label={t("failures.addSynonym")}
            />
            {t("failures.addSynonym")}
          </label>
          <p className="text-xs text-muted-foreground">
            {t("failures.newModeHint")}{" "}
            <Link to="/administration/failure-codes" className="underline">
              {t("failures.failureCodes")}
            </Link>
          </p>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button
            disabled={!mode || !cause || !remedy || classify.isPending}
            onClick={() => void submit()}
          >
            {t("failures.classify")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Bloc 1 : défaillances « Autre — à classer », pour le responsable maintenance et les méthodes. */
export function ToClassifyPage() {
  const { t, i18n } = useTranslation();
  const [page, setPage] = useState(1);
  const { data, isPending } = useToClassify(page);
  const [current, setCurrent] = useState<ToClassifyRow | null>(null);
  const rows = data?.results ?? [];
  return (
    <div className="grid gap-4">
      <div>
        <h1 className="text-2xl font-semibold">{t("failures.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("failures.description")}</p>
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("failures.empty")}</p>
      ) : (
        <table aria-label={t("failures.title")} className="w-full text-sm">
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="p-2 font-normal">{t("failures.workOrder")}</th>
              <th className="p-2 font-normal">{t("failures.machine")}</th>
              <th className="p-2 font-normal">{t("failures.class")}</th>
              <th className="p-2 font-normal">{t("failures.observed")}</th>
              <th className="p-2 font-normal">{t("failures.symptom")}</th>
              <th className="p-2 font-normal">{t("failures.end")}</th>
              <th className="p-2 font-normal" />
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="border-b align-top last:border-0">
                <td className="p-2">
                  <Link
                    to="/work-orders/$workOrderId"
                    params={{ workOrderId: row.id }}
                    className="font-mono underline-offset-2 hover:underline"
                  >
                    {row.code}
                  </Link>
                  <span className="block text-xs text-muted-foreground">{row.title}</span>
                </td>
                <td className="p-2 font-mono">{row.target_code}</td>
                <td className="p-2">{row.failure_class_label}</td>
                <td className="p-2">{row.failure_observed}</td>
                <td className="p-2">{row.symptom_label ?? "—"}</td>
                <td className="p-2">
                  {row.actual_end ? formatDay(row.actual_end.slice(0, 10), i18n.language) : "—"}
                </td>
                <td className="p-2">
                  <Button
                    size="sm"
                    aria-label={t("failures.classifyOf", { code: row.code })}
                    onClick={() => setCurrent(row)}
                  >
                    {t("failures.classify")}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {(data?.next || data?.previous) && (
        <div className="flex gap-2">
          <Button variant="outline" disabled={!data?.previous} onClick={() => setPage(page - 1)}>
            {t("common.previous")}
          </Button>
          <Button variant="outline" disabled={!data?.next} onClick={() => setPage(page + 1)}>
            {t("common.next")}
          </Button>
        </div>
      )}
      {current && <ClassifyDialog row={current} onClose={() => setCurrent(null)} />}
    </div>
  );
}
