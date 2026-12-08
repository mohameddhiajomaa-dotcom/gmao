import { Link, useRouterState } from "@tanstack/react-router";
import { cn } from "@/lib/utils";

export type SectionNavItem = { to: string; label: string; show?: boolean };

/** Sous-navigation en onglets entre les écrans d'une même famille (bloc 5.1, E64). */
export function SectionNav({ label, items }: { label: string; items: SectionNavItem[] }) {
  const pathname = useRouterState({ select: (state) => state.location.pathname });
  const visible = items.filter((item) => item.show !== false);
  // L'onglet actif est le plus long chemin qui préfixe l'adresse courante.
  const active = visible
    .filter((item) => pathname === item.to || pathname.startsWith(`${item.to}/`))
    .sort((a, b) => b.to.length - a.to.length)[0];
  return (
    <nav aria-label={label} className="-mb-px flex flex-wrap gap-1 border-b">
      {visible.map((item) => {
        const current = item.to === active?.to;
        return (
          <Link
            key={item.to}
            to={item.to}
            activeOptions={{ exact: true }}
            aria-current={current ? "page" : undefined}
            className={cn(
              "border-b-2 px-3 py-2 text-sm whitespace-nowrap transition-colors",
              current
                ? "border-primary font-medium text-foreground"
                : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
