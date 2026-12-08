import { Star, Trash2, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  useCreateView,
  useDeleteView,
  useSavedViews,
  type SavedView,
  type SavedViewResource,
} from "@/features/saved-views/api";
import { isApiError } from "@/lib/api/errors";
import { ConditionBuilder, type SaveMeta } from "./ConditionBuilder";
import { FieldChip } from "./FieldChip";
import { SmartSearch } from "./SmartSearch";
import {
  countRules,
  EMPTY_TREE,
  hasRules,
  inValues,
  isGroup,
  NO_VALUE,
  sameTree,
  withInRule,
  type ConditionTree,
  type FieldSource,
  type Option,
  type Rule,
} from "./types";
import type { Labels } from "./ValueEditor";

export type Preset = { id: string; label: string; tree: ConditionTree };

type Legacy = (filters: Record<string, unknown>) => ConditionTree | null;

/** Arbre d'une vue ; une vue d'avant le bloc 5 (critères à plat, sans `where`) est convertie
 * par la page (`legacy`). */
function treeOf(view: SavedView, legacy?: Legacy): ConditionTree | null {
  const filters = (view.filters as Record<string, unknown> | null) ?? {};
  const where = filters.where;
  if (where && typeof where === "object" && "rules" in where) return where as ConditionTree;
  const converted = legacy?.(filters);
  return converted && hasRules(converted) ? converted : null;
}

/** Libellés des valeurs citées (« champ:id »), gardés le temps de la page. */
function useLabels(source: FieldSource | null, tree: ConditionTree, deleted: string): Labels {
  const store = useRef(new Map<string, string>());
  const [, setVersion] = useState(0);
  const labels = useMemo<Labels>(
    () => ({
      get: (field, id) => store.current.get(`${field}:${id}`),
      remember: (field, options: Option[]) => {
        let added = false;
        for (const option of options) {
          const key = `${field}:${option.id}`;
          if (store.current.get(key) !== option.label) {
            store.current.set(key, option.label);
            added = true;
          }
        }
        if (added) setVersion((value) => value + 1);
      },
    }),
    [],
  );
  useEffect(() => {
    if (!source?.resolveLabels) return;
    const missing = new Map<string, string[]>();
    const visit = (node: ConditionTree | Rule) => {
      if (isGroup(node)) return node.rules.forEach((child) => visit(child as Rule));
      const field = source.fields.find((row) => row.key === node.field);
      if (!field || !["ref", "tree"].includes(field.type) || !Array.isArray(node.value)) return;
      const unknown = (node.value as string[]).filter((id) => !labels.get(node.field, id));
      if (unknown.length) missing.set(node.field, [...(missing.get(node.field) ?? []), ...unknown]);
    };
    visit(tree);
    for (const [field, ids] of missing)
      void source.resolveLabels(field, ids).then((rows) => {
        // Une valeur citée par une vue enregistrée puis supprimée : « (supprimé) ».
        const found = new Set(rows.map((row) => row.id));
        const gone = ids.filter((id) => !found.has(id)).map((id) => ({ id, label: deleted }));
        labels.remember(field, [...rows, ...gone]);
      });
  }, [source, tree, labels, deleted]);
  return labels;
}

/** Barre de filtres commune (bloc 6.3, E62) : filtres rapides, « Mes filtres » épinglés,
 * recherche intelligente, pastilles par champ, filtre personnalisé, résumé des règles, vues
 * enregistrées, nombre de résultats. L'arbre est contrôlé par la page (`tree` / `onChange`). */
export function FilterBar({
  resource,
  source,
  tree,
  onChange,
  presets = [],
  quickFields = [],
  counts,
  count,
  preview,
  onText,
  display,
  applyDefault = true,
  legacy,
  toggles,
}: {
  resource: SavedViewResource;
  source: FieldSource | null;
  tree: ConditionTree;
  onChange: (tree: ConditionTree) => void;
  presets?: Preset[];
  quickFields?: string[];
  counts?: (field: string) => Map<string, number>;
  count?: ReactNode;
  preview?: (tree: ConditionTree) => Promise<number> | number;
  onText?: (text: string) => void;
  display?: { mode: "hide" | "dim"; onMode: (mode: "hide" | "dim") => void };
  applyDefault?: boolean;
  /** Conversion des vues enregistrées avant le bloc 5 (critères à plat) en arbre. */
  legacy?: Legacy;
  /** Bascules de la page (« Ouverts », « En stock »…), dans la ligne de recherche. */
  toggles?: ReactNode;
}) {
  const { t } = useTranslation();
  const labels = useLabels(source, tree, t("filters.deleted"));
  const { data: views = [] } = useSavedViews(resource);
  const create = useCreateView(resource);
  const remove = useDeleteView(resource);
  const [building, setBuilding] = useState(false);
  const defaultApplied = useRef(false);

  useEffect(() => {
    // La vue par défaut s'applique une fois, si la page s'ouvre sans filtre.
    if (defaultApplied.current || !applyDefault) return;
    const fallback = views.find((view) => view.is_default && view.is_owner);
    if (!fallback) return;
    defaultApplied.current = true;
    const where = treeOf(fallback, legacy);
    if (where && !hasRules(tree)) onChange(where);
  }, [views, applyDefault, tree, onChange, legacy]);

  const fieldOf = useCallback(
    (key: string) => source?.fields.find((row) => row.key === key),
    [source],
  );
  const pinned = views.filter((view) => view.is_pinned && treeOf(view, legacy));

  async function save(next: ConditionTree, meta: SaveMeta) {
    try {
      await create.mutateAsync({
        name: meta.name,
        filters: { where: next },
        is_pinned: meta.pinned,
        is_shared: meta.shared,
        is_default: meta.isDefault,
      });
      toast.success(t("filters.viewSaved"));
    } catch (error) {
      const message = isApiError(error)
        ? String(Object.values(error.errors ?? {}).flat()[0] ?? error.detail)
        : t("common.unexpectedError");
      toast.error(message);
      throw error;
    }
  }

  function describe(rule: Rule): string {
    const field = fieldOf(rule.field);
    const name = field?.label ?? rule.field;
    const values = Array.isArray(rule.value)
      ? (rule.value as string[])
          .map(
            (id) =>
              field?.choices?.find((choice) => choice.value === id)?.label ??
              labels.get(rule.field, id) ??
              id,
          )
          .join(", ")
      : String(rule.value ?? "");
    if (NO_VALUE.has(rule.operator))
      return t("filters.summary.bool", {
        field: name,
        value: t(`filters.operators.${rule.operator}`),
      });
    if (rule.operator === "in" || rule.operator === "in_tree")
      return t("filters.summary.values", { field: name, values });
    return t("filters.summary.operator", {
      field: name,
      operator: t(`filters.operators.${rule.operator}`),
      values,
    });
  }

  const chips = tree.rules;
  return (
    <section
      className="grid gap-2 rounded-lg border bg-card p-3"
      aria-label={t("filters.builder.title")}
    >
      {(presets.length > 0 || pinned.length > 0) && (
        <div className="flex flex-wrap items-center gap-1.5 text-sm">
          {presets.length > 0 && (
            <span className="text-muted-foreground">{t("filters.quick")}</span>
          )}
          {presets.map((preset) => {
            const active = sameTree(preset.tree, tree);
            return (
              <button
                key={preset.id}
                type="button"
                aria-pressed={active}
                className={`rounded-full border px-3 py-1 whitespace-nowrap ${
                  active
                    ? "border-foreground bg-foreground text-background"
                    : "border-dashed hover:bg-muted"
                }`}
                onClick={() => onChange(active ? EMPTY_TREE : preset.tree)}
              >
                {preset.label}
              </button>
            );
          })}
          {pinned.length > 0 && (
            <span className="ml-1 text-muted-foreground">{t("filters.mine")}</span>
          )}
          {pinned.map((view) => {
            const where = treeOf(view, legacy) as ConditionTree;
            const active = sameTree(where, tree);
            return (
              <button
                key={view.id}
                type="button"
                aria-pressed={active}
                className={`rounded-full border px-3 py-1 whitespace-nowrap ${
                  active
                    ? "border-emerald-600 bg-emerald-600 text-white"
                    : "border-emerald-300 bg-emerald-50 text-emerald-800 hover:bg-emerald-100 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200"
                }`}
                onClick={() => onChange(active ? EMPTY_TREE : where)}
              >
                ★ {view.name}
              </button>
            );
          })}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-1.5">
        <SmartSearch
          suggest={source?.suggest}
          onText={onText}
          onPick={(suggestion) => {
            labels.remember(suggestion.field, [{ id: suggestion.value, label: suggestion.label }]);
            const field = fieldOf(suggestion.field);
            const operator = field?.type === "tree" ? "in_tree" : "in";
            const current = inValues(tree, suggestion.field, operator);
            if (current.includes(suggestion.value)) return;
            onChange(withInRule(tree, suggestion.field, [...current, suggestion.value], operator));
          }}
        />
        {source &&
          quickFields.map((key) => {
            const field = fieldOf(key);
            if (!field) return null;
            const operator = field.type === "tree" ? "in_tree" : "in";
            return (
              <FieldChip
                key={key}
                field={field}
                source={source}
                labels={labels}
                value={inValues(tree, key, operator)}
                counts={counts?.(key)}
                onConfirm={(values) => onChange(withInRule(tree, key, values, operator))}
              />
            );
          })}
        {toggles}
        <button
          type="button"
          disabled={!source}
          className="rounded-full border border-dashed border-primary/60 px-3 py-1 text-sm font-semibold whitespace-nowrap text-primary hover:bg-primary/5 disabled:opacity-40"
          onClick={() => setBuilding(true)}
        >
          {t("filters.custom")}
        </button>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              className="inline-flex items-center gap-1 rounded-full border px-3 py-1 text-sm whitespace-nowrap hover:bg-muted"
            >
              <Star className="size-3.5" aria-hidden />
              {t("filters.views")}
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-72">
            {views.length === 0 && (
              <p className="px-2 py-1.5 text-sm text-muted-foreground">{t("filters.noViews")}</p>
            )}
            {views.map((view) => {
              const where = treeOf(view, legacy);
              return (
                <DropdownMenuItem
                  key={view.id}
                  disabled={!where}
                  onSelect={() => where && onChange(where)}
                  className="justify-between"
                >
                  <span>
                    {view.is_pinned ? "★ " : ""}
                    {view.name}
                    {!view.is_owner && (
                      <span className="text-muted-foreground"> ({view.owner.full_name})</span>
                    )}
                  </span>
                  {view.is_owner && (
                    <button
                      type="button"
                      aria-label={t("filters.deleteView", { name: view.name })}
                      onClick={(event) => {
                        event.stopPropagation();
                        event.preventDefault();
                        void remove
                          .mutateAsync(view.id)
                          .then(() => toast.success(t("filters.viewDeleted")));
                      }}
                    >
                      <Trash2 className="size-3.5" aria-hidden />
                    </button>
                  )}
                </DropdownMenuItem>
              );
            })}
            <DropdownMenuSeparator />
            <DropdownMenuItem onSelect={() => setBuilding(true)}>
              {t("filters.saveCurrent")}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
      {(chips.length > 0 || count !== undefined || display) && (
        <div className="flex flex-wrap items-center gap-1.5 text-sm">
          {chips.map((node, index) => {
            const label = isGroup(node)
              ? t("filters.customChip", { count: countRules(node) })
              : describe(node);
            return (
              <span
                key={index}
                className="inline-flex items-center gap-1 rounded-md bg-primary/10 px-2 py-0.5 font-medium text-primary"
              >
                {isGroup(node) ? (
                  <button type="button" onClick={() => setBuilding(true)}>
                    {label}
                  </button>
                ) : (
                  label
                )}
                <button
                  type="button"
                  aria-label={t("filters.remove", { label })}
                  onClick={() =>
                    onChange({ ...tree, rules: tree.rules.filter((_node, at) => at !== index) })
                  }
                >
                  <X className="size-3.5" aria-hidden />
                </button>
              </span>
            );
          })}
          {chips.length > 0 && (
            <button
              type="button"
              className="text-muted-foreground underline underline-offset-4"
              onClick={() => onChange(EMPTY_TREE)}
            >
              {t("filters.clearAll")}
            </button>
          )}
          <span className="ml-auto flex flex-wrap items-center gap-3">
            {display && (
              <span className="flex items-center gap-1.5 text-muted-foreground">
                {t("filters.hidden")}
                <span className="inline-flex overflow-hidden rounded-md border">
                  {(["hide", "dim"] as const).map((mode) => (
                    <button
                      key={mode}
                      type="button"
                      aria-pressed={display.mode === mode}
                      className={`px-2 py-0.5 ${
                        display.mode === mode ? "bg-foreground text-background" : ""
                      }`}
                      onClick={() => display.onMode(mode)}
                    >
                      {t(`filters.${mode}`)}
                    </button>
                  ))}
                </span>
              </span>
            )}
            {count !== undefined && (
              <span role="status" className="font-medium">
                {count}
              </span>
            )}
          </span>
        </div>
      )}
      {building && source && (
        <ConditionBuilder
          source={source}
          tree={tree}
          labels={labels}
          onApply={onChange}
          onSave={save}
          preview={preview}
          onOpenChange={setBuilding}
        />
      )}
    </section>
  );
}
