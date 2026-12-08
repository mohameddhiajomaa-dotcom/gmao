import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { SignaturePad } from "@/features/work-orders/SignaturePad";
import { useTerrain } from "./offline/context";
import type { ViewWorkOrder } from "./offline/overlay";
import { dateTime } from "./format";
import type { Entry } from "./types";

type Closure = ViewWorkOrder["closure"];
const FIELDS = [
  "failure_class",
  "failure_problem",
  "failure_cause",
  "failure_remedy",
  "failure_to_classify",
  "failure_observed",
  "completion_report",
] as const;
type Field = (typeof FIELDS)[number];
type Draft = Pick<Closure, Field>;

function draftOf(closure: Closure): Draft {
  return Object.fromEntries(FIELDS.map((field) => [field, closure[field]])) as Draft;
}

function Codes({
  wo,
  draft,
  set,
  disabled,
}: {
  wo: ViewWorkOrder;
  draft: Draft;
  set: (patch: Partial<Draft>) => void;
  disabled: boolean;
}) {
  const { t } = useTranslation();
  const { view } = useTerrain();
  const codes = view?.failureCodes ?? [];
  const assetClass = wo.asset?.asset_class_id;
  const classes = codes.filter(
    (code) =>
      code.level === "CLASS" &&
      (!assetClass ||
        code.asset_class_ids.length === 0 ||
        code.asset_class_ids.includes(assetClass)),
  );
  const children = (parent: string | null) =>
    codes.filter((code) => parent && code.parent_id === parent);
  const levels = [
    {
      field: "failure_class",
      label: "class",
      options: classes,
      reset: ["failure_problem", "failure_cause", "failure_remedy"],
    },
    {
      field: "failure_problem",
      label: "problem",
      options: children(draft.failure_class),
      reset: ["failure_cause", "failure_remedy"],
    },
    {
      field: "failure_cause",
      label: "cause",
      options: children(draft.failure_problem),
      reset: ["failure_remedy"],
    },
    { field: "failure_remedy", label: "remedy", options: children(draft.failure_cause), reset: [] },
  ] as const;
  return (
    <div className="grid gap-2">
      {levels.map(({ field, label, options, reset }) =>
        draft.failure_to_classify && field !== "failure_class" ? null : (
          <div key={field} className="grid gap-1">
            <Label htmlFor={`closure-${field}`}>{t(`terrain.closure.${label}`)}</Label>
            <NativeSelect
              id={`closure-${field}`}
              value={draft[field] ?? ""}
              disabled={disabled || (field !== "failure_class" && options.length === 0)}
              onChange={(event) =>
                set({
                  [field]: event.target.value || null,
                  ...Object.fromEntries(reset.map((name) => [name, null])),
                })
              }
            >
              <NativeSelectOption value="">{t("terrain.closure.choose")}</NativeSelectOption>
              {options.map((code) => (
                <NativeSelectOption key={code.id} value={code.id}>
                  {code.code} — {code.label}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </div>
        ),
      )}
      <label className="flex items-center gap-2 text-sm">
        <Checkbox
          checked={draft.failure_to_classify}
          disabled={disabled}
          onCheckedChange={(value) =>
            set({
              failure_to_classify: value === true,
              ...(value === true
                ? { failure_problem: null, failure_cause: null, failure_remedy: null }
                : {}),
            })
          }
        />
        {t("terrain.closure.toClassify")}
      </label>
    </div>
  );
}

function Signature({ wo, entry }: { wo: ViewWorkOrder; entry: Entry }) {
  const { t, i18n } = useTranslation();
  const { user } = useTerrain();
  const [name, setName] = useState(user.full_name);
  const [image, setImage] = useState<string | null>(null);
  if (wo.closure.signed_at) {
    return (
      <p className="text-sm text-emerald-700">
        {t("terrain.closure.signedBy", {
          name: wo.closure.signed_by_name,
          when: dateTime(wo.closure.signed_at, i18n.language),
        })}
      </p>
    );
  }
  if (wo.base_state !== "COMPLETED") {
    return (
      <p className="text-xs text-muted-foreground">{t("terrain.closure.signAfterComplete")}</p>
    );
  }
  return (
    <div className="grid gap-2">
      <div className="grid gap-1">
        <Label htmlFor="terrain-signer">{t("terrain.closure.signer")}</Label>
        <Input id="terrain-signer" value={name} onChange={(event) => setName(event.target.value)} />
      </div>
      <SignaturePad onChange={setImage} />
      <Button
        disabled={!image || !name.trim()}
        onClick={() => entry("closure.sign", { name: name.trim(), image })}
      >
        {t("terrain.closure.sign")}
      </Button>
    </div>
  );
}

/** Clôture : codes de défaillance (correctif), défaillance constatée, rapport, puis signature. */
export function ClosureSection({ wo, entry }: { wo: ViewWorkOrder; entry: Entry }) {
  const { t } = useTranslation();
  const known = draftOf(wo.closure);
  const [draft, setDraft] = useState<Draft>(known);
  const set = (patch: Partial<Draft>) => setDraft((current) => ({ ...current, ...patch }));
  const changed = FIELDS.filter((field) => (draft[field] ?? "") !== (known[field] ?? ""));
  const editable =
    (wo.base_state === "IN_PROGRESS" || wo.base_state === "COMPLETED") && wo.can_execute;

  function save() {
    entry("closure.save", {
      fields: Object.fromEntries(changed.map((field) => [field, draft[field]])),
      original: Object.fromEntries(changed.map((field) => [field, known[field]])),
    });
    toast.success(t("terrain.closure.saved"));
  }

  return (
    <section aria-label={t("terrain.closure.title")} className="grid gap-3">
      <h2 className="font-semibold">{t("terrain.closure.title")}</h2>
      {wo.is_corrective && <Codes wo={wo} draft={draft} set={set} disabled={!editable} />}
      <div className="grid gap-1">
        <Label htmlFor="closure-observed">{t("terrain.closure.observed")}</Label>
        <Textarea
          id="closure-observed"
          value={draft.failure_observed}
          disabled={!editable}
          onChange={(event) => set({ failure_observed: event.target.value })}
        />
      </div>
      <div className="grid gap-1">
        <Label htmlFor="closure-report">{t("terrain.closure.report")}</Label>
        <Textarea
          id="closure-report"
          value={draft.completion_report}
          disabled={!editable}
          onChange={(event) => set({ completion_report: event.target.value })}
        />
      </div>
      <Button variant="secondary" disabled={!editable || changed.length === 0} onClick={save}>
        {t("terrain.closure.save")}
      </Button>
      <h3 className="text-sm font-medium">{t("terrain.closure.signTitle")}</h3>
      <Signature wo={wo} entry={entry} />
    </section>
  );
}
