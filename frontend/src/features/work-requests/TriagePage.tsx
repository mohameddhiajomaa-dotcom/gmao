import { useState } from "react";
import { useTranslation } from "react-i18next";
import { FilterBar } from "@/features/filters/FilterBar";
import { useListFilter, whereOf } from "@/features/filters/list-filter";
import { api } from "@/lib/api/client";
import { useCurrentSite } from "@/lib/current-site";
import { cn } from "@/lib/utils";
import { useWorkRequests } from "./api";
import { UrgencyBadge } from "./labels";
import { TriagePanel } from "./TriagePanel";

/** Boîte de tri (SPEC 5) : DI soumises, urgentes d'abord puis les plus anciennes. */
export function TriagePage() {
  const { t } = useTranslation();
  const [site] = useCurrentSite();
  const [page, setPage] = useState(1);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const filter = useListFilter("work_requests", site);
  const { data, isPending } = useWorkRequests({
    open: true,
    site: site ?? undefined,
    page,
    where: filter.where,
  });
  const rows = data?.results ?? [];
  const selected = rows.find((row) => row.id === selectedId) ?? null;

  return (
    <div className="grid gap-4">
      <h1 className="text-2xl font-semibold">{t("workRequests.triage")}</h1>
      <FilterBar
        resource="work_requests"
        source={filter.source}
        tree={filter.tree}
        onChange={(tree) => {
          filter.setTree(tree);
          setPage(1);
        }}
        quickFields={["status", "urgency", "asset"]}
        count={t("filters.results", { count: data?.count ?? 0 })}
        preview={async (tree) => {
          const { data: rows } = await api.GET("/api/v1/work-requests/", {
            params: {
              query: { open: true, site: site ?? undefined, page_size: 1, where: whereOf(tree) },
            },
          });
          return rows?.count ?? 0;
        }}
      />
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
        <div className="grid content-start gap-2">
          {isPending ? (
            <p className="text-muted-foreground">{t("common.loading")}</p>
          ) : rows.length === 0 ? (
            <p className="text-muted-foreground">{t("workRequests.nothingToTriage")}</p>
          ) : (
            rows.map((row) => (
              <button
                key={row.id}
                type="button"
                onClick={() => setSelectedId(row.id)}
                aria-pressed={row.id === selectedId}
                className={cn(
                  "grid gap-1 rounded-lg border p-3 text-left text-sm hover:bg-accent",
                  row.id === selectedId && "border-primary bg-accent",
                )}
              >
                <span className="flex items-center justify-between gap-2">
                  <span className="font-mono text-muted-foreground">{row.code}</span>
                  <UrgencyBadge urgency={row.urgency ?? "NORMAL"} />
                </span>
                <span className="font-medium">{row.title}</span>
                <span className="text-muted-foreground">
                  {[row.asset_code, row.location_name, row.requested_by_name]
                    .filter(Boolean)
                    .join(" · ")}
                  {row.production_stopped && ` · ${t("workRequests.productionStopped")}`}
                </span>
              </button>
            ))
          )}
          {data && (data.next || data.previous) && (
            <div className="flex gap-2 text-sm">
              <button type="button" disabled={!data.previous} onClick={() => setPage(page - 1)}>
                {t("common.previous")}
              </button>
              <button type="button" disabled={!data.next} onClick={() => setPage(page + 1)}>
                {t("common.next")}
              </button>
            </div>
          )}
        </div>
        {selected ? (
          <TriagePanel
            key={selected.id}
            request={selected}
            openRequests={rows}
            onDone={() => setSelectedId(null)}
          />
        ) : (
          <p className="text-sm text-muted-foreground">{t("workRequests.pickOne")}</p>
        )}
      </div>
    </div>
  );
}
