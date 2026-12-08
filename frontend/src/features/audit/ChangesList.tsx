import { useTranslation } from "react-i18next";
import { useMe } from "@/lib/auth/session";
import type { AuditEntry } from "./api";
import { readable } from "./readable";

type Change = AuditEntry["changes"][number];

function useLocale() {
  const { i18n } = useTranslation();
  const { data: me } = useMe();
  return {
    language: i18n.resolvedLanguage ?? "fr",
    timeZone: me?.organisation?.timezone ?? "Africa/Tunis",
  };
}

/** Une ligne par champ modifié : « libellé : avant → après » (journal d'audit). */
export function ChangesList({ changes }: { changes: AuditEntry["changes"] }) {
  const { language, timeZone } = useLocale();
  if (changes.length === 0) return null;
  return (
    <ul className="grid gap-0.5 text-xs">
      {changes.map((change) => (
        <li key={change.field}>
          {`${change.label} : ${readable(change, "old", language, timeZone)} → ${readable(change, "new", language, timeZone)}`}
        </li>
      ))}
    </ul>
  );
}

/** Tableau Champ / Avant / Après d'une entrée d'historique. */
export function ChangesTable({ changes, action }: { changes: Change[]; action: string }) {
  const { t } = useTranslation();
  const { language, timeZone } = useLocale();
  if (changes.length === 0) return null;
  const created = action === "CREATE";
  return (
    <table className="mt-2 w-full text-sm" aria-label={t("audit.changes")}>
      <thead>
        <tr className="border-b text-left text-xs text-muted-foreground">
          <th className="py-1 pr-3 font-medium">{t("audit.field")}</th>
          {!created && <th className="py-1 pr-3 font-medium">{t("audit.before")}</th>}
          <th className="py-1 font-medium">{created ? t("audit.value") : t("audit.after")}</th>
        </tr>
      </thead>
      <tbody>
        {changes.map((change) => (
          <tr key={change.field} className="border-b last:border-0 align-top">
            <td className="py-1 pr-3 text-muted-foreground first-letter:uppercase">
              {change.label}
            </td>
            {!created && (
              <td className="py-1 pr-3 break-words text-muted-foreground line-through decoration-muted-foreground/40">
                {readable(change, "old", language, timeZone)}
              </td>
            )}
            <td className="py-1 break-words font-medium">
              {readable(change, "new", language, timeZone)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
