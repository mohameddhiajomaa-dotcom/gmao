import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { isApiError } from "@/lib/api/errors";
import { usePreferences, useSavePreferences, type Preference } from "./api";

export function NotificationPreferencesPage() {
  const { t } = useTranslation();
  const { data } = usePreferences();
  if (!data) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  return <PreferencesForm initial={data} />;
}

function PreferencesForm({ initial }: { initial: Preference[] }) {
  const { t } = useTranslation();
  const [rows, setRows] = useState(initial);
  const save = useSavePreferences();

  function toggle(eventType: string, channel: "in_app" | "email", value: boolean) {
    setRows((current) =>
      current.map((row) => (row.event_type === eventType ? { ...row, [channel]: value } : row)),
    );
  }

  async function handleSave() {
    try {
      await save.mutateAsync(
        rows.map(({ event_type, in_app, email }) => ({ event_type, in_app, email })),
      );
      toast.success(t("notifications.saved"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <div className="grid max-w-2xl gap-4">
      <div>
        <h1 className="text-2xl font-semibold">{t("notifications.preferencesTitle")}</h1>
        <p className="text-sm text-muted-foreground">{t("notifications.preferencesSubtitle")}</p>
      </div>
      <div className="rounded-md border">
        <table className="w-full text-sm">
          <thead className="bg-muted/50 text-left">
            <tr>
              <th className="p-2 font-medium">{t("notifications.event")}</th>
              <th className="p-2 text-center font-medium">{t("notifications.inApp")}</th>
              <th className="p-2 text-center font-medium">{t("notifications.email")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.event_type} className="border-t">
                <td className="p-2">{row.label}</td>
                <td className="p-2 text-center">
                  <Checkbox
                    aria-label={`${t("notifications.inApp")} — ${row.label}`}
                    checked={row.in_app}
                    onCheckedChange={(checked) =>
                      toggle(row.event_type, "in_app", checked === true)
                    }
                  />
                </td>
                <td className="p-2 text-center">
                  <Checkbox
                    aria-label={`${t("notifications.email")} — ${row.label}`}
                    checked={row.email}
                    onCheckedChange={(checked) => toggle(row.event_type, "email", checked === true)}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div>
        <Button disabled={save.isPending} onClick={() => void handleSave()}>
          {t("common.save")}
        </Button>
      </div>
    </div>
  );
}
