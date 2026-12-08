import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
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
import { errorMessage } from "@/features/purchasing/messages";
import { useSkills } from "@/features/skills/api";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { formatDay } from "@/lib/format";
import {
  useCreateTraining,
  useParticipants,
  useTrainingActions,
  type Participation,
  type Training,
} from "./api";

type ValidateResult = "PASSED" | "FAILED" | "ATTENDED";

const STATUS_TONE: Record<string, string> = {
  PLANNED: "bg-sky-100 text-sky-900",
  DONE: "bg-emerald-100 text-emerald-900",
  CANCELLED: "bg-muted text-muted-foreground",
};

export function TrainingStatusBadge({ status }: { status: string }) {
  const { t } = useTranslation();
  return (
    <Badge variant="outline" className={`border-transparent ${STATUS_TONE[status] ?? ""}`}>
      {t(`trainings.statuses.${status}`)}
    </Badge>
  );
}

function targetLabel(row: Training): string {
  const parts = [];
  if (row.skill_name) parts.push(`${row.skill_name} ${row.target_level}`);
  if (row.certification_type_code) parts.push(row.certification_type_code);
  return parts.join(" · ") || "—";
}

/** Tableau des formations ; clic sur l'intitulé : la fiche (participants, validation). */
export function TrainingsTable({ rows, label }: { rows: Training[]; label: string }) {
  const { t, i18n } = useTranslation();
  const [open, setOpen] = useState<Training | null>(null);
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("trainings.none")}</p>;
  }
  return (
    <>
      <table className="w-full text-sm" aria-label={label}>
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            <th className="py-2 pr-3 font-medium">{t("trainings.titleField")}</th>
            <th className="py-2 pr-3 font-medium">{t("trainings.startsOn")}</th>
            <th className="py-2 pr-3 font-medium">{t("trainings.duration")}</th>
            <th className="py-2 pr-3 font-medium">{t("trainings.target")}</th>
            <th className="py-2 pr-3 font-medium">{t("trainings.participants")}</th>
            <th className="py-2 font-medium">{t("trainings.status")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="border-b align-top">
              <td className="py-2 pr-3">
                <button
                  type="button"
                  className="text-left underline-offset-2 hover:underline"
                  onClick={() => setOpen(row)}
                >
                  {row.title}
                </button>
                {row.provider_label && (
                  <span className="block text-xs text-muted-foreground">{row.provider_label}</span>
                )}
              </td>
              <td className="py-2 pr-3">{formatDay(row.starts_on, i18n.language)}</td>
              <td className="py-2 pr-3">{Number(row.duration_hours)} h</td>
              <td className="py-2 pr-3">{targetLabel(row)}</td>
              <td className="py-2 pr-3">{row.participant_count ?? 0}</td>
              <td className="py-2">
                <TrainingStatusBadge status={row.status ?? "PLANNED"} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {open && <TrainingDialog training={open} onClose={() => setOpen(null)} />}
    </>
  );
}

/** Validation d'une participation : résultat, évaluation, commentaire (règle 20). */
function ValidationForm({
  row,
  onSave,
}: {
  row: Participation;
  onSave: (input: { result: ValidateResult; evaluation: number | null; comment: string }) => void;
}) {
  const { t } = useTranslation();
  const [result, setResult] = useState<ValidateResult>("PASSED");
  const [evaluation, setEvaluation] = useState("");
  const [comment, setComment] = useState("");
  return (
    <fieldset className="grid gap-2 rounded-md border p-3">
      <legend className="px-1 text-sm font-medium">
        {t("trainings.validateFor", { name: row.employee_name })}
      </legend>
      <div className="grid gap-2 sm:grid-cols-2">
        <Field id="training-result" label={t("trainings.result")}>
          <NativeSelect
            id="training-result"
            value={result}
            onChange={(event) => setResult(event.target.value as ValidateResult)}
          >
            {(["PASSED", "FAILED", "ATTENDED"] as const).map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`trainings.results.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field id="training-evaluation" label={t("trainings.evaluation")}>
          <NativeSelect
            id="training-evaluation"
            value={evaluation}
            onChange={(event) => setEvaluation(event.target.value)}
          >
            <NativeSelectOption value="">—</NativeSelectOption>
            {[1, 2, 3, 4, 5].map((value) => (
              <NativeSelectOption key={value} value={String(value)}>
                {value} / 5
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
      </div>
      <Field id="training-comment" label={t("trainings.comment")}>
        <Textarea
          id="training-comment"
          rows={2}
          value={comment}
          onChange={(event) => setComment(event.target.value)}
        />
      </Field>
      <p className="text-xs text-muted-foreground">{t("trainings.rule20")}</p>
      <div>
        <Button
          size="sm"
          onClick={() =>
            onSave({ result, evaluation: evaluation ? Number(evaluation) : null, comment })
          }
        >
          {t("trainings.saveValidation")}
        </Button>
      </div>
    </fieldset>
  );
}

/** Fiche d'une formation : participants, inscription, « Réalisée », validation (règle 20). */
export function TrainingDialog({ training, onClose }: { training: Training; onClose: () => void }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const status = training.status ?? "PLANNED";
  const canChange = hasPerm(me, "people.change_training", training.site);
  const canEnrol = hasPerm(me, "people.add_trainingparticipation", training.site);
  const canValidate = hasPerm(me, "people.validate_trainingparticipation", training.site);
  const actions = useTrainingActions(training.id);
  const { data: rows = [] } = useParticipants(training.id);
  const { data: people = [] } = useEmployeeOptions(canEnrol ? training.site : undefined);
  const [chosen, setChosen] = useState<string[]>([]);
  const [validating, setValidating] = useState<Participation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const enrolled = new Set(rows.map((row) => row.employee));

  async function run(action: () => Promise<unknown>, done: string, close = false) {
    setError(null);
    try {
      await action();
      toast.success(done);
      if (close) onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>{training.title}</DialogTitle>
        </DialogHeader>
        <p className="flex flex-wrap items-center gap-2 text-sm">
          <TrainingStatusBadge status={status} />
          {formatDay(training.starts_on, i18n.language)} · {Number(training.duration_hours)} h ·{" "}
          {training.site_code}
          {training.provider_label && ` · ${training.provider_label}`}
        </p>
        <p className="text-sm">
          {t("trainings.target")} : {targetLabel(training)}
        </p>
        <table className="w-full text-sm" aria-label={t("trainings.participants")}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-2 pr-3 font-medium">{t("trainings.person")}</th>
              <th className="py-2 pr-3 font-medium">{t("trainings.result")}</th>
              <th className="py-2 pr-3 font-medium">{t("trainings.applied")}</th>
              <th className="py-2" />
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="border-b align-top" aria-label={row.employee_name}>
                <td className="py-2 pr-3">{row.employee_name}</td>
                <td className="py-2 pr-3">
                  {t(`trainings.results.${row.result ?? "PENDING"}`)}
                  {row.evaluation ? ` · ${row.evaluation}/5` : ""}
                </td>
                <td className="py-2 pr-3 text-muted-foreground">{row.applied || "—"}</td>
                <td className="py-2 text-right">
                  {canValidate && status === "DONE" && !row.validated_at && (
                    <Button size="sm" variant="outline" onClick={() => setValidating(row)}>
                      {t("trainings.validate")}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 && (
          <p className="text-sm text-muted-foreground">{t("trainings.noParticipants")}</p>
        )}
        {validating && (
          <ValidationForm
            key={validating.id}
            row={validating}
            onSave={(input) =>
              void run(async () => {
                await actions.validate.mutateAsync({ pid: validating.id, ...input });
                setValidating(null);
              }, t("trainings.validated"))
            }
          />
        )}
        {canEnrol && status !== "CANCELLED" && (
          <fieldset className="grid gap-2 rounded-md border p-3">
            <legend className="px-1 text-sm font-medium">{t("trainings.enrol")}</legend>
            <div className="grid max-h-40 gap-1 overflow-y-auto sm:grid-cols-2">
              {people
                .filter((person) => !enrolled.has(person.id))
                .map((person) => (
                  <label key={person.id} className="flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={chosen.includes(person.id)}
                      onChange={(event) =>
                        setChosen((current) =>
                          event.target.checked
                            ? [...current, person.id]
                            : current.filter((id) => id !== person.id),
                        )
                      }
                    />
                    {person.full_name}
                  </label>
                ))}
            </div>
            <div>
              <Button
                size="sm"
                variant="outline"
                disabled={chosen.length === 0}
                onClick={() =>
                  void run(async () => {
                    await actions.enrol.mutateAsync(chosen);
                    setChosen([]);
                  }, t("trainings.enrolled"))
                }
              >
                {t("trainings.enrolButton", { count: chosen.length })}
              </Button>
            </div>
          </fieldset>
        )}
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            {t("common.close")}
          </Button>
          {canChange && status === "PLANNED" && (
            <>
              <Button
                variant="outline"
                onClick={() =>
                  void run(() => actions.cancel.mutateAsync(), t("trainings.cancelled"), true)
                }
              >
                {t("trainings.cancel")}
              </Button>
              <Button
                onClick={() => void run(() => actions.complete.mutateAsync(), t("trainings.done"))}
              >
                {t("trainings.complete")}
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Nouvelle formation : intitulé, organisme, date, durée, coût, compétence et niveau visés. */
export function NewTrainingDialog({
  site,
  year,
  onClose,
}: {
  site: string;
  year: number;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const create = useCreateTraining();
  const { data: skills = [] } = useSkills();
  const [form, setForm] = useState({
    title: "",
    starts_on: `${year}-01-15`,
    duration_hours: "7",
    cost: "0",
    provider_name: "",
    skill: "",
    target_level: "",
  });
  const [error, setError] = useState<string | null>(null);
  const set = (field: keyof typeof form) => (value: string) =>
    setForm((current) => ({ ...current, [field]: value }));

  async function submit() {
    setError(null);
    try {
      await create.mutateAsync({
        site,
        title: form.title,
        plan_year: year,
        starts_on: form.starts_on,
        duration_hours: form.duration_hours,
        cost: form.cost,
        provider_name: form.provider_name,
        skill: form.skill || null,
        target_level: form.target_level ? Number(form.target_level) : null,
      });
      toast.success(t("trainings.created"));
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  const text = (field: keyof typeof form, label: string, type = "text") => (
    <Field id={`new-training-${field}`} label={label}>
      <Input
        id={`new-training-${field}`}
        type={type}
        value={form[field]}
        onChange={(event) => set(field)(event.target.value)}
      />
    </Field>
  );

  return (
    <Dialog open onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{t("trainings.new")}</DialogTitle>
        </DialogHeader>
        <div className="grid gap-3 sm:grid-cols-2">
          {text("title", t("trainings.titleField"))}
          {text("provider_name", t("trainings.provider"))}
          {text("starts_on", t("trainings.startsOn"), "date")}
          {text("duration_hours", t("trainings.durationHours"))}
          {text("cost", t("trainings.cost"))}
          <Field id="new-training-skill" label={t("trainings.skill")}>
            <NativeSelect
              id="new-training-skill"
              value={form.skill}
              onChange={(event) => set("skill")(event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {skills.map((skill) => (
                <NativeSelectOption key={skill.id} value={skill.id}>
                  {skill.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          {form.skill && (
            <Field id="new-training-level" label={t("trainings.targetLevel")}>
              <NativeSelect
                id="new-training-level"
                value={form.target_level}
                onChange={(event) => set("target_level")(event.target.value)}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {[1, 2, 3, 4].map((level) => (
                  <NativeSelectOption key={level} value={String(level)}>
                    {level}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
          )}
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
          <Button onClick={() => void submit()} disabled={!form.title.trim()}>
            {t("trainings.create")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
