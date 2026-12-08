import { useNavigate } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { TreeView, type TreeNodeData } from "@/components/tree/TreeView";
import { Card, CardContent } from "@/components/ui/card";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import { fetchAssetChildren } from "@/features/assets/api";
import { AssetSummaryPanel } from "@/features/assets/AssetSummaryPanel";
import { assetChildrenQuery, assetNode } from "@/features/assets/tree-nodes";
import { fetchLocationChildren, locationsKeys, type LocationTreeNode } from "./api";
import { LocationTypeIcon, SiteIcon } from "./labels";
import { LocationPanel, SitePanel } from "./LocationPanel";

export type ExplorerSearch = { site?: string; location?: string; asset?: string };

function locationNode(row: LocationTreeNode): TreeNodeData {
  const text = `${row.code} · ${row.name}`;
  return {
    id: row.id,
    kind: "location",
    text,
    // Toujours dépliable : des machines peuvent y être installées sans sous-emplacement.
    expandable: true,
    label: (
      <>
        <LocationTypeIcon type={row.location_type} />
        <span className="truncate">{text}</span>
      </>
    ),
  };
}

/** Enfants d'un nœud de l'explorateur : emplacements, machines installées, composants. */
function explorerChildren(node: TreeNodeData) {
  if (node.kind === "asset") return assetChildrenQuery(node);
  if (node.kind === "site") {
    const scope = { site: node.id };
    return {
      queryKey: locationsKeys.tree(scope),
      queryFn: async () => (await fetchLocationChildren(scope)).map(locationNode),
    };
  }
  const scope = { parent: node.id };
  return {
    queryKey: [...locationsKeys.tree(scope), "assets"],
    queryFn: async () => {
      const [places, machines] = await Promise.all([
        fetchLocationChildren(scope),
        fetchAssetChildren({ location: node.id }),
      ]);
      return [...places.map(locationNode), ...machines.map(assetNode)];
    },
  };
}

/** Explorateur : sites et emplacements à gauche, élément choisi à droite. */
export function LocationsPage({ search }: { search: ExplorerSearch }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const [currentSite] = useCurrentSite();
  const sites = (me?.sites ?? []).filter((site) => !currentSite || site.id === currentSite);
  const roots: TreeNodeData[] = sites.map((site) => ({
    id: site.id,
    kind: "site",
    text: site.name,
    expandable: true,
    label: (
      <>
        <SiteIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
        <span className="truncate">{site.name}</span>
      </>
    ),
  }));
  const selectedSite = sites.find((site) => site.id === search.site);

  function select(node: TreeNodeData) {
    const next: ExplorerSearch =
      node.kind === "site"
        ? { site: node.id }
        : node.kind === "location"
          ? { location: node.id }
          : { asset: node.id };
    void navigate({ to: "/locations", search: next, replace: true });
  }

  return (
    <div className="grid gap-4">
      <h1 className="text-2xl font-semibold">{t("locations.title")}</h1>
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(18rem,1fr)_2fr]">
        <Card>
          <CardContent className="pt-4">
            <TreeView
              label={t("locations.treeLabel")}
              roots={roots}
              childrenQuery={explorerChildren}
              selectedId={search.location ?? search.asset ?? search.site}
              onSelect={select}
              emptyLabel={t("locations.empty")}
            />
          </CardContent>
        </Card>
        <div>
          {search.asset ? (
            <AssetSummaryPanel assetId={search.asset} />
          ) : search.location ? (
            <LocationPanel locationId={search.location} />
          ) : selectedSite ? (
            <SitePanel site={selectedSite} />
          ) : (
            <p className="text-sm text-muted-foreground">{t("locations.selectHint")}</p>
          )}
        </div>
      </div>
    </div>
  );
}
