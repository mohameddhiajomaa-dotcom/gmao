import { useNavigate } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { AlertsTab } from "./AlertsTab";
import { ImportTab } from "./ImportTab";
import { RoundTab } from "./RoundTab";

export type MonitoringSearch = { tab?: "alerts" | "round" | "import"; alert?: string };

/** Surveillance (lot 27.1, SPEC 13) : alertes, tournée de relevés, import CSV. */
export function MonitoringPage({ search }: { search: MonitoringSearch }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const tab = search.tab ?? "alerts";
  return (
    <div className="grid gap-4">
      <div className="grid gap-1">
        <h1 className="text-2xl font-semibold">{t("monitoring.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("monitoring.help")}</p>
      </div>
      <Tabs
        value={tab}
        onValueChange={(value) =>
          void navigate({ to: "/monitoring", search: { tab: value as MonitoringSearch["tab"] } })
        }
      >
        <TabsList>
          <TabsTrigger value="alerts">{t("monitoring.tabs.alerts")}</TabsTrigger>
          <TabsTrigger value="round">{t("monitoring.tabs.round")}</TabsTrigger>
          <TabsTrigger value="import">{t("monitoring.tabs.import")}</TabsTrigger>
        </TabsList>
        <TabsContent value="alerts" className="pt-4">
          <AlertsTab />
        </TabsContent>
        <TabsContent value="round" className="pt-4">
          <RoundTab />
        </TabsContent>
        <TabsContent value="import" className="pt-4">
          <ImportTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}
