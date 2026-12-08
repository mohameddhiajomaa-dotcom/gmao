import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useIncidents, type IncidentStatus } from "./api";
import { IncidentsTable } from "./IncidentViews";

/** Sécurité › Incidents (lot 23.2) : ouverts, analysés, clos ; fiche : analyse et clôture. */
export function IncidentsPage() {
  const { t } = useTranslation();
  const [status, setStatus] = useState<IncidentStatus | "">("OPEN");
  const { data, isPending } = useIncidents({ status });
  return (
    <div className="grid gap-4">
      <div className="grid gap-1">
        <h1 className="text-2xl font-semibold">{t("incidents.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("incidents.subtitle")}</p>
      </div>
      <Tabs value={status} onValueChange={(value) => setStatus(value as IncidentStatus | "")}>
        <TabsList>
          {(["OPEN", "ANALYSED", "CLOSED", ""] as const).map((value) => (
            <TabsTrigger key={value || "all"} value={value}>
              {value ? t(`incidents.statuses.${value}`) : t("incidents.all")}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : (
        <IncidentsTable rows={data?.results ?? []} label={t("incidents.title")} />
      )}
    </div>
  );
}
