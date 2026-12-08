import { Link, useSearch } from "@tanstack/react-router";
import { ChevronDown, ChevronRight } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useDepartments } from "@/features/people-settings/api";
import { cn } from "@/lib/utils";
import { useCurrentSite } from "@/lib/current-site";
import { useOrgChart, type OrgChartNode } from "./api";

const reportsOf = (node: OrgChartNode) => node.reports as unknown as OrgChartNode[];

function count(nodes: OrgChartNode[]): number {
  return nodes.reduce((total, node) => total + 1 + count(reportsOf(node)), 0);
}

function managers(nodes: OrgChartNode[]): string[] {
  return nodes.flatMap((node) =>
    reportsOf(node).length > 0 ? [node.id, ...managers(reportsOf(node))] : [],
  );
}

/** Organigramme par responsable hiérarchique (SPEC 9.2), du site courant. */
export function OrgChartPage() {
  const { t } = useTranslation();
  const [site] = useCurrentSite();
  const [department, setDepartment] = useState("");
  const [includeInactive, setIncludeInactive] = useState(false);
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  // Bloc 2.2 : « Voir dans l'organigramme » depuis une fiche met la personne en évidence.
  const { focus } = useSearch({ strict: false }) as { focus?: string };
  const { data: departments = [] } = useDepartments();
  const { data: roots = [], isPending } = useOrgChart({
    site: site ?? undefined,
    department: department || undefined,
    includeInactive,
  });
  const toggle = (id: string) =>
    setCollapsed((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("orgChart.title")}</h1>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => setCollapsed(new Set(managers(roots)))}>
            {t("orgChart.collapseAll")}
          </Button>
          <Button variant="outline" onClick={() => setCollapsed(new Set())}>
            {t("orgChart.expandAll")}
          </Button>
        </div>
      </div>
      <div className="flex flex-wrap items-end gap-4">
        <Field id="org-chart-department" label={t("orgChart.department")}>
          <NativeSelect
            id="org-chart-department"
            className="w-64"
            value={department}
            onChange={(event) => setDepartment(event.target.value)}
          >
            <NativeSelectOption value="">{t("orgChart.allDepartments")}</NativeSelectOption>
            {departments.map((row) => (
              <NativeSelectOption key={row.id} value={row.id}>
                {row.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <div className="flex items-center gap-2 pb-2">
          <Checkbox
            id="org-chart-inactive"
            checked={includeInactive}
            onCheckedChange={(checked) => setIncludeInactive(checked === true)}
          />
          <Label htmlFor="org-chart-inactive">{t("orgChart.showInactive")}</Label>
        </div>
        <p className="pb-2 text-sm text-muted-foreground">
          {t("orgChart.count", { count: count(roots) })}
        </p>
      </div>
      {isPending ? (
        <p className="text-muted-foreground">{t("common.loading")}</p>
      ) : roots.length === 0 ? (
        <p className="text-muted-foreground">{t("orgChart.empty")}</p>
      ) : (
        <OrgLevel nodes={roots} collapsed={collapsed} onToggle={toggle} focus={focus} />
      )}
    </div>
  );
}

function OrgLevel({
  nodes,
  collapsed,
  onToggle,
  focus,
  nested = false,
}: {
  nodes: OrgChartNode[];
  collapsed: Set<string>;
  onToggle: (id: string) => void;
  focus?: string;
  nested?: boolean;
}) {
  return (
    <ul className={cn("grid gap-2", nested && "ml-6 border-l pl-4")}>
      {nodes.map((node) => (
        <OrgCard
          key={node.id}
          node={node}
          collapsed={collapsed}
          onToggle={onToggle}
          focus={focus}
        />
      ))}
    </ul>
  );
}

function OrgCard({
  node,
  collapsed,
  onToggle,
  focus,
}: {
  node: OrgChartNode;
  collapsed: Set<string>;
  onToggle: (id: string) => void;
  focus?: string;
}) {
  const { t } = useTranslation();
  const reports = reportsOf(node);
  const open = !collapsed.has(node.id);
  const inactive = node.status === "INACTIVE";
  const focused = focus === node.id;
  const card = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (focused) card.current?.scrollIntoView?.({ block: "center" });
  }, [focused]);
  return (
    <li className="grid gap-2">
      <div
        ref={card}
        aria-current={focused ? "true" : undefined}
        className={cn(
          "flex max-w-md items-start gap-2 rounded-md border bg-card p-3",
          inactive && "opacity-60",
          focused && "ring-2 ring-primary",
        )}
      >
        {reports.length > 0 ? (
          <Button
            variant="ghost"
            size="icon"
            className="size-6 shrink-0"
            aria-expanded={open}
            aria-label={t(open ? "orgChart.collapse" : "orgChart.expand", {
              name: node.full_name,
            })}
            onClick={() => onToggle(node.id)}
          >
            {open ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}
          </Button>
        ) : (
          <span className="size-6 shrink-0" aria-hidden />
        )}
        <div className="grid gap-1">
          <Link
            to="/employees/$employeeId"
            params={{ employeeId: node.id }}
            className="font-medium underline-offset-4 hover:underline"
          >
            {node.full_name}
          </Link>
          <p className="text-sm text-muted-foreground">
            {[node.job_title_name, node.team_name].filter(Boolean).join(" · ")}
          </p>
          <div className="flex flex-wrap gap-1">
            {node.is_external && (
              <Badge variant="outline">{t("employees.contracts.SUBCONTRACTOR")}</Badge>
            )}
            {inactive && <Badge variant="secondary">{t("employees.statuses.INACTIVE")}</Badge>}
            {reports.length > 0 && (
              <span className="text-xs text-muted-foreground">
                {t("orgChart.reports", { count: reports.length })}
              </span>
            )}
          </div>
        </div>
      </div>
      {open && reports.length > 0 && (
        <OrgLevel nodes={reports} collapsed={collapsed} onToggle={onToggle} focus={focus} nested />
      )}
    </li>
  );
}
