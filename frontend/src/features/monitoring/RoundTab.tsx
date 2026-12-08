import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { errorMessage } from "@/features/purchasing/messages";
import { useMe } from "@/lib/auth/session";
import { hasPerm } from "@/lib/auth/permissions";
import { formatValue, useMeasurementPoints, useRecordRound } from "./api";
import { StatusBadge } from "./labels";

/** Tournée : les points d'un site, une valeur par ligne, envoyés en une fois. */
export function RoundTab() {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const sites = (me?.sites ?? []).filter((site) =>
    hasPerm(me, "monitoring.add_measurement", site.id),
  );
  const [site, setSite] = useState("");
  const { data: points = [] } = useMeasurementPoints({ site }, Boolean(site));
  const [values, setValues] = useState<Record<string, string>>({});
  const save = useRecordRound();
  const rows = points
    .filter((point) => point.is_active)
    .map((point) => ({ point: point.id, value: (values[point.id] ?? "").trim() }))
    .filter((row) => row.value);

  async function submit() {
    try {
      const result = await save.mutateAsync({ site, rows });
      setValues({});
      toast.success(t("monitoring.round.saved", { count: result.created }));
    } catch (error) {
      toast.error(errorMessage(error, t("common.unexpectedError")));
    }
  }

  return (
    <div className="grid gap-3">
      <div className="grid max-w-xs gap-1">
        <Label htmlFor="round-site">{t("monitoring.round.site")}</Label>
        <NativeSelect
          id="round-site"
          value={site}
          onChange={(event) => setSite(event.target.value)}
        >
          <NativeSelectOption value="">{t("monitoring.round.chooseSite")}</NativeSelectOption>
          {sites.map((row) => (
            <NativeSelectOption key={row.id} value={row.id}>
              {row.code} — {row.name}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </div>
      {site && (
        <>
          <table className="w-full max-w-4xl text-sm" aria-label={t("monitoring.round.title")}>
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="py-2 pr-3 font-medium">{t("monitoring.alerts.machine")}</th>
                <th className="py-2 pr-3 font-medium">{t("monitoring.alerts.point")}</th>
                <th className="py-2 pr-3 font-medium">{t("monitoring.tab.last")}</th>
                <th className="py-2 font-medium">{t("monitoring.round.value")}</th>
              </tr>
            </thead>
            <tbody>
              {points
                .filter((point) => point.is_active)
                .map((point) => (
                  <tr key={point.id} className="border-b">
                    <td className="py-2 pr-3">{point.asset_code}</td>
                    <td className="py-2 pr-3">
                      {point.code} · {point.name}
                    </td>
                    <td className="py-2 pr-3">
                      {formatValue(point.last_value, i18n.language)} {point.unit_code ?? ""}{" "}
                      <StatusBadge status={point.last_status} />
                    </td>
                    <td className="py-2">
                      <Input
                        inputMode="decimal"
                        className="w-28"
                        aria-label={t("monitoring.round.valueFor", {
                          point: point.code,
                          asset: point.asset_code,
                        })}
                        value={values[point.id] ?? ""}
                        onChange={(event) =>
                          setValues((current) => ({ ...current, [point.id]: event.target.value }))
                        }
                      />
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
          <div>
            <Button disabled={rows.length === 0 || save.isPending} onClick={() => void submit()}>
              {t("monitoring.round.save")}
            </Button>
          </div>
        </>
      )}
    </div>
  );
}
