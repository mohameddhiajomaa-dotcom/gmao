import { ChevronDown, ChevronRight } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

export type SearchTreeNode<T> = {
  id: string;
  parent: string | null;
  label: ReactNode;
  /** Texte cherché (code, libellé, synonymes…). */
  text: string;
  /** Nom accessible de la ligne. */
  name: string;
  badge?: ReactNode;
  count?: number;
  muted?: boolean;
  data: T;
};

const norm = (value: string) => value.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();

/** Arbre en mémoire avec recherche, repli par nœud et « Tout déplier / Tout replier » (bloc 5.3,
 * E66). La recherche garde les nœuds trouvés et leurs ancêtres, dépliés. L'ordre des nœuds est
 * celui de `nodes` à chaque niveau. */
export function SearchTree<T>({
  nodes,
  label,
  searchLabel,
  selectedId,
  onSelect,
  renderActions,
  toolbar,
  initialDepth = 1,
}: {
  nodes: SearchTreeNode<T>[];
  label: string;
  searchLabel: string;
  selectedId?: string | null;
  onSelect?: (node: SearchTreeNode<T>) => void;
  renderActions?: (node: SearchTreeNode<T>) => ReactNode;
  toolbar?: ReactNode;
  /** Niveaux dépliés à l'ouverture (1 : les racines montrent leurs enfants). */
  initialDepth?: number;
}) {
  const { t } = useTranslation();
  const [search, setSearch] = useState("");
  const children = useMemo(() => {
    const map = new Map<string | null, SearchTreeNode<T>[]>();
    const known = new Set(nodes.map((node) => node.id));
    for (const node of nodes) {
      const key = node.parent && known.has(node.parent) ? node.parent : null;
      map.set(key, [...(map.get(key) ?? []), node]);
    }
    return map;
  }, [nodes]);
  const depthOf = useMemo(() => {
    const depths = new Map<string, number>();
    const walk = (parent: string | null, depth: number) => {
      for (const node of children.get(parent) ?? []) {
        depths.set(node.id, depth);
        walk(node.id, depth + 1);
      }
    };
    walk(null, 0);
    return depths;
  }, [children]);
  const [expanded, setExpanded] = useState<Set<string>>(
    () =>
      new Set(
        nodes
          .filter((node) => (depthOf.get(node.id) ?? 0) < initialDepth && children.has(node.id))
          .map((node) => node.id),
      ),
  );

  // Recherche : nœuds trouvés et leurs ancêtres.
  const query = norm(search);
  const kept = useMemo(() => {
    if (!query) return null;
    const byId = new Map(nodes.map((node) => [node.id, node]));
    const keep = new Set<string>();
    for (const node of nodes) {
      if (!norm(node.text).includes(query)) continue;
      let current: SearchTreeNode<T> | undefined = node;
      while (current && !keep.has(current.id)) {
        keep.add(current.id);
        current = current.parent ? byId.get(current.parent) : undefined;
      }
    }
    return keep;
  }, [nodes, query]);

  const isOpen = (id: string) => (kept ? kept.has(id) : expanded.has(id));
  const toggle = (id: string) =>
    setExpanded((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const rows: { node: SearchTreeNode<T>; depth: number }[] = [];
  const walk = (parent: string | null, depth: number) => {
    for (const node of children.get(parent) ?? []) {
      if (kept && !kept.has(node.id)) continue;
      rows.push({ node, depth });
      if (children.has(node.id) && isOpen(node.id)) walk(node.id, depth + 1);
    }
  };
  walk(null, 0);

  return (
    <div className="grid gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <Input
          type="search"
          className="h-9 w-64"
          aria-label={searchLabel}
          placeholder={searchLabel}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <Button
          size="sm"
          variant="ghost"
          disabled={Boolean(kept)}
          onClick={() =>
            setExpanded(new Set(nodes.filter((n) => children.has(n.id)).map((n) => n.id)))
          }
        >
          {t("tree.expandAll")}
        </Button>
        <Button
          size="sm"
          variant="ghost"
          disabled={Boolean(kept)}
          onClick={() => setExpanded(new Set())}
        >
          {t("tree.collapseAll")}
        </Button>
        {toolbar}
      </div>
      {rows.length === 0 ? (
        <p className="rounded-md border border-dashed p-4 text-center text-sm text-muted-foreground">
          {t("tree.noResult")}
        </p>
      ) : (
        <ul role="tree" aria-label={label} className="grid gap-0.5 text-sm">
          {rows.map(({ node, depth }) => {
            const hasChildren = children.has(node.id);
            const open = hasChildren && isOpen(node.id);
            const selected = selectedId === node.id;
            return (
              <li
                key={node.id}
                role="treeitem"
                aria-label={node.name}
                aria-level={depth + 1}
                aria-expanded={hasChildren ? open : undefined}
                aria-selected={selected}
                className={cn(
                  "group flex items-center gap-1 rounded-md py-1 pr-1 hover:bg-accent/60",
                  selected && "bg-accent",
                  node.muted && "opacity-60",
                )}
                style={{ paddingLeft: `${depth * 1.25 + 0.25}rem` }}
              >
                {hasChildren ? (
                  <button
                    type="button"
                    className="grid size-5 place-items-center rounded hover:bg-muted"
                    aria-label={t(open ? "tree.collapse" : "tree.expand", { label: node.name })}
                    disabled={Boolean(kept)}
                    onClick={() => toggle(node.id)}
                  >
                    {open ? (
                      <ChevronDown className="size-4" aria-hidden />
                    ) : (
                      <ChevronRight className="size-4" aria-hidden />
                    )}
                  </button>
                ) : (
                  <span className="size-5" aria-hidden />
                )}
                {node.badge}
                {onSelect ? (
                  <button
                    type="button"
                    className="min-w-0 flex-1 truncate text-left"
                    onClick={() => onSelect(node)}
                  >
                    {node.label}
                  </button>
                ) : (
                  <span className="min-w-0 flex-1 truncate">{node.label}</span>
                )}
                {node.count !== undefined && (
                  <span className="rounded-full bg-muted px-1.5 text-xs text-muted-foreground tabular-nums">
                    {node.count}
                  </span>
                )}
                {renderActions?.(node)}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
