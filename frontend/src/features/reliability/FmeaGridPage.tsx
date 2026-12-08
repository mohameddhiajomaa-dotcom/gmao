import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorMessage } from "@/features/purchasing/messages";
import { useOrgPermission } from "@/lib/auth/permissions";
import { useFmeaGrid, useSaveFmeaGrid, type FmeaGrid } from "./api";
import { BAND_TONE } from "./format";

type ScaleKey = "severity_scale" | "occurrence_scale" | "detection_scale";
const SCALES: ScaleKey[] = ["severity_scale", "occurrence_scale", "detection_scale"];

/** Administration › Grille AMDEC (lot 22.1) : échelles G, F, D et seuils de C. */
export function FmeaGridPage() {
  const { t } = useTranslation();
  const { data: grid, isPending } = useFmeaGrid();
  if (isPending || !grid)
    return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  return <GridForm key={JSON.stringify(grid)} grid={grid} />;
}

function GridForm({ grid }: { grid: FmeaGrid }) {
  const { t } = useTranslation();
  const canEdit = useOrgPermission("reliability.change_fmeagrid");
  const save = useSaveFmeaGrid();
  const [draft, setDraft] = useState<FmeaGrid>(grid);
  const max =
    draft.severity_scale.length * draft.occurrence_scale.length * draft.detection_scale.length;

  function setLevel(key: ScaleKey, index: number, patch: { label?: string; description?: string }) {
    setDraft((current) => ({
      ...current,
      [key]: current[key].map((row, position) => (position === index ? { ...row, ...patch } : row)),
    }));
  }

  function resize(key: ScaleKey, delta: number) {
    setDraft((current) => {
      const rows = current[key];
      const next =
        delta > 0
          ? [...rows, { level: rows.length + 1, label: `${rows.length + 1}`, description: "" }]
          : rows.slice(0, -1);
      return { ...current, [key]: next };
    });
  }

  async function submit() {
    try {
      await save.mutateAsync(draft);
      toast.success(t("reliability.grid.saved"));
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <div className="grid gap-6">
      <div className="grid gap-1">
        <h1 className="text-2xl font-semibold">{t("reliability.grid.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("reliability.grid.subtitle")}</p>
      </div>
      <div className="grid gap-6 lg:grid-cols-3">
        {SCALES.map((key) => (
          <section key={key} className="grid content-start gap-2 rounded-md border p-3">
            <h2 className="font-semibold">{t(`reliability.grid.scales.${key}`)}</h2>
            {draft[key].map((row, index) => (
              <div key={row.level} className="grid gap-1">
                <Field id={`${key}-${row.level}`} label={`${row.level}`}>
                  <Input
                    id={`${key}-${row.level}`}
                    value={row.label}
                    disabled={!canEdit}
                    onChange={(event) => setLevel(key, index, { label: event.target.value })}
                  />
                </Field>
                <Input
                  aria-label={t("reliability.grid.descriptionOf", { level: row.level })}
                  value={row.description ?? ""}
                  disabled={!canEdit}
                  className="text-xs"
                  onChange={(event) => setLevel(key, index, { description: event.target.value })}
                />
              </div>
            ))}
            {canEdit && (
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={draft[key].length >= 10}
                  onClick={() => resize(key, 1)}
                >
                  {t("reliability.grid.addLevel")}
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={draft[key].length <= 2}
                  onClick={() => resize(key, -1)}
                >
                  {t("reliability.grid.removeLevel")}
                </Button>
              </div>
            )}
          </section>
        ))}
      </div>
      <section className="grid gap-3">
        <div className="flex flex-wrap items-end gap-4">
          <Field id="grid-acceptable" label={t("reliability.grid.acceptable")}>
            <Input
              id="grid-acceptable"
              type="number"
              className="w-28"
              value={draft.acceptable_threshold}
              disabled={!canEdit}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  acceptable_threshold: Number(event.target.value),
                }))
              }
            />
          </Field>
          <Field id="grid-critical" label={t("reliability.grid.critical")}>
            <Input
              id="grid-critical"
              type="number"
              className="w-28"
              value={draft.critical_threshold}
              disabled={!canEdit}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  critical_threshold: Number(event.target.value),
                }))
              }
            />
          </Field>
          <p className="pb-2 text-sm">{t("reliability.grid.max", { max })}</p>
        </div>
        <div className="flex flex-wrap gap-2 text-sm">
          <span className={`rounded px-2 py-1 ${BAND_TONE.OK}`}>
            {t("reliability.grid.bandOk", { below: draft.acceptable_threshold })}
          </span>
          <span className={`rounded px-2 py-1 ${BAND_TONE.WATCH}`}>
            {t("reliability.grid.bandWatch", {
              from: draft.acceptable_threshold,
              below: draft.critical_threshold,
            })}
          </span>
          <span className={`rounded px-2 py-1 ${BAND_TONE.CRITICAL}`}>
            {t("reliability.grid.bandCritical", { from: draft.critical_threshold })}
          </span>
        </div>
      </section>
      {canEdit && (
        <div>
          <Button disabled={save.isPending} onClick={() => void submit()}>
            {t("common.save")}
          </Button>
        </div>
      )}
    </div>
  );
}
