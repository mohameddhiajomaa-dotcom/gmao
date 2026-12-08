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
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { useEmployeeOptions } from "@/features/employees/api";
import { useFailureCodes } from "@/features/failure-codes/api";
import { errorMessage } from "@/features/purchasing/messages";
import {
  useFmeaActions,
  type ActionStatus,
  type Fmea,
  type FmeaGrid,
  type FmeaLine,
  type FmeaLineInput,
} from "./api";

type Scale = FmeaGrid["severity_scale"];

const TEXTS = ["function", "failure_mode", "effect", "cause", "detection_means"] as const;
const RATINGS = [
  ["severity", "severity_scale"],
  ["occurrence", "occurrence_scale"],
  ["detection", "detection_scale"],
] as const;
const STATUSES: ActionStatus[] = ["TODO", "IN_PROGRESS", "DONE"];

function rating(value: number | null | undefined): string {
  return value == null ? "" : String(value);
}

function RatingSelect({
  id,
  label,
  scale,
  value,
  disabled,
  onChange,
}: {
  id: string;
  label: string;
  scale: Scale;
  value: string;
  disabled: boolean;
  onChange: (value: string) => void;
}) {
  return (
    <Field id={id} label={label}>
      <NativeSelect
        id={id}
        className="w-full"
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
      >
        <NativeSelectOption value="">—</NativeSelectOption>
        {scale.map((level) => (
          <NativeSelectOption key={level.level} value={String(level.level)}>
            {level.level} · {level.label}
          </NativeSelectOption>
        ))}
      </NativeSelect>
    </Field>
  );
}

/** Ligne d'AMDEC : analyse (brouillon seulement) et suivi de l'action (tant que non archivée). */
export function FmeaLineDialog({
  fmea,
  grid,
  line,
  onClose,
}: {
  fmea: Fmea;
  grid: FmeaGrid;
  line: FmeaLine | null;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const actions = useFmeaActions(fmea.id);
  const { data: codes = [] } = useFailureCodes();
  const { data: people = [] } = useEmployeeOptions(fmea.site);
  const problems = codes.filter((code) => code.level === "PROBLEM" && code.is_active !== false);
  const analysis = fmea.can_edit_analysis;
  const [form, setForm] = useState({
    function: line?.function ?? "",
    failure_code: line?.failure_code ?? "",
    failure_mode: line?.failure_mode ?? "",
    effect: line?.effect ?? "",
    cause: line?.cause ?? "",
    detection_means: line?.detection_means ?? "",
    severity: rating(line?.severity),
    occurrence: rating(line?.occurrence),
    detection: rating(line?.detection),
    recommended_action: line?.recommended_action ?? "",
    action_owner: line?.action_owner ?? "",
    action_due_on: line?.action_due_on ?? "",
    action_status: (line?.action_status ?? "TODO") as ActionStatus,
    severity_after: rating(line?.severity_after),
    occurrence_after: rating(line?.occurrence_after),
    detection_after: rating(line?.detection_after),
  });
  const [error, setError] = useState<string | null>(null);
  const set = (key: keyof typeof form, value: string) =>
    setForm((current) => ({ ...current, [key]: value }));
  const toNumber = (value: string) => (value === "" ? null : Number(value));
  const product = (...values: string[]) =>
    values.some((value) => value === "") ? null : values.reduce((a, b) => a * Number(b), 1);

  async function submit() {
    setError(null);
    const tracking: FmeaLineInput = {
      action_owner: form.action_owner || null,
      action_due_on: form.action_due_on || null,
      action_status: form.action_status,
      severity_after: toNumber(form.severity_after),
      occurrence_after: toNumber(form.occurrence_after),
      detection_after: toNumber(form.detection_after),
    };
    const body: FmeaLineInput = analysis
      ? {
          ...tracking,
          function: form.function,
          failure_code: form.failure_code || null,
          failure_mode: form.failure_mode,
          effect: form.effect,
          cause: form.cause,
          detection_means: form.detection_means,
          severity: toNumber(form.severity),
          occurrence: toNumber(form.occurrence),
          detection: toNumber(form.detection),
          recommended_action: form.recommended_action,
        }
      : tracking;
    try {
      if (line) await actions.updateLine.mutateAsync({ lineId: line.id, body });
      else await actions.addLine.mutateAsync(body);
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  const before = product(form.severity, form.occurrence, form.detection);
  const after = product(form.severity_after, form.occurrence_after, form.detection_after);

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>
            {line
              ? t("reliability.editLine", { sequence: line.sequence })
              : t("reliability.addLine")}
          </DialogTitle>
        </DialogHeader>
        {!analysis && (
          <p className="text-sm text-muted-foreground">{t("reliability.frozenHint")}</p>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          {TEXTS.map((key) => (
            <Field key={key} id={`line-${key}`} label={t(`reliability.fields.${key}`)}>
              <Textarea
                id={`line-${key}`}
                rows={2}
                value={form[key]}
                disabled={!analysis}
                onChange={(event) => set(key, event.target.value)}
              />
            </Field>
          ))}
          <Field id="line-code" label={t("reliability.fields.failure_code")}>
            <NativeSelect
              id="line-code"
              className="w-full"
              value={form.failure_code}
              disabled={!analysis}
              onChange={(event) => set("failure_code", event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {problems.map((code) => (
                <NativeSelectOption key={code.id} value={code.id}>
                  {code.code} · {code.label_fr}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
        </div>
        <div className="grid items-end gap-3 sm:grid-cols-4">
          {RATINGS.map(([key, scale]) => (
            <RatingSelect
              key={key}
              id={`line-${key}`}
              label={t(`reliability.fields.${key}`)}
              scale={grid[scale]}
              value={form[key]}
              disabled={!analysis}
              onChange={(value) => set(key, value)}
            />
          ))}
          <p className="pb-2 text-sm">
            {t("reliability.fields.criticality")} : <strong>{before ?? "—"}</strong>
          </p>
        </div>
        <Field id="line-action" label={t("reliability.fields.recommended_action")}>
          <Textarea
            id="line-action"
            rows={2}
            value={form.recommended_action}
            disabled={!analysis}
            onChange={(event) => set("recommended_action", event.target.value)}
          />
        </Field>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field id="line-owner" label={t("reliability.fields.action_owner")}>
            <NativeSelect
              id="line-owner"
              className="w-full"
              value={form.action_owner}
              onChange={(event) => set("action_owner", event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {people.map((person) => (
                <NativeSelectOption key={person.id} value={person.id}>
                  {person.full_name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="line-due" label={t("reliability.fields.action_due_on")}>
            <Input
              id="line-due"
              type="date"
              value={form.action_due_on}
              onChange={(event) => set("action_due_on", event.target.value)}
            />
          </Field>
          <Field id="line-status" label={t("reliability.fields.action_status")}>
            <NativeSelect
              id="line-status"
              className="w-full"
              value={form.action_status}
              onChange={(event) => set("action_status", event.target.value)}
            >
              {STATUSES.map((value) => (
                <NativeSelectOption key={value} value={value}>
                  {t(`reliability.actionStatuses.${value}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
        </div>
        <div className="grid items-end gap-3 sm:grid-cols-4">
          {RATINGS.map(([key, scale]) => (
            <RatingSelect
              key={key}
              id={`line-${key}-after`}
              label={t(`reliability.fields.${key}_after`)}
              scale={grid[scale]}
              value={form[`${key}_after`]}
              disabled={false}
              onChange={(value) => set(`${key}_after`, value)}
            />
          ))}
          <p className="pb-2 text-sm">
            {t("reliability.fields.criticality_after")} : <strong>{after ?? "—"}</strong>
          </p>
        </div>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button
            disabled={actions.addLine.isPending || actions.updateLine.isPending}
            onClick={() => void submit()}
          >
            {t("common.save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
