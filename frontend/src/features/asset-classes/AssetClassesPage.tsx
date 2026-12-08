import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { HistoryList } from "@/features/audit/HistoryList";
import { isApiError } from "@/lib/api/errors";
import { useOrgPermission } from "@/lib/auth/permissions";
import { cn } from "@/lib/utils";
import {
  useAssetClass,
  useAssetClasses,
  useAttributeActions,
  useDeleteAssetClass,
  type AssetClass,
  type AssetClassKind,
} from "./api";
import { AssetClassFormDialog } from "./AssetClassFormDialog";
import { AttributesEditor, AttributesTable } from "./AttributesEditor";

/** Familles de machines et types de composants, avec leurs attributs dynamiques (D6). */
export function AssetClassesPage() {
  const { t } = useTranslation();
  const [kind, setKind] = useState<AssetClassKind>("MACHINE_FAMILY");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  function changeKind(value: string) {
    setKind(value as AssetClassKind);
    setSelectedId(null);
  }

  return (
    <div className="grid gap-4">
      <h1 className="text-2xl font-semibold">{t("assetClasses.title")}</h1>
      <Tabs value={kind} onValueChange={changeKind}>
        <TabsList>
          <TabsTrigger value="MACHINE_FAMILY">{t("assetClasses.families")}</TabsTrigger>
          <TabsTrigger value="COMPONENT_TYPE">{t("assetClasses.componentTypes")}</TabsTrigger>
        </TabsList>
        <TabsContent value={kind} className="pt-4">
          <div className="grid items-start gap-4 lg:grid-cols-[minmax(16rem,1fr)_2fr]">
            <ClassList kind={kind} selectedId={selectedId} onSelect={setSelectedId} />
            {selectedId ? (
              <ClassDetail key={selectedId} id={selectedId} onSelect={setSelectedId} />
            ) : (
              <p className="text-sm text-muted-foreground">{t("assetClasses.selectHint")}</p>
            )}
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}

type Row = { item: AssetClass; depth: number };

/** Familles en arbre (famille › sous-familles), à partir de la liste à plat. */
function toRows(items: AssetClass[]): Row[] {
  const rows: Row[] = [];
  const known = new Set(items.map((item) => item.id));
  const visit = (parent: string | null, depth: number) => {
    for (const item of items.filter((candidate) =>
      parent === null
        ? !candidate.parent || !known.has(candidate.parent)
        : candidate.parent === parent,
    )) {
      rows.push({ item, depth });
      visit(item.id, depth + 1);
    }
  };
  visit(null, 0);
  return rows;
}

function ClassList({
  kind,
  selectedId,
  onSelect,
}: {
  kind: AssetClassKind;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const { t } = useTranslation();
  const { data = [], isPending } = useAssetClasses(kind);
  const canAdd = useOrgPermission("assets.add_assetclass");
  const [creating, setCreating] = useState(false);
  const rows = toRows(data);

  return (
    <Card>
      <CardContent className="grid gap-3 pt-4">
        {canAdd && (
          <Button onClick={() => setCreating(true)}>
            {t(kind === "MACHINE_FAMILY" ? "assetClasses.newFamily" : "assetClasses.newType")}
          </Button>
        )}
        {isPending ? (
          <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
        ) : rows.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("assetClasses.empty")}</p>
        ) : (
          <ul className="grid gap-0.5 text-sm">
            {rows.map(({ item, depth }) => (
              <li key={item.id}>
                <button
                  type="button"
                  className={cn(
                    "w-full rounded-md px-2 py-1.5 text-left hover:bg-accent",
                    selectedId === item.id && "bg-accent font-medium",
                  )}
                  style={{ paddingLeft: `${0.5 + depth * 1.25}rem` }}
                  onClick={() => onSelect(item.id)}
                >
                  {`${item.code} · ${item.name}`}
                </button>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
      {creating && (
        <AssetClassFormDialog
          kind={kind}
          onOpenChange={setCreating}
          onSaved={(saved) => onSelect(saved.id)}
        />
      )}
    </Card>
  );
}

type Dialog = "edit" | "child" | "delete" | null;

function ClassDetail({ id, onSelect }: { id: string; onSelect: (id: string | null) => void }) {
  const { t } = useTranslation();
  const { data: assetClass } = useAssetClass(id);
  const canAdd = useOrgPermission("assets.add_assetclass");
  const canEdit = useOrgPermission("assets.change_assetclass");
  const canDelete = useOrgPermission("assets.delete_assetclass");
  const remove = useDeleteAssetClass();
  const attributeActions = useAttributeActions(id);
  const [dialog, setDialog] = useState<Dialog>(null);
  if (!assetClass) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  const isType = assetClass.kind === "COMPONENT_TYPE";
  const close = (open: boolean) => {
    if (!open) setDialog(null);
  };

  async function handleDelete() {
    try {
      await remove.mutateAsync(id);
      toast.success(t("assetClasses.deleted"));
      onSelect(null);
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <Card>
      <CardContent className="grid gap-4 pt-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="grid gap-1">
            <h2 className="text-xl font-semibold">{assetClass.name}</h2>
            <p className="font-mono text-sm text-muted-foreground">{assetClass.code}</p>
            {assetClass.description && <p className="text-sm">{assetClass.description}</p>}
            {isType && assetClass.default_life_value && (
              <p className="text-sm text-muted-foreground">
                {t("assetClasses.lifeSummary", {
                  value: Number(assetClass.default_life_value).toLocaleString("fr-FR"),
                  unit: t(`assetClasses.lifeUnits.${assetClass.default_life_unit}`),
                })}
              </p>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            {canAdd && (
              <Button variant="outline" onClick={() => setDialog("child")}>
                {t(isType ? "assetClasses.addSubType" : "assetClasses.addSubFamily")}
              </Button>
            )}
            {canEdit && (
              <Button variant="outline" onClick={() => setDialog("edit")}>
                {t("common.edit")}
              </Button>
            )}
            {canDelete && (
              <Button variant="ghost" onClick={() => setDialog("delete")}>
                {t("common.delete")}
              </Button>
            )}
          </div>
        </div>
        {assetClass.inherited_attributes.length > 0 && (
          <section className="grid gap-2" aria-labelledby="inherited-attributes">
            <h3 id="inherited-attributes" className="font-medium">
              {t("assetClasses.inheritedAttributes")}
            </h3>
            <AttributesTable attributes={assetClass.inherited_attributes} />
          </section>
        )}
        <AttributesEditor
          attributes={assetClass.attributes}
          canEdit={canEdit}
          actions={attributeActions}
        />
        <details>
          <summary className="cursor-pointer text-sm font-medium">
            {t("assetClasses.history")}
          </summary>
          <div className="pt-3">
            <HistoryList resource="asset-classes" id={assetClass.id} />
          </div>
        </details>
      </CardContent>
      {dialog === "edit" && (
        <AssetClassFormDialog kind={assetClass.kind} assetClass={assetClass} onOpenChange={close} />
      )}
      {dialog === "child" && (
        <AssetClassFormDialog
          kind={assetClass.kind}
          parent={assetClass}
          onOpenChange={close}
          onSaved={(saved) => onSelect(saved.id)}
        />
      )}
      <ConfirmDialog
        open={dialog === "delete"}
        onOpenChange={close}
        title={t("assetClasses.deleteTitle", { name: assetClass.name })}
        description={t("assetClasses.deleteDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </Card>
  );
}
