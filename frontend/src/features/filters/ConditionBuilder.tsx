import { Trash2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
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
import {
  countRules,
  isGroup,
  MAX_DEPTH,
  MAX_RULES,
  type ConditionTree,
  type FieldDef,
  type FieldSource,
  type Group,
  type Node,
  type Rule,
} from "./types";
import { isComplete } from "./complete";
import { ValueEditor, type Labels } from "./ValueEditor";

export type SaveMeta = { name: string; pinned: boolean; shared: boolean; isDefault: boolean };

function blankValue(field: FieldDef | undefined, operator: string): unknown {
  if (!field) return undefined;
  if (["ref", "tree", "choice"].includes(field.type) || operator === "between") return [];
  return "";
}

function allComplete(node: Node, fields: Map<string, FieldDef>): boolean {
  if (isGroup(node)) return node.rules.every((child) => allComplete(child, fields));
  return isComplete(fields.get(node.field), node.operator, node.value);
}

function depthOf(node: Node): number {
  return isGroup(node) ? 1 + Math.max(0, ...node.rules.map(depthOf)) : 0;
}

function RuleRow({
  rule,
  fields,
  source,
  labels,
  onChange,
}: {
  rule: Rule;
  fields: FieldDef[];
  source: FieldSource;
  labels: Labels;
  onChange: (rule: Rule) => void;
}) {
  const { t } = useTranslation();
  const field = fields.find((row) => row.key === rule.field);
  const groups = [...new Set(fields.map((row) => row.group))];
  return (
    <div className="grid min-w-0 flex-1 gap-2 sm:grid-cols-[12rem_11rem_minmax(0,1fr)] sm:items-start">
      <NativeSelect
        aria-label={t("filters.builder.field")}
        value={rule.field}
        onChange={(event) => {
          const next = fields.find((row) => row.key === event.target.value);
          const operator = next?.operators[0] ?? "";
          onChange({ field: event.target.value, operator, value: blankValue(next, operator) });
        }}
      >
        <NativeSelectOption value="">{t("filters.builder.chooseField")}</NativeSelectOption>
        {groups.map((group) => (
          <optgroup key={group} label={group}>
            {fields
              .filter((row) => row.group === group)
              .map((row) => (
                <NativeSelectOption key={row.key} value={row.key}>
                  {row.label}
                </NativeSelectOption>
              ))}
          </optgroup>
        ))}
      </NativeSelect>
      <NativeSelect
        aria-label={t("filters.builder.operator")}
        value={rule.operator}
        disabled={!field}
        onChange={(event) =>
          onChange({
            ...rule,
            operator: event.target.value,
            value: blankValue(field, event.target.value),
          })
        }
      >
        {(field?.operators ?? []).map((operator) => (
          <NativeSelectOption key={operator} value={operator}>
            {t(`filters.operators.${operator}`)}
          </NativeSelectOption>
        ))}
      </NativeSelect>
      {field ? (
        <ValueEditor
          field={field}
          operator={rule.operator}
          value={rule.value}
          onChange={(value) => onChange({ ...rule, value })}
          source={source}
          labels={labels}
        />
      ) : (
        <span />
      )}
    </div>
  );
}

function GroupEditor({
  group,
  depth,
  fields,
  source,
  labels,
  onChange,
  canAdd,
}: {
  group: Group;
  depth: number;
  fields: FieldDef[];
  source: FieldSource;
  labels: Labels;
  onChange: (group: Group) => void;
  canAdd: boolean;
}) {
  const { t } = useTranslation();
  const set = (index: number, node: Node) =>
    onChange({ ...group, rules: group.rules.map((child, at) => (at === index ? node : child)) });
  const remove = (index: number) =>
    onChange({ ...group, rules: group.rules.filter((_child, at) => at !== index) });
  const logic = (index: number) => {
    if (index === 0)
      return <span className="font-semibold text-primary">{t("filters.builder.where")}</span>;
    if (index === 1)
      return (
        <NativeSelect
          aria-label={t("filters.builder.and") + " / " + t("filters.builder.or")}
          className="h-8 w-16 px-1 font-semibold text-primary"
          value={group.op}
          onChange={(event) => onChange({ ...group, op: event.target.value as Group["op"] })}
        >
          <NativeSelectOption value="and">{t("filters.builder.and")}</NativeSelectOption>
          <NativeSelectOption value="or">{t("filters.builder.or")}</NativeSelectOption>
        </NativeSelect>
      );
    return (
      <span className="font-semibold text-primary">
        {group.op === "and" ? t("filters.builder.and") : t("filters.builder.or")}
      </span>
    );
  };

  return (
    <div className="grid gap-2">
      {group.rules.map((node, index) => (
        <div key={index} className="flex items-start gap-2">
          <div className="w-16 shrink-0 pt-1.5 text-center text-sm">{logic(index)}</div>
          {isGroup(node) ? (
            <div className="grid min-w-0 flex-1 gap-2 rounded-md border-l-4 border-primary/40 bg-background p-2">
              <p className="text-xs text-muted-foreground">
                {node.op === "or" ? t("filters.builder.groupAny") : t("filters.builder.groupAll")}
              </p>
              <GroupEditor
                group={node}
                depth={depth + 1}
                fields={fields}
                source={source}
                labels={labels}
                onChange={(child) => set(index, child)}
                canAdd={canAdd}
              />
            </div>
          ) : (
            <RuleRow
              rule={node}
              fields={fields}
              source={source}
              labels={labels}
              onChange={(rule) => set(index, rule)}
            />
          )}
          <Button
            type="button"
            size="icon"
            variant="ghost"
            className="size-8 shrink-0"
            aria-label={
              isGroup(node) ? t("filters.builder.removeGroup") : t("filters.builder.removeRule")
            }
            onClick={() => remove(index)}
          >
            <Trash2 className="size-4" aria-hidden />
          </Button>
        </div>
      ))}
      <div className="flex gap-3 pl-[4.5rem] text-sm">
        <button
          type="button"
          className="font-medium text-primary disabled:opacity-40"
          disabled={!canAdd}
          onClick={() =>
            onChange({
              ...group,
              rules: [...group.rules, { field: "", operator: "", value: undefined }],
            })
          }
        >
          {t("filters.builder.addRule")}
        </button>
        {depth < MAX_DEPTH && (
          <button
            type="button"
            className="font-medium text-primary disabled:opacity-40"
            disabled={!canAdd}
            onClick={() =>
              onChange({
                ...group,
                rules: [
                  ...group.rules,
                  { op: "or", rules: [{ field: "", operator: "", value: undefined }] },
                ],
              })
            }
          >
            {t("filters.builder.addGroup")}
          </button>
        )}
      </div>
    </div>
  );
}

/** Constructeur du filtre sur mesure (maquette `planning-filters-v2`) : conditions champ /
 * condition / valeur, ET / OU, groupes, aperçu en direct, enregistrement facultatif. */
export function ConditionBuilder({
  source,
  tree,
  labels,
  onApply,
  onSave,
  preview,
  onOpenChange,
  initialName = "",
}: {
  source: FieldSource;
  tree: ConditionTree;
  labels: Labels;
  onApply: (tree: ConditionTree) => void;
  onSave?: (tree: ConditionTree, meta: SaveMeta) => Promise<void>;
  preview?: (tree: ConditionTree) => Promise<number> | number;
  onOpenChange: (open: boolean) => void;
  initialName?: string;
}) {
  const { t } = useTranslation();
  const [draft, setDraft] = useState<Group>(() =>
    tree.rules.length
      ? tree
      : { op: "and", rules: [{ field: "", operator: "", value: undefined }] },
  );
  const [meta, setMeta] = useState<SaveMeta>({
    name: initialName,
    pinned: true,
    shared: false,
    isDefault: false,
  });
  // Aperçu : le nombre est rattaché au brouillon qu'il compte (périmé dès qu'on modifie).
  const [count, setCount] = useState<{ draft: Group; value: number } | null>(null);
  const [saving, setSaving] = useState(false);
  const byKey = useMemo(() => new Map(source.fields.map((row) => [row.key, row])), [source]);
  const complete = allComplete(draft, byKey);
  const total = countRules(draft);
  const withinLimits = total <= MAX_RULES && depthOf(draft) <= MAX_DEPTH;

  useEffect(() => {
    if (!preview || !complete) return;
    let alive = true;
    const timer = window.setTimeout(() => {
      void Promise.resolve(preview(draft)).then((value) => alive && setCount({ draft, value }));
    }, 300);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [draft, complete, preview]);

  async function save() {
    if (!onSave) return;
    setSaving(true);
    try {
      await onSave(draft, { ...meta, name: meta.name.trim() });
      onApply(draft);
      onOpenChange(false);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>{t("filters.builder.title")}</DialogTitle>
        </DialogHeader>
        <p className="text-sm text-muted-foreground">{t("filters.builder.intro")}</p>
        <div className="rounded-lg border border-primary/20 bg-primary/5 p-3">
          <GroupEditor
            group={draft}
            depth={1}
            fields={source.fields}
            source={source}
            labels={labels}
            onChange={setDraft}
            canAdd={total < MAX_RULES}
          />
        </div>
        {!complete && (
          <p className="text-sm text-muted-foreground">{t("filters.builder.incomplete")}</p>
        )}
        {!withinLimits && <p className="text-sm text-destructive">{t("filters.builder.limit")}</p>}
        {preview && complete && (
          <p className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm dark:border-emerald-900 dark:bg-emerald-950/40">
            {count === null || count.draft !== draft
              ? t("filters.builder.previewing")
              : t("filters.builder.preview", {
                  value: t("filters.results", { count: count.value }),
                })}
          </p>
        )}
        {onSave && (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t pt-3 text-sm">
            <label className="flex items-center gap-2">
              {t("filters.builder.name")}
              <Input
                className="h-8 w-56"
                value={meta.name}
                onChange={(event) => setMeta({ ...meta, name: event.target.value })}
              />
            </label>
            {(
              [
                ["pinned", "pin"],
                ["shared", "share"],
                ["isDefault", "default"],
              ] as const
            ).map(([key, label]) => (
              <label key={key} className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={meta[key]}
                  onChange={(event) => setMeta({ ...meta, [key]: event.target.checked })}
                />
                {t(`filters.builder.${label}`)}
              </label>
            ))}
          </div>
        )}
        <DialogFooter className="gap-2">
          <Button
            type="button"
            variant="outline"
            onClick={() => setDraft({ op: "and", rules: [] })}
          >
            {t("filters.builder.clear")}
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={!complete || !withinLimits}
            onClick={() => {
              onApply(draft);
              onOpenChange(false);
            }}
          >
            {t("filters.builder.apply")}
          </Button>
          {onSave && (
            <Button
              type="button"
              disabled={!complete || !withinLimits || !meta.name.trim() || saving}
              onClick={() => void save()}
            >
              {t("filters.builder.save")}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
