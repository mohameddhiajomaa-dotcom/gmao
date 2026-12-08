import { useRouterState } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { SectionNav } from "@/components/page/SectionNav";
import { useMe } from "@/lib/auth/session";
import { locate, visibleModules } from "./modules";

/** Barre de module (refonte 1, E84) : fil d'Ariane « Module › Page » et onglets des pages
 *  sœurs visibles, posés par la coquille au-dessus de chaque page d'un module. Machines et Santé,
 *  Emplacements, Plan d'usine et Carte des sites deviennent ainsi des onglets voisins. */
export function ModuleNav() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const pathname = useRouterState({ select: (state) => state.location.pathname });
  const here = locate(pathname, visibleModules(me));
  if (!here || here.module.pages.length < 2) return null;
  const { module, page } = here;
  // Administration : les onglets du groupe de la page courante.
  const pages = page.group ? module.pages.filter((row) => row.group === page.group) : module.pages;
  const trail = [
    t(module.labelKey),
    ...(page.group ? [t(`nav.adminGroups.${page.group}`)] : []),
    t(page.labelKey),
  ];
  return (
    <div className="mb-5 grid gap-2">
      <nav aria-label={t("nav.breadcrumb")}>
        <ol className="flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
          <li className="flex items-center gap-1.5">
            <module.icon className="size-3.5" aria-hidden />
          </li>
          {trail.map((label, index) => (
            <li key={`${index}-${label}`} className="flex items-center gap-1">
              {index > 0 && <span aria-hidden>›</span>}
              <span
                className={index === trail.length - 1 ? "font-medium text-foreground" : undefined}
              >
                {label}
              </span>
            </li>
          ))}
        </ol>
      </nav>
      {pages.length > 1 && (
        <div className="overflow-x-auto">
          <SectionNav
            label={t(module.labelKey)}
            items={pages.map((row) => ({ to: row.to, label: t(row.labelKey) }))}
          />
        </div>
      )}
    </div>
  );
}
