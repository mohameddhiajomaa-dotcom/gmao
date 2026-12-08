import { Link, useRouterState } from "@tanstack/react-router";
import { ChevronDown, ChevronRight } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useTriageCount } from "@/features/work-requests/api";
import { useMe } from "@/lib/auth/session";
import { cn } from "@/lib/utils";
import { ADMIN_GROUPS, locate, visibleModules, type AppModule, type ModulePage } from "./modules";

/** Modules ouverts par l'utilisateur (hors module de la page courante, toujours ouvert). */
const OPEN_KEY = "gmao.nav.open";

function readOpen(): string[] {
  try {
    const value = JSON.parse(localStorage.getItem(OPEN_KEY) ?? "[]");
    return Array.isArray(value) ? value.filter((id) => typeof id === "string") : [];
  } catch {
    return [];
  }
}

function writeOpen(ids: string[]) {
  try {
    localStorage.setItem(OPEN_KEY, JSON.stringify(ids));
  } catch {
    // stockage indisponible (navigation privée) : l'état reste en mémoire
  }
}

/** Barre latérale (refonte 1, E84) : un en-tête repliable par module ; le module de la page
 *  courante est ouvert ; un module à une seule page visible est un lien direct. */
export function Sidebar() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const pathname = useRouterState({ select: (state) => state.location.pathname });
  const modules = visibleModules(me);
  const here = locate(pathname, modules);
  const [opened, setOpened] = useState<string[]>(readOpen);
  // Le module courant fermé à la main reste fermé tant qu'on reste sur la même page.
  const [closedOn, setClosedOn] = useState<string | null>(null);
  const triageVisible = modules.some((module) =>
    module.pages.some((page) => page.badge === "triage"),
  );
  const { data: triageCount = 0 } = useTriageCount(triageVisible);

  const isOpen = (module: AppModule) =>
    module.id === here?.module.id ? closedOn !== pathname : opened.includes(module.id);

  function toggle(module: AppModule) {
    if (module.id === here?.module.id) {
      setClosedOn(isOpen(module) ? pathname : null);
      return;
    }
    const next = opened.includes(module.id)
      ? opened.filter((id) => id !== module.id)
      : [...opened, module.id];
    setOpened(next);
    writeOpen(next);
  }

  const pageLink = (page: ModulePage, nested: boolean) => {
    const current = here?.page.to === page.to;
    return (
      <Link
        key={page.to}
        to={page.to}
        activeOptions={{ exact: true }}
        aria-current={current ? "page" : undefined}
        className={cn(
          "flex items-center gap-2 rounded-md py-1.5 pr-3 text-sm transition-colors",
          nested ? "pl-9" : "px-3 py-2 font-medium",
          current
            ? "bg-sidebar-primary text-sidebar-primary-foreground"
            : "text-sidebar-foreground/80 hover:bg-sidebar-accent hover:text-sidebar-foreground",
        )}
      >
        {!nested && <page.icon className="size-4 shrink-0" aria-hidden />}
        <span className="truncate">{t(page.labelKey)}</span>
        {page.badge === "triage" && <Count value={triageCount} />}
      </Link>
    );
  };

  return (
    <nav
      className="sticky top-14 flex h-[calc(100svh-3.5rem)] w-64 shrink-0 flex-col gap-0.5 overflow-y-auto border-r border-sidebar-border bg-sidebar p-3 text-sidebar-foreground"
      aria-label="Navigation"
    >
      {modules.map((module) => {
        if (module.pages.length === 1) return pageLink(module.pages[0], false);
        const open = isOpen(module);
        const active = module.id === here?.module.id;
        const panelId = `nav-module-${module.id}`;
        const badge = module.pages.some((page) => page.badge === "triage") && !open;
        return (
          <div key={module.id} className="grid gap-0.5">
            <button
              type="button"
              aria-expanded={open}
              aria-controls={panelId}
              onClick={() => toggle(module)}
              className={cn(
                "flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-sm font-medium transition-colors hover:bg-sidebar-accent",
                active ? "text-sidebar-foreground" : "text-sidebar-foreground/80",
              )}
            >
              <module.icon className="size-4 shrink-0" aria-hidden />
              <span className="flex-1 truncate">{t(module.labelKey)}</span>
              {badge && <Count value={triageCount} />}
              {open ? (
                <ChevronDown className="size-4 opacity-60" aria-hidden />
              ) : (
                <ChevronRight className="size-4 opacity-60" aria-hidden />
              )}
            </button>
            {open && (
              <div id={panelId} className="grid gap-0.5 pb-1">
                {module.id === "administration"
                  ? ADMIN_GROUPS.map((group) => {
                      const pages = module.pages.filter((page) => page.group === group);
                      if (pages.length === 0) return null;
                      return (
                        <div key={group} className="grid gap-0.5">
                          <p className="pt-2 pb-1 pl-9 text-[11px] font-semibold tracking-wide text-sidebar-foreground/50 uppercase">
                            {t(`nav.adminGroups.${group}`)}
                          </p>
                          {pages.map((page) => pageLink(page, true))}
                        </div>
                      );
                    })
                  : module.pages.map((page) => pageLink(page, true))}
              </div>
            )}
          </div>
        );
      })}
    </nav>
  );
}

/** Nombre de demandes à trier (sur la page « Tri des demandes », ou sur son module fermé). */
function Count({ value }: { value: number }) {
  if (value === 0) return null;
  return (
    <span className="ml-auto rounded-full bg-primary px-2 text-xs text-primary-foreground tabular-nums">
      {value}
    </span>
  );
}
