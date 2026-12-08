import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export type StatTile = {
  id: string;
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  tone?: "default" | "red" | "orange" | "green";
  active?: boolean;
  onClick?: () => void;
};

const TONE: Record<NonNullable<StatTile["tone"]>, string> = {
  default: "",
  red: "text-red-700 dark:text-red-400",
  orange: "text-amber-700 dark:text-amber-400",
  green: "text-emerald-700 dark:text-emerald-400",
};

/** Tuiles de synthèse en tête d'écran (bloc 5.1, E64) ; une tuile cliquable filtre la liste. */
export function StatTiles({ tiles }: { tiles: StatTile[] }) {
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
      {tiles.map((tile) => {
        const body = (
          <>
            <span className="text-xs font-medium text-muted-foreground">{tile.label}</span>
            <span
              className={cn("text-2xl font-semibold tabular-nums", TONE[tile.tone ?? "default"])}
            >
              {tile.value}
            </span>
            {tile.hint && <span className="text-xs text-muted-foreground">{tile.hint}</span>}
          </>
        );
        const base = "grid content-start gap-1 rounded-lg border bg-card p-3 text-left";
        return tile.onClick ? (
          <button
            key={tile.id}
            type="button"
            aria-pressed={Boolean(tile.active)}
            onClick={tile.onClick}
            className={cn(
              base,
              "transition-colors hover:bg-muted/60",
              tile.active && "border-primary ring-1 ring-primary",
            )}
          >
            {body}
          </button>
        ) : (
          <div key={tile.id} className={base}>
            {body}
          </div>
        );
      })}
    </div>
  );
}
