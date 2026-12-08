import { cn } from "@/lib/utils";

/** Bascule en pastille, à placer dans la barre de filtres (bloc 5.1, E64). */
export function ToggleChip({
  label,
  pressed,
  onChange,
}: {
  label: string;
  pressed: boolean;
  onChange: (pressed: boolean) => void;
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={() => onChange(!pressed)}
      className={cn(
        "rounded-full border px-3 py-1 text-sm whitespace-nowrap transition-colors",
        pressed ? "border-foreground bg-foreground text-background" : "border-input hover:bg-muted",
      )}
    >
      {label}
    </button>
  );
}
