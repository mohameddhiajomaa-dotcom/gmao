import { useTranslation } from "react-i18next";
import { formatDay } from "@/lib/format";
import { useAssetQualifications } from "./api";

/** Fiche machine › Intervenants formés (SPEC 9.4 : qui est formé et autorisé sur la machine). */
export function AssetQualificationsTab({ assetId }: { assetId: string }) {
  const { t, i18n } = useTranslation();
  const { data: rows = [], isPending } = useAssetQualifications(assetId);
  if (isPending) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("skills.noQualified")}</p>;
  }
  return (
    <table aria-label={t("skills.qualified")} className="w-full max-w-3xl text-sm">
      <thead>
        <tr className="border-b text-left text-muted-foreground">
          <th className="p-2 font-normal">{t("skills.person")}</th>
          <th className="p-2 font-normal">{t("skills.qualificationLevel")}</th>
          <th className="p-2 font-normal">{t("skills.trainedOn")}</th>
          <th className="p-2 font-normal">{t("skills.validUntilLabel")}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.id} className="border-b last:border-0">
            <td className="p-2">{row.employee_name}</td>
            <td className="p-2">{t(`skills.qualificationLevels.${row.level}`)}</td>
            <td className="p-2">{formatDay(row.trained_on, i18n.language)}</td>
            <td className="p-2">
              {row.valid_until ? formatDay(row.valid_until, i18n.language) : "—"}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
