import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { errorMessage } from "@/features/purchasing/messages";
import { useMe } from "@/lib/auth/session";
import { hasPerm } from "@/lib/auth/permissions";
import { cn } from "@/lib/utils";
import {
  formatValue,
  useMeasurementPoints,
  useRecordMeasurement,
  useSavePoint,
  type MeasurementPoint,
} from "./api";
import { StatusBadge } from "./labels";
import { PointDialog } from "./PointDialog";
import { SeriesChart } from "./SeriesChart";

function ReadingForm({ point }: { point: MeasurementPoint }) {
  const { t } = useTranslation();
  const record = useRecordMeasurement();
  const [value, setValue] = useState("");
  async function submit() {
    try {
      const saved = await record.mutateAsync({
        pointId: point.id,
        value: value.trim().replace(",", "."),
      });
      setValue("");
      toast.success(
        t("monitoring.reading.saved", { status: t(`monitoring.status.${saved.status}`) }),
      );
    } catch (error) {
      toast.error(errorMessage(error, t("common.unexpectedError")));
    }
  }
  return (
    <div className="flex flex-wrap items-end gap-2">
      <div className="grid gap-1">
        <Label htmlFor={`reading-${point.id}`}>{t("monitoring.reading.value")}</Label>
        <Input
          id={`reading-${point.id}`}
          inputMode="decimal"
          className="w-36"
          value={value}
          onChange={(event) => setValue(event.target.value)}
        />
      </div>
      <Button disabled={!value.trim() || record.isPending} onClick={() => void submit()}>
        {t("monitoring.reading.save")}
      </Button>
    </div>
  );
}

/** Onglet « Surveillance » de la fiche machine (lot 27.1) : points, courbe, relevé. */
export function MonitoringTab({ assetId, siteId }: { assetId: string; siteId: string }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const { data: points = [], isPending } = useMeasurementPoints({ asset: assetId });
  const [selected, setSelected] = useState<string | null>(null);
  const [editing, setEditing] = useState<MeasurementPoint | "new" | null>(null);
  const save = useSavePoint();
  const canEdit = hasPerm(me, "monitoring.change_measurementpoint", siteId);
  const canAdd = hasPerm(me, "monitoring.add_measurementpoint", siteId);
  const canRecord = hasPerm(me, "monitoring.add_measurement", siteId);
  const current = points.find((point) => point.id === selected) ?? points[0];
  return (
    <div className="grid gap-4">
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">{t("monitoring.tab.help")}</p>
        {canAdd && <Button onClick={() => setEditing("new")}>{t("monitoring.point.new")}</Button>}
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : points.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("monitoring.tab.empty")}</p>
      ) : (
        <table className="w-full text-sm" aria-label={t("monitoring.tab.points")}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-2 pr-3 font-medium">{t("monitoring.point.code")}</th>
              <th className="py-2 pr-3 font-medium">{t("monitoring.point.name")}</th>
              <th className="py-2 pr-3 font-medium">{t("monitoring.tab.last")}</th>
              <th className="py-2 pr-3 font-medium">{t("monitoring.tab.state")}</th>
              <th className="py-2 pr-3 font-medium">{t("monitoring.tab.when")}</th>
              <th className="py-2" />
            </tr>
          </thead>
          <tbody>
            {points.map((point) => (
              <tr
                key={point.id}
                aria-label={`${point.code} ${point.name}`}
                className={cn("cursor-pointer border-b", point.id === current?.id && "bg-muted/50")}
                onClick={() => setSelected(point.id)}
              >
                <td className="py-2 pr-3 font-medium">{point.code}</td>
                <td className="py-2 pr-3">{point.name}</td>
                <td className="py-2 pr-3">
                  {point.last_value == null
                    ? "—"
                    : `${formatValue(point.last_value, i18n.language)} ${point.unit_code ?? ""}`.trim()}
                </td>
                <td className="py-2 pr-3">
                  <StatusBadge status={point.last_status} />
                </td>
                <td className="py-2 pr-3 text-xs text-muted-foreground">
                  {point.last_measured_at
                    ? new Date(point.last_measured_at).toLocaleString(i18n.language, {
                        dateStyle: "short",
                        timeStyle: "short",
                      })
                    : "—"}
                </td>
                <td className="py-2 text-right">
                  {canEdit && (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={(event) => {
                        event.stopPropagation();
                        setEditing(point);
                      }}
                    >
                      {t("common.edit")}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {current && (
        <div className="grid gap-3 rounded-lg border p-3">
          <SeriesChart point={current} />
          {canRecord && <ReadingForm point={current} />}
        </div>
      )}
      {editing && (
        <PointDialog
          point={editing === "new" ? null : editing}
          onSave={(values) =>
            save.mutateAsync({
              id: editing === "new" ? undefined : editing.id,
              values: { ...values, asset: assetId },
            })
          }
          onClose={() => setEditing(null)}
        />
      )}
    </div>
  );
}
