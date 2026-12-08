import type { TreeNodeData } from "@/components/tree/TreeView";
import { fetchAssetChildren, type AssetTreeNode } from "./api";
import { AssetStatusBadge } from "./labels";

/** Nœud d'arbre d'une machine, d'un sous-ensemble ou d'un composant, avec son statut. */
export function assetNode(row: AssetTreeNode): TreeNodeData {
  const text = `${row.code} · ${row.name}`;
  return {
    id: row.id,
    kind: "asset",
    text,
    expandable: row.has_children,
    label: (
      <>
        <span className="truncate">{text}</span>
        {row.mounted_serial && (
          <span className="rounded bg-muted px-1 font-mono text-xs" title="N° de série monté">
            {row.mounted_serial}
          </span>
        )}
        <AssetStatusBadge status={row.status} />
      </>
    ),
  };
}

/** Enfants d'un nœud d'actif, chargés à l'ouverture. */
export function assetChildrenQuery(node: TreeNodeData) {
  return {
    queryKey: ["assets", "tree", { parent: node.id }],
    queryFn: async () => (await fetchAssetChildren({ parent: node.id })).map(assetNode),
  };
}
