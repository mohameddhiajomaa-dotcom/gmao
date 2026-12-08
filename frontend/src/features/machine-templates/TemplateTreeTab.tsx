import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Field } from "@/components/form/Field";
import { TreeView, type TreeNodeData } from "@/components/tree/TreeView";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { isApiError } from "@/lib/api/errors";
import {
  useDeleteNode,
  useSaveNode,
  useTemplateNodes,
  type MachineTemplate,
  type TemplateNode,
} from "./api";
import { TemplateNodeDialog } from "./TemplateNodeDialog";

function descendantsOf(nodes: TemplateNode[], id: string): Set<string> {
  const found = new Set([id]);
  let grew = true;
  while (grew) {
    grew = false;
    for (const node of nodes) {
      if (node.parent && found.has(node.parent) && !found.has(node.id)) {
        found.add(node.id);
        grew = true;
      }
    }
  }
  return found;
}

type Dialog = "add-root" | "add-child" | "edit" | "move" | "delete" | null;

/** Arbre du modèle : ajout, modification, réordonnancement par boutons, déplacement. */
export function TemplateTreeTab({
  template,
  canEdit,
}: {
  template: MachineTemplate;
  canEdit: boolean;
}) {
  const { t } = useTranslation();
  const { data: nodes = [], isPending } = useTemplateNodes(template.id);
  const save = useSaveNode(template.id);
  const remove = useDeleteNode(template.id);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [dialog, setDialog] = useState<Dialog>(null);
  const selected = nodes.find((node) => node.id === selectedId);
  // Clé des requêtes de l'arbre : change dès que l'arbre change (ajout, ordre, nom…).
  const signature = nodes
    .map((node) => `${node.id}:${node.parent}:${node.sequence}:${node.code_suffix}:${node.name}`)
    .join("|");

  const toTreeNode = (node: TemplateNode): TreeNodeData => {
    const text = `${node.code_suffix} · ${node.name}`;
    return {
      id: node.id,
      kind: node.node_type,
      text,
      expandable: nodes.some((child) => child.parent === node.id),
      label: (
        <>
          <span className="truncate">{text}</span>
          <span className="text-xs text-muted-foreground">{node.asset_class_name ?? ""}</span>
        </>
      ),
    };
  };
  const childrenQuery = (node: TreeNodeData) => ({
    queryKey: ["template-tree", template.id, node.id, signature],
    queryFn: async () => nodes.filter((child) => child.parent === node.id).map(toTreeNode),
  });
  const siblings = (node: TemplateNode) => nodes.filter((other) => other.parent === node.parent);
  const nextSequence = (parentId: string | null) =>
    Math.max(0, ...nodes.filter((node) => node.parent === parentId).map((n) => n.sequence ?? 0)) +
    1;
  const close = (open: boolean) => {
    if (!open) setDialog(null);
  };

  function report(error: unknown) {
    toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
  }

  async function shift(node: TemplateNode, step: -1 | 1) {
    const ordered = [...siblings(node)];
    const index = ordered.findIndex((other) => other.id === node.id);
    const target = index + step;
    if (target < 0 || target >= ordered.length) return;
    [ordered[index], ordered[target]] = [ordered[target], ordered[index]];
    try {
      for (const [position, other] of ordered.entries()) {
        if (other.sequence !== position + 1) {
          await save.mutateAsync({ id: other.id, body: { sequence: position + 1 } });
        }
      }
    } catch (error) {
      report(error);
    }
  }

  async function handleDelete() {
    if (!selected) return;
    try {
      await remove.mutateAsync(selected.id);
      setSelectedId(null);
      toast.success(t("templates.nodeDeleted"));
    } catch (error) {
      report(error);
    }
  }

  const roots = nodes.filter((node) => !node.parent).map(toTreeNode);
  const position = selected ? siblings(selected).findIndex((n) => n.id === selected.id) : -1;

  return (
    <div className="grid items-start gap-4 lg:grid-cols-[minmax(18rem,1fr)_1fr]">
      <Card>
        <CardContent className="grid gap-3 pt-4">
          {canEdit && (
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="outline" onClick={() => setDialog("add-root")}>
                {t("templates.addRoot")}
              </Button>
              {selected && (
                <Button size="sm" onClick={() => setDialog("add-child")}>
                  {t("templates.addChild")}
                </Button>
              )}
            </div>
          )}
          {isPending ? (
            <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
          ) : roots.length > 0 ? (
            <TreeView
              label={t("templates.treeLabel", { code: template.code })}
              roots={roots}
              childrenQuery={childrenQuery}
              selectedId={selectedId ?? undefined}
              onSelect={(node) => setSelectedId(node.id)}
              emptyLabel={t("locations.empty")}
            />
          ) : (
            <p className="text-sm text-muted-foreground">{t("templates.noNodes")}</p>
          )}
        </CardContent>
      </Card>
      {selected && (
        <Card>
          <CardContent className="grid gap-3 pt-6">
            <h3 className="font-semibold">{`${selected.code_suffix} · ${selected.name}`}</h3>
            <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-1 text-sm">
              <dt className="text-muted-foreground">{t("assets.nodeType")}</dt>
              <dd>{t(`assets.nodeTypes.${selected.node_type}`)}</dd>
              <dt className="text-muted-foreground">{t("assets.componentType")}</dt>
              <dd>{selected.asset_class_name ?? "—"}</dd>
              <dt className="text-muted-foreground">{t("assets.fields.manufacturer_ref")}</dt>
              <dd>{selected.manufacturer_ref || "—"}</dd>
              <dt className="text-muted-foreground">{t("assets.fields.spare_item")}</dt>
              <dd>
                {selected.spare_item
                  ? `${selected.spare_item_code} · ${selected.spare_item_name}`
                  : "—"}
              </dd>
              <dt className="text-muted-foreground">{t("assets.fields.expected_life_value")}</dt>
              <dd>
                {selected.expected_life_value && selected.expected_life_unit
                  ? `${Number(selected.expected_life_value).toLocaleString("fr-FR")} ${t(
                      `assetClasses.lifeUnits.${selected.expected_life_unit}`,
                    )}`
                  : "—"}
              </dd>
            </dl>
            {canEdit && (
              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="outline" onClick={() => setDialog("edit")}>
                  {t("common.edit")}
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={position <= 0}
                  onClick={() => void shift(selected, -1)}
                >
                  {t("templates.moveUp")}
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={position < 0 || position >= siblings(selected).length - 1}
                  onClick={() => void shift(selected, 1)}
                >
                  {t("templates.moveDown")}
                </Button>
                <Button size="sm" variant="outline" onClick={() => setDialog("move")}>
                  {t("templates.moveUnder")}
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setDialog("delete")}>
                  {t("common.delete")}
                </Button>
              </div>
            )}
          </CardContent>
        </Card>
      )}
      {(dialog === "add-root" || dialog === "add-child") && (
        <TemplateNodeDialog
          templateId={template.id}
          parent={dialog === "add-child" ? selected : null}
          nextSequence={nextSequence(dialog === "add-child" ? (selected?.id ?? null) : null)}
          onOpenChange={close}
        />
      )}
      {dialog === "edit" && selected && (
        <TemplateNodeDialog
          templateId={template.id}
          node={selected}
          nextSequence={selected.sequence ?? 0}
          onOpenChange={close}
        />
      )}
      {dialog === "move" && selected && (
        <MoveNodeDialog
          node={selected}
          candidates={nodes.filter((node) => !descendantsOf(nodes, selected.id).has(node.id))}
          onMove={async (parent) => {
            await save.mutateAsync({
              id: selected.id,
              body: { parent, sequence: nextSequence(parent) },
            });
          }}
          onOpenChange={close}
        />
      )}
      <ConfirmDialog
        open={dialog === "delete"}
        onOpenChange={close}
        title={t("templates.deleteNodeTitle", {
          count: selected ? descendantsOf(nodes, selected.id).size - 1 : 0,
        })}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </div>
  );
}

function MoveNodeDialog({
  node,
  candidates,
  onMove,
  onOpenChange,
}: {
  node: TemplateNode;
  candidates: TemplateNode[];
  onMove: (parent: string | null) => Promise<void>;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const [parent, setParent] = useState(node.parent ?? "");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setError(null);
    try {
      await onMove(parent || null);
      onOpenChange(false);
    } catch (failure) {
      const fieldError = isApiError(failure)
        ? Object.values(failure.errors ?? {}).flat()[0]
        : undefined;
      setError(fieldError ? String(fieldError) : t("common.unexpectedError"));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("templates.moveUnderTitle", { name: node.name })}</DialogTitle>
        </DialogHeader>
        <Field id="node-move-parent" label={t("assets.newParent")} error={error ?? undefined}>
          <NativeSelect
            id="node-move-parent"
            className="w-full"
            value={parent}
            onChange={(event) => setParent(event.target.value)}
          >
            <NativeSelectOption value="">{t("templates.root")}</NativeSelectOption>
            {candidates.map((candidate) => (
              <NativeSelectOption key={candidate.id} value={candidate.id}>
                {`${candidate.code_suffix} · ${candidate.name}`}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            {t("common.cancel")}
          </Button>
          <Button type="button" onClick={() => void submit()}>
            {t("locations.move")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
