import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useMe } from "@/lib/auth/session";
import { useHistory, type AuditEntry, type HistoryResource } from "./api";
import { ChangesTable } from "./ChangesList";

type Props = { resource: HistoryResource; id: string };
const ACTIONS = ["CREATE", "UPDATE", "DELETE"] as const;
const PAGE_SIZE = 25;
const DOT: Record<string, string> = {
  CREATE: "bg-emerald-500",
  UPDATE: "bg-sky-500",
  DELETE: "bg-red-500",
};

function dayKey(value: string, timeZone: string) {
  return new Intl.DateTimeFormat("en-CA", { timeZone }).format(new Date(value));
}

/** Historique d'un objet en frise, du plus récent au plus ancien, regroupé par jour : qui,
 * quand, quoi (Champ / Avant / Après avec des valeurs lisibles) ; filtre par action. */
export function HistoryList({ resource, id }: Props) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [page, setPage] = useState(1);
  const [action, setAction] = useState("");
  const { data, isPending } = useHistory(resource, id, page);
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const language = i18n.resolvedLanguage ?? "fr";

  if (isPending) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  if (!data || data.results.length === 0)
    return <p className="text-sm text-muted-foreground">{t("audit.noHistory")}</p>;

  const entries = data.results.filter((entry) => !action || entry.action === action);
  const days: { key: string; label: string; entries: AuditEntry[] }[] = [];
  for (const entry of entries) {
    const key = dayKey(entry.timestamp, timeZone);
    let day = days.at(-1);
    if (!day || day.key !== key) {
      day = {
        key,
        label: new Intl.DateTimeFormat(language, { dateStyle: "full", timeZone }).format(
          new Date(entry.timestamp),
        ),
        entries: [],
      };
      days.push(day);
    }
    day.entries.push(entry);
  }
  const pages = Math.max(1, Math.ceil(data.count / PAGE_SIZE));
  const time = new Intl.DateTimeFormat(language, { timeStyle: "short", timeZone });

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="grid gap-1">
          <Label htmlFor={`history-action-${id}`}>{t("audit.action")}</Label>
          <NativeSelect
            id={`history-action-${id}`}
            value={action}
            onChange={(event) => setAction(event.target.value)}
          >
            <NativeSelectOption value="">{t("audit.allActions")}</NativeSelectOption>
            {ACTIONS.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`audit.actions.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        {pages > 1 && (
          <div className="flex items-center gap-2 text-sm">
            <Button
              size="sm"
              variant="outline"
              aria-label={t("common.previous")}
              disabled={!data.previous}
              onClick={() => setPage((current) => current - 1)}
            >
              ‹
            </Button>
            <span className="tabular-nums">{t("audit.page", { page, pages })}</span>
            <Button
              size="sm"
              variant="outline"
              aria-label={t("common.next")}
              disabled={!data.next}
              onClick={() => setPage((current) => current + 1)}
            >
              ›
            </Button>
          </div>
        )}
      </div>
      {days.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("audit.noneForAction")}</p>
      ) : (
        days.map((day) => (
          <section key={day.key} aria-label={day.label} className="grid gap-2">
            <h3 className="flex items-center gap-3 text-sm font-semibold first-letter:uppercase">
              <span className="first-letter:uppercase">{day.label}</span>
              <span className="h-px flex-1 bg-border" />
            </h3>
            <ol className="grid gap-3 border-l pl-4">
              {day.entries.map((entry) => (
                <li key={entry.id} className="relative">
                  <span
                    aria-hidden
                    className={`absolute -left-[1.3rem] top-1.5 size-2.5 rounded-full ring-2 ring-background ${DOT[entry.action] ?? "bg-muted-foreground"}`}
                  />
                  <div className="flex flex-wrap items-baseline gap-x-2 text-sm">
                    <span className="font-medium">{t(`audit.actions.${entry.action}`)}</span>
                    <span className="text-muted-foreground">
                      {time.format(new Date(entry.timestamp))} ·{" "}
                      {entry.actor?.full_name ?? t("audit.system")}
                    </span>
                  </div>
                  <ChangesTable changes={entry.changes} action={entry.action} />
                </li>
              ))}
            </ol>
          </section>
        ))
      )}
    </div>
  );
}
