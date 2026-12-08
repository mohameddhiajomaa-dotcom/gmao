import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useCurrentSite } from "@/lib/current-site";
import { cn } from "@/lib/utils";
import { BAND_TONE, useHealthMatrix, type HealthBand, type HealthMachine } from "./api";
import { HealthBadge } from "./HealthBadge";

const CRITICALITIES = ["A", "B", "C"] as const;
const BANDS: HealthBand[] = ["CRITICAL", "WATCH", "GOOD"];

type Cell = { criticality: string; band: HealthBand };

/** Le serveur compte une criticité vide en C : la liste fait de même. */
function criticalityOf(machine: HealthMachine) {
  return machine.criticality || "C";
}

/** Santé des machines (lot 28.2, SPEC 13) : matrice Santé × Criticité et machines d'une case. */
export function HealthPage() {
  const { t } = useTranslation();
  const [site] = useCurrentSite();
  const { data, isPending, isError } = useHealthMatrix(site);
  const [selected, setSelected] = useState<Cell | null>(null);
  const cellLabel = (cell: Cell) =>
    t("health.matrix.cell", {
      criticality: cell.criticality,
      band: t(`health.bands.${cell.band}`),
    });
  const machines = selected
    ? (data?.machines ?? []).filter(
        (machine) =>
          criticalityOf(machine) === selected.criticality && machine.band === selected.band,
      )
    : [];
  return (
    <div className="grid gap-4">
      <div className="grid gap-1">
        <h1 className="text-2xl font-semibold">{t("health.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("health.help")}</p>
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : isError || !data ? (
        <p className="text-sm text-destructive">{t("health.error")}</p>
      ) : (
        <>
          <div className="overflow-x-auto">
            <table
              aria-label={t("health.matrix.title")}
              className="w-full max-w-3xl border-separate border-spacing-2 text-sm"
            >
              <thead>
                <tr>
                  <th scope="col" className="text-left font-medium text-muted-foreground">
                    {t("health.matrix.criticality")}
                  </th>
                  {BANDS.map((band) => (
                    <th key={band} scope="col" className="text-left font-medium">
                      {t(`health.bands.${band}`)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {CRITICALITIES.map((criticality) => (
                  <tr key={criticality}>
                    <th scope="row" className="text-left font-semibold">
                      {criticality}
                    </th>
                    {BANDS.map((band) => {
                      const cell = data.cells.find(
                        (row) => row.criticality === criticality && row.band === band,
                      );
                      const count = cell?.count ?? 0;
                      const active =
                        selected?.criticality === criticality && selected?.band === band;
                      return (
                        <td key={band}>
                          <button
                            type="button"
                            aria-label={`${cellLabel({ criticality, band })} : ${count}`}
                            aria-pressed={active}
                            data-priority={String(Boolean(cell?.priority))}
                            onClick={() => setSelected({ criticality, band })}
                            className={cn(
                              "grid h-16 w-full place-items-center rounded-lg text-2xl font-bold tabular-nums",
                              BAND_TONE[band],
                              cell?.priority && "ring-2 ring-red-600/60",
                              active && "outline-2 outline-offset-2 outline-primary",
                              count === 0 && "opacity-50",
                            )}
                          >
                            {count}
                          </button>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="text-xs text-muted-foreground">{t("health.matrix.priorityHint")}</p>
          </div>
          {selected ? (
            <section aria-labelledby="health-cell" className="grid gap-2">
              <h2 id="health-cell" className="font-semibold">
                {cellLabel(selected)}
              </h2>
              {machines.length === 0 ? (
                <p className="text-sm text-muted-foreground">{t("health.matrix.empty")}</p>
              ) : (
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-left text-muted-foreground">
                      <th className="py-1 pr-2 font-medium">{t("health.list.code")}</th>
                      <th className="py-1 pr-2 font-medium">{t("health.list.name")}</th>
                      <th className="py-1 pr-2 font-medium">{t("health.list.site")}</th>
                      <th className="py-1 pr-2 font-medium">{t("health.list.score")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {machines.map((machine) => (
                      <tr key={machine.id} className="border-b last:border-0">
                        <td className="py-1 pr-2 font-mono">
                          <Link
                            to="/assets/$assetId"
                            params={{ assetId: machine.id }}
                            search={{ tab: "health" }}
                            className="text-primary underline-offset-2 hover:underline"
                          >
                            {machine.code}
                          </Link>
                        </td>
                        <td className="py-1 pr-2">{machine.name}</td>
                        <td className="py-1 pr-2">{machine.site_code}</td>
                        <td className="py-1 pr-2">
                          <span className="flex items-center gap-1">
                            {machine.previous_score !== null &&
                              machine.previous_score !== undefined && (
                                <span
                                  className="text-muted-foreground tabular-nums"
                                  title={t("health.list.previous")}
                                >
                                  {machine.previous_score} →{" "}
                                </span>
                              )}
                            <HealthBadge score={machine.score} band={machine.band} />
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
          ) : (
            <p className="text-sm text-muted-foreground">{t("health.matrix.choose")}</p>
          )}
        </>
      )}
    </div>
  );
}
