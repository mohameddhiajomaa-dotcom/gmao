import { useQuery, type UseQueryOptions } from "@tanstack/react-query";
import { ChevronDown, ChevronRight } from "lucide-react";
import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { cn } from "@/lib/utils";

export type TreeNodeData = {
  id: string;
  /** Nature du nœud (site, emplacement, machine…), libre pour l'appelant. */
  kind: string;
  label: ReactNode;
  /** Libellé en texte brut : nom accessible du nœud et de son bouton d'ouverture. */
  text: string;
  expandable: boolean;
};

type ChildrenQuery = (
  node: TreeNodeData,
) => Pick<UseQueryOptions<TreeNodeData[]>, "queryKey" | "queryFn">;

type Shared = {
  childrenQuery: ChildrenQuery;
  selectedId?: string;
  onSelect: (node: TreeNodeData) => void;
  emptyLabel: string;
};

type Props = Shared & { label: string; roots: TreeNodeData[] };

/** Arbre dont les enfants se chargent à la première ouverture de chaque nœud. */
export function TreeView({ label, roots, ...shared }: Props) {
  return (
    <ul role="tree" aria-label={label} className="grid gap-0.5 text-sm">
      {roots.map((node) => (
        <TreeItem key={`${node.kind}:${node.id}`} node={node} depth={0} {...shared} />
      ))}
    </ul>
  );
}

function TreeItem({ node, depth, ...shared }: Shared & { node: TreeNodeData; depth: number }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const { childrenQuery, selectedId, onSelect, emptyLabel } = shared;
  const children = useQuery({ ...childrenQuery(node), enabled: open && node.expandable });
  const selected = selectedId === node.id;

  return (
    <li
      role="treeitem"
      aria-label={node.text}
      aria-expanded={node.expandable ? open : undefined}
      aria-selected={selected}
    >
      <div
        className={cn(
          "flex items-center gap-1 rounded-md py-0.5 pr-2 hover:bg-accent/60",
          selected && "bg-accent font-medium",
        )}
        style={{ paddingLeft: `${depth * 1.25}rem` }}
      >
        {node.expandable ? (
          <button
            type="button"
            className="rounded p-0.5 text-muted-foreground hover:text-foreground"
            aria-label={t(open ? "tree.collapse" : "tree.expand", { label: node.text })}
            onClick={() => setOpen(!open)}
          >
            {open ? (
              <ChevronDown className="size-4" aria-hidden />
            ) : (
              <ChevronRight className="size-4" aria-hidden />
            )}
          </button>
        ) : (
          <span className="inline-block size-5" aria-hidden />
        )}
        <button
          type="button"
          className="flex min-w-0 flex-1 items-center gap-2 py-1 text-left"
          onClick={() => onSelect(node)}
        >
          {node.label}
        </button>
      </div>
      {open && (
        <ul role="group" className="grid gap-0.5">
          {children.isPending ? (
            <li className="py-1 text-muted-foreground" style={{ paddingLeft: `${depth + 2}rem` }}>
              {t("common.loading")}
            </li>
          ) : children.data && children.data.length > 0 ? (
            children.data.map((child) => (
              <TreeItem
                key={`${child.kind}:${child.id}`}
                node={child}
                depth={depth + 1}
                {...shared}
              />
            ))
          ) : (
            <li className="py-1 text-muted-foreground" style={{ paddingLeft: `${depth + 2}rem` }}>
              {emptyLabel}
            </li>
          )}
        </ul>
      )}
    </li>
  );
}
