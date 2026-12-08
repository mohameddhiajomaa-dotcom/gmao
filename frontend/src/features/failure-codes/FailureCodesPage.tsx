import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { PageHeader } from "@/components/page/PageHeader";
import { RowActions } from "@/components/page/RowActions";
import { SearchTree } from "@/components/tree/SearchTree";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ToggleChip } from "@/features/filters/ToggleChip";
import { isApiError } from "@/lib/api/errors";
import { useOrgPermission } from "@/lib/auth/permissions";
import { cn } from "@/lib/utils";
import { Textarea } from "@/components/ui/textarea";
import { useFailureCodes, useMachineFamilies, useSaveFailureCode, type FailureCode } from "./api";

/** Ordre de l'arbre : chaque code suivi de ses descendants. */
function ordered(codes: FailureCode[]): FailureCode[] {
  const byParent = new Map<string | null, FailureCode[]>();
  for (const code of codes) {
    const key = code.parent ?? null;
    byParent.set(key, [...(byParent.get(key) ?? []), code]);
  }
  const rows: FailureCode[] = [];
  const walk = (parent: string | null) => {
    for (const code of (byParent.get(parent) ?? []).sort((a, b) => a.code.localeCompare(b.code))) {
      rows.push(code);
      walk(code.id);
    }
  };
  walk(null);
  return rows;
}

type Editing = { parent: FailureCode | null; code?: FailureCode } | null;

const LEVEL_STYLE: Record<string, string> = {
  CLASS: "bg-slate-800 text-white dark:bg-slate-200 dark:text-slate-900",
  PROBLEM: "bg-blue-100 text-blue-900 dark:bg-blue-950 dark:text-blue-200",
  CAUSE: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-200",
  REMEDY: "bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200",
};

/** Codes de défaillance (classe › problème › cause › remède). Bloc 5.3 (E66) : arbre repliable,
 * recherche sur le code, le libellé et les synonymes, pastilles de niveau, inactifs masqués,
 * actions dans « ⋯ ». */
export function FailureCodesPage() {
  const { t } = useTranslation();
  const { data: codes = [], isPending } = useFailureCodes();
  const save = useSaveFailureCode();
  const canEdit = useOrgPermission("work.change_failurecode");
  const canAdd = useOrgPermission("work.add_failurecode");
  const [editing, setEditing] = useState<Editing>(null);
  const [showInactive, setShowInactive] = useState(false);

  async function toggle(code: FailureCode) {
    try {
      await save.mutateAsync({ id: code.id, body: { is_active: !code.is_active } });
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  const shown = ordered(codes).filter((code) => showInactive || code.is_active);
  const counts = new Map<string, number>();
  for (const code of shown)
    if (code.parent) counts.set(code.parent, (counts.get(code.parent) ?? 0) + 1);
  const inactive = codes.filter((code) => !code.is_active).length;

  return (
    <div className="grid gap-4">
      <PageHeader
        title={t("failureCodes.title")}
        description={t("failureCodes.description")}
        actions={
          canAdd && (
            <Button onClick={() => setEditing({ parent: null })}>
              {t("failureCodes.newClass")}
            </Button>
          )
        }
      />
      {isPending ? (
        <p className="text-muted-foreground">{t("common.loading")}</p>
      ) : (
        <div className="max-w-5xl rounded-lg border bg-card p-3">
          <SearchTree
            label={t("failureCodes.title")}
            searchLabel={t("failureCodes.search")}
            initialDepth={1}
            toolbar={
              inactive > 0 && (
                <ToggleChip
                  label={t("failureCodes.showInactive", { count: inactive })}
                  pressed={showInactive}
                  onChange={setShowInactive}
                />
              )
            }
            nodes={shown.map((code) => {
              const synonyms = (code.synonyms ?? []).filter(Boolean);
              return {
                id: code.id,
                parent: code.parent ?? null,
                name: `${code.code} · ${code.label}`,
                text: `${code.code} ${code.label} ${code.label_fr} ${code.label_en ?? ""} ${synonyms.join(" ")}`,
                muted: !code.is_active,
                badge: (
                  <span
                    className={cn(
                      "rounded px-1.5 py-0.5 text-[10px] font-semibold tracking-wide uppercase",
                      LEVEL_STYLE[code.level],
                    )}
                  >
                    {t(`failureCodes.levelsShort.${code.level}`)}
                  </span>
                ),
                count: counts.get(code.id),
                label: (
                  <span className="grid leading-tight">
                    <span className={cn(code.level === "CLASS" && "font-semibold")}>
                      <span className="font-mono">{code.code}</span> · {code.label}
                      {!code.is_active && (
                        <Badge variant="outline" className="ml-2">
                          {t("failureCodes.inactive")}
                        </Badge>
                      )}
                    </span>
                    {synonyms.length > 0 && (
                      <span className="truncate text-xs text-muted-foreground">
                        {t("failureCodes.synonymsShort", { list: synonyms.join(", ") })}
                      </span>
                    )}
                  </span>
                ),
                data: code,
              };
            })}
            renderActions={(node) =>
              canEdit && (
                <RowActions
                  label={t("failureCodes.actionsOf", { code: node.data.code })}
                  items={[
                    ...(node.data.level !== "REMEDY" && canAdd
                      ? [
                          {
                            label: t(`failureCodes.addLevel.${node.data.level}`),
                            onSelect: () => setEditing({ parent: node.data }),
                          },
                        ]
                      : []),
                    {
                      label: t("common.edit"),
                      onSelect: () => setEditing({ parent: null, code: node.data }),
                    },
                    {
                      label: t(
                        node.data.is_active ? "failureCodes.deactivate" : "failureCodes.reactivate",
                      ),
                      destructive: node.data.is_active,
                      onSelect: () => void toggle(node.data),
                    },
                  ]}
                />
              )
            }
          />
        </div>
      )}
      {editing && <CodeDialog editing={editing} onClose={() => setEditing(null)} />}
    </div>
  );
}

function CodeDialog({ editing, onClose }: { editing: NonNullable<Editing>; onClose: () => void }) {
  const { t } = useTranslation();
  const save = useSaveFailureCode();
  const { data: families = [] } = useMachineFamilies();
  const existing = editing.code;
  const isClass = existing ? existing.level === "CLASS" : editing.parent === null;
  const [code, setCode] = useState(existing?.code ?? "");
  const [labelFr, setLabelFr] = useState(existing?.label_fr ?? "");
  const [labelEn, setLabelEn] = useState(existing?.label_en ?? "");
  const [selected, setSelected] = useState<string[]>(existing?.asset_classes ?? []);
  // Bloc 1 : synonymes d'un mode (niveau Problème), un par ligne.
  const isProblem = existing
    ? existing.level === "PROBLEM"
    : editing.parent !== null && editing.parent.level === "CLASS";
  const [synonyms, setSynonyms] = useState((existing?.synonyms ?? []).join("\n"));
  const [errors, setErrors] = useState<Record<string, string>>({});

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setErrors({});
    const body = {
      code: code.trim(),
      label_fr: labelFr.trim(),
      label_en: labelEn.trim(),
      ...(isClass ? { asset_classes: selected } : {}),
      ...(isProblem
        ? {
            synonyms: synonyms
              .split("\n")
              .map((value) => value.trim())
              .filter(Boolean),
          }
        : {}),
    };
    try {
      await save.mutateAsync(
        existing
          ? { id: existing.id, body }
          : { body: { ...body, parent: editing.parent?.id ?? null } },
      );
      toast.success(t("failureCodes.saved"));
      onClose();
    } catch (error) {
      if (isApiError(error)) {
        setErrors(
          Object.fromEntries(
            Object.entries(error.errors ?? {}).map(([field, messages]) => [
              field,
              String((messages as string[])[0]),
            ]),
          ),
        );
      } else {
        toast.error(t("common.unexpectedError"));
      }
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {existing
              ? t("failureCodes.editTitle", { code: existing.code })
              : editing.parent
                ? t("failureCodes.newUnder", { code: editing.parent.code })
                : t("failureCodes.newClass")}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <Field id="failure-code" label={t("failureCodes.code")} error={errors.code}>
            <Input id="failure-code" value={code} onChange={(e) => setCode(e.target.value)} />
          </Field>
          <Field id="failure-label-fr" label={t("failureCodes.labelFr")} error={errors.label_fr}>
            <Input
              id="failure-label-fr"
              value={labelFr}
              onChange={(e) => setLabelFr(e.target.value)}
            />
          </Field>
          <Field id="failure-label-en" label={t("failureCodes.labelEn")}>
            <Input
              id="failure-label-en"
              value={labelEn}
              onChange={(e) => setLabelEn(e.target.value)}
            />
          </Field>
          {isProblem && (
            <Field id="failure-synonyms" label={t("failureCodes.synonyms")}>
              <Textarea
                id="failure-synonyms"
                rows={3}
                value={synonyms}
                onChange={(e) => setSynonyms(e.target.value)}
              />
            </Field>
          )}
          {isClass && families.length > 0 && (
            <fieldset className="grid gap-2">
              <legend className="text-sm font-medium">{t("failureCodes.families")}</legend>
              <p className="text-xs text-muted-foreground">{t("failureCodes.familiesHint")}</p>
              {families.map((family) => (
                <div key={family.id} className="flex items-center gap-2">
                  <Checkbox
                    id={`family-${family.id}`}
                    checked={selected.includes(family.id)}
                    onCheckedChange={(checked) =>
                      setSelected((rows) =>
                        checked === true
                          ? [...rows, family.id]
                          : rows.filter((row) => row !== family.id),
                      )
                    }
                  />
                  <Label htmlFor={`family-${family.id}`}>{family.name}</Label>
                </div>
              ))}
            </fieldset>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={save.isPending}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
