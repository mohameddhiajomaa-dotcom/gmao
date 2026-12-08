import { useTranslation } from "react-i18next";
import type { ComponentTypeRow } from "./api";
import { formatHours } from "./format";

/** Lot 22.2 : MTBF et MTTR par type de composant, toutes machines du périmètre confondues. */
export function ComponentTypesTable({ rows }: { rows: ComponentTypeRow[] }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("kpis.noComponentType")}</p>;
  }
  return (
    <table aria-label={t("kpis.componentTypes")} className="w-full text-sm">
      <thead>
        <tr className="border-b text-left text-muted-foreground">
          <th className="py-1 pr-3 font-normal">{t("kpis.componentType")}</th>
          <th className="py-1 pr-3 text-right font-normal">{t("kpis.components")}</th>
          <th className="py-1 pr-3 text-right font-normal">{t("kpis.failures")}</th>
          <th className="py-1 pr-3 text-right font-normal">{t("kpis.operatingColumn")}</th>
          <th className="py-1 pr-3 text-right font-normal">MTBF</th>
          <th className="py-1 text-right font-normal">MTTR</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.asset_class} className="border-b last:border-0">
            <td className="py-1 pr-3">
              <span className="font-mono text-xs text-muted-foreground">{row.code}</span> {row.name}
            </td>
            <td className="py-1 pr-3 text-right tabular-nums">{row.components}</td>
            <td className="py-1 pr-3 text-right tabular-nums">{row.failures}</td>
            <td className="py-1 pr-3 text-right tabular-nums">
              {formatHours(row.operating_hours, language)}
            </td>
            <td className="py-1 pr-3 text-right tabular-nums">
              {formatHours(row.mtbf_hours, language)}
            </td>
            <td className="py-1 text-right tabular-nums">
              {formatHours(row.mttr_hours, language)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
