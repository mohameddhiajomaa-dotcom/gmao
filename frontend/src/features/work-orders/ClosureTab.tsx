import { Check, X } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { AssetPicker, type AssetOption } from "@/features/assets/AssetPicker";
import { formatTimestamp } from "@/features/audit/format";
import { isApiError } from "@/lib/api/errors";
import { useMe } from "@/lib/auth/session";
import type { WorkOrder } from "./api";
import {
  useClosureCheck,
  useFailureTree,
  useSaveClosure,
  useSign,
  useSignatureImage,
  type FailureNode,
} from "./closure-api";
import { searchModes } from "./failure-search";
import { SignaturePad } from "./SignaturePad";

const LEVELS = ["failure_class", "failure_problem", "failure_cause", "failure_remedy"] as const;
type Level = (typeof LEVELS)[number];
/** « Autre — à classer » dans la liste des modes (bloc 1). */
const OTHER = "__other__";

/** Clôture (SPEC 6, règle 1) : conditions, codes en cascade, composant défaillant, rapport,
 *  signature dessinée. */
export function ClosureTab({ workOrder }: { workOrder: WorkOrder }) {
  const locked = ["CLOSED", "CANCELLED"].includes(workOrder.base_state);
  const canWrite = !locked && (workOrder.can_change || workOrder.can_execute);
  return (
    <div className="grid max-w-4xl gap-8">
      <Conditions workOrderId={workOrder.id} />
      <ClosureForm workOrder={workOrder} canWrite={canWrite} />
      <Signature workOrder={workOrder} canWrite={canWrite} />
    </div>
  );
}

function Conditions({ workOrderId }: { workOrderId: string }) {
  const { t } = useTranslation();
  const { data: rows = [] } = useClosureCheck(workOrderId);
  return (
    <section className="grid gap-2">
      <h2 className="text-lg font-semibold">{t("workOrders.closure.conditions")}</h2>
      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("workOrders.closure.noConditions")}</p>
      ) : (
        <ul aria-label={t("workOrders.closure.conditions")} className="grid gap-1 text-sm">
          {rows.map((row) => (
            <li key={row.key} className="flex items-center gap-2">
              {row.ok ? (
                <Check className="size-4 text-green-600" aria-hidden />
              ) : (
                <X className="size-4 text-destructive" aria-hidden />
              )}
              <span>{row.label}</span>
              <span className="sr-only">
                {row.ok ? t("workOrders.closure.ok") : t("workOrders.closure.todo")}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function ClosureForm({ workOrder, canWrite }: { workOrder: WorkOrder; canWrite: boolean }) {
  const { t } = useTranslation();
  const { data: tree = [] } = useFailureTree(workOrder.asset);
  const save = useSaveClosure(workOrder.id);
  const [codes, setCodes] = useState<Record<Level, string>>({
    failure_class: workOrder.failure_class ?? "",
    failure_problem: workOrder.failure_problem ?? "",
    failure_cause: workOrder.failure_cause ?? "",
    failure_remedy: workOrder.failure_remedy ?? "",
  });
  const [component, setComponent] = useState<AssetOption | null>(
    workOrder.failed_component
      ? { id: workOrder.failed_component, code: workOrder.failed_component_code ?? "", name: "" }
      : null,
  );
  const [report, setReport] = useState(workOrder.completion_report ?? "");
  const [toClassify, setToClassify] = useState(workOrder.failure_to_classify ?? false);
  const [observed, setObserved] = useState(workOrder.failure_observed ?? "");
  const [query, setQuery] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const matches = searchModes(tree, query);

  // Options de chaque niveau : enfants du code choisi au niveau précédent.
  const options: FailureNode[][] = [];
  let current: FailureNode[] = tree;
  for (const level of LEVELS) {
    options.push(current);
    const chosen = current.find((node) => node.id === codes[level]);
    current = chosen?.children ?? [];
  }

  function choose(index: number, value: string) {
    if (LEVELS[index] === "failure_problem") {
      setToClassify(value === OTHER);
      if (value === OTHER) value = "";
    }
    if (index === 0) setToClassify(false);
    setCodes((previous) => {
      const next = { ...previous, [LEVELS[index]]: value };
      for (const level of LEVELS.slice(index + 1)) next[level] = "";
      return next;
    });
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setErrors({});
    try {
      const result = await save.mutateAsync({
        version: workOrder.version,
        failure_class: codes.failure_class || null,
        failure_problem: codes.failure_problem || null,
        failure_cause: codes.failure_cause || null,
        failure_remedy: codes.failure_remedy || null,
        failure_to_classify: toClassify,
        failure_observed: toClassify ? observed : "",
        failed_component: component?.id ?? null,
        completion_report: report,
      });
      if (result.signatureCleared) toast.warning(t("workOrders.closure.signatureCleared"));
      else toast.success(t("workOrders.closure.saved"));
    } catch (error) {
      if (isApiError(error) && error.code === "stale_version") {
        toast.error(t("workOrders.staleVersion"));
        return;
      }
      if (isApiError(error)) {
        const fields = Object.fromEntries(
          Object.entries(error.errors ?? {}).map(([field, messages]) => [
            field,
            String((messages as string[])[0]),
          ]),
        );
        setErrors(fields);
        if (Object.keys(fields).length === 0) toast.error(error.detail);
      } else {
        toast.error(t("common.unexpectedError"));
      }
    }
  }

  return (
    <form onSubmit={onSubmit} noValidate className="grid gap-4">
      <h2 className="text-lg font-semibold">{t("workOrders.closure.codes")}</h2>
      {workOrder.symptom_label && (
        <p className="text-sm">
          {t("workOrders.closure.reportedSymptom", { symptom: workOrder.symptom_label })}
        </p>
      )}
      {canWrite && (
        <div className="grid gap-2">
          <Field id="closure-mode-search" label={t("workOrders.closure.searchMode")}>
            <Input
              id="closure-mode-search"
              type="search"
              value={query}
              placeholder={t("workOrders.closure.searchModeHint")}
              onChange={(event) => setQuery(event.target.value)}
            />
          </Field>
          {matches.length > 0 && (
            <ul className="grid gap-1">
              {matches.map(({ cls, mode, synonym }) => (
                <li key={mode.id}>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="h-auto justify-start whitespace-normal text-left"
                    onClick={() => {
                      setToClassify(false);
                      setCodes({
                        failure_class: cls.id,
                        failure_problem: mode.id,
                        failure_cause: "",
                        failure_remedy: "",
                      });
                      setQuery("");
                    }}
                  >
                    {`${mode.code} · ${mode.label}`}
                    {synonym && <span className="text-muted-foreground">{` — ${synonym}`}</span>}
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        {LEVELS.filter(
          (level) => !toClassify || level === "failure_class" || level === "failure_problem",
        ).map((level, index) => (
          <Field
            key={level}
            id={`closure-${level}`}
            label={t(`workOrders.closure.levels.${level}`)}
            error={errors[level]}
          >
            <NativeSelect
              id={`closure-${level}`}
              className="w-full"
              disabled={!canWrite || (index > 0 && !codes[LEVELS[index - 1]])}
              value={level === "failure_problem" && toClassify ? OTHER : codes[level]}
              onChange={(event) => choose(index, event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {options[index].map((node) => (
                <NativeSelectOption key={node.id} value={node.id}>
                  {node.code} · {node.label}
                </NativeSelectOption>
              ))}
              {level === "failure_problem" && codes.failure_class && (
                <NativeSelectOption value={OTHER}>
                  {t("workOrders.closure.otherToClassify")}
                </NativeSelectOption>
              )}
            </NativeSelect>
          </Field>
        ))}
      </div>
      {toClassify && (
        <Field
          id="closure-observed"
          label={t("workOrders.closure.observed")}
          error={errors.failure_observed}
        >
          <Textarea
            id="closure-observed"
            rows={2}
            disabled={!canWrite}
            value={observed}
            placeholder={t("workOrders.closure.observedHint")}
            onChange={(event) => setObserved(event.target.value)}
          />
        </Field>
      )}
      <div className="grid gap-1">
        <AssetPicker
          id="closure-component"
          label={t("workOrders.closure.failedComponent")}
          value={component}
          onChange={setComponent}
          siteId={workOrder.site}
          disabled={!canWrite}
        />
        {errors.failed_component && (
          <p className="text-sm text-destructive">{errors.failed_component}</p>
        )}
      </div>
      <Field
        id="closure-report"
        label={t("workOrders.closure.report")}
        error={errors.completion_report}
      >
        <Textarea
          id="closure-report"
          rows={5}
          disabled={!canWrite}
          value={report}
          onChange={(event) => setReport(event.target.value)}
        />
      </Field>
      {canWrite && (
        <div>
          <Button type="submit" disabled={save.isPending}>
            {t("workOrders.closure.save")}
          </Button>
        </div>
      )}
    </form>
  );
}

function Signature({ workOrder, canWrite }: { workOrder: WorkOrder; canWrite: boolean }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const sign = useSign(workOrder.id);
  const [name, setName] = useState(me?.full_name ?? "");
  const [image, setImage] = useState<string | null>(null);
  const preview = useSignatureImage(workOrder.signature_url);
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const canSign = canWrite && workOrder.base_state === "COMPLETED";

  async function onSign() {
    if (!image || !name.trim()) return;
    try {
      await sign.mutateAsync({ name: name.trim(), image });
      toast.success(t("workOrders.closure.signed"));
      setImage(null);
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <section className="grid gap-3">
      <h2 className="text-lg font-semibold">{t("workOrders.closure.signature")}</h2>
      {workOrder.signed_at ? (
        <div className="grid gap-1 text-sm">
          <p>
            {t("workOrders.closure.signedBy", {
              name: workOrder.signed_by_name,
              at: formatTimestamp(workOrder.signed_at, language, timeZone),
            })}
          </p>
          {preview && (
            <img
              src={preview}
              alt={t("workOrders.closure.signature")}
              className="max-h-28 max-w-xs rounded border bg-white"
            />
          )}
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">{t("workOrders.closure.notSigned")}</p>
      )}
      {canSign ? (
        <div className="grid gap-3">
          <Field id="signature-name" label={t("workOrders.closure.signer")}>
            <Input id="signature-name" value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <SignaturePad onChange={setImage} />
          <div>
            <Button disabled={!image || !name.trim() || sign.isPending} onClick={onSign}>
              {t("workOrders.closure.sign")}
            </Button>
          </div>
        </div>
      ) : (
        canWrite && (
          <p className="text-sm text-muted-foreground">
            {t("workOrders.closure.signWhenCompleted")}
          </p>
        )
      )}
    </section>
  );
}
