import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { TreeView, type TreeNodeData } from "@/components/tree/TreeView";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { assetsKeys, fetchAssetChildren, useAsset, type Asset } from "./api";
import { ComponentFormDialog } from "./ComponentFormDialog";
import { AssetStatusBadge, CriticalityBadge } from "./labels";
import { assetChildrenQuery, assetNode } from "./tree-nodes";

/** Arbre des sous-ensembles et composants, avec le statut de chacun (SPEC 3.1). */
export function ComponentsTab({ asset, canEdit }: { asset: Asset; canEdit: boolean }) {
  const { t } = useTranslation();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const { data: roots, isPending } = useQuery({
    queryKey: assetsKeys.tree({ parent: asset.id }),
    queryFn: async () => (await fetchAssetChildren({ parent: asset.id })).map(assetNode),
  });
  const { data: selected } = useAsset(selectedId);
  const parent = selected ?? asset;

  return (
    <div className="grid items-start gap-4 lg:grid-cols-[minmax(18rem,1fr)_1fr]">
      <Card>
        <CardContent className="grid gap-3 pt-4">
          {canEdit && (
            <div className="flex flex-wrap gap-2">
              <Button size="sm" onClick={() => setAdding(true)}>
                {t("assets.addUnder", { code: parent.code })}
              </Button>
              {selectedId && (
                <Button size="sm" variant="ghost" onClick={() => setSelectedId(null)}>
                  {t("assets.clearSelection")}
                </Button>
              )}
            </div>
          )}
          {isPending ? (
            <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
          ) : roots && roots.length > 0 ? (
            <TreeView
              label={t("assets.componentsTree", { code: asset.code })}
              roots={roots}
              childrenQuery={assetChildrenQuery}
              selectedId={selectedId ?? undefined}
              onSelect={(node: TreeNodeData) => setSelectedId(node.id)}
              emptyLabel={t("locations.empty")}
            />
          ) : (
            <p className="text-sm text-muted-foreground">{t("assets.noComponents")}</p>
          )}
        </CardContent>
      </Card>
      {selected && <ComponentSummary asset={selected} />}
      {adding && <ComponentFormDialog parent={parent} onOpenChange={setAdding} />}
    </div>
  );
}

function ComponentSummary({ asset }: { asset: Asset }) {
  const { t } = useTranslation();
  const life =
    asset.expected_life_value && asset.expected_life_unit
      ? `${Number(asset.expected_life_value).toLocaleString("fr-FR")} ${t(
          `assetClasses.lifeUnits.${asset.expected_life_unit}`,
        )}`
      : "—";
  return (
    <Card>
      <CardContent className="grid gap-3 pt-6">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="font-semibold">{`${asset.code} · ${asset.name}`}</h3>
          <AssetStatusBadge status={asset.status} reason={asset.status_reason} />
          <CriticalityBadge criticality={asset.criticality} />
        </div>
        <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-1 text-sm">
          <dt className="text-muted-foreground">{t("assets.nodeType")}</dt>
          <dd>{t(`assets.nodeTypes.${asset.node_type}`)}</dd>
          <dt className="text-muted-foreground">{t("assets.componentType")}</dt>
          <dd>{asset.asset_class_name ?? "—"}</dd>
          <dt className="text-muted-foreground">{t("assets.fields.manufacturer_ref")}</dt>
          <dd>{asset.manufacturer_ref || "—"}</dd>
          <dt className="text-muted-foreground">{t("assets.fields.installed_on")}</dt>
          <dd>{asset.installed_on ?? "—"}</dd>
          <dt className="text-muted-foreground">{t("assets.fields.expected_life_value")}</dt>
          <dd>{life}</dd>
        </dl>
        <Link
          to="/assets/$assetId"
          params={{ assetId: asset.id }}
          className="text-sm font-medium underline-offset-4 hover:underline"
        >
          {t("assets.openSheet")}
        </Link>
      </CardContent>
    </Card>
  );
}
