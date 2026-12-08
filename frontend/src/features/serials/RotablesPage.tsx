import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { PageHeader } from "@/components/page/PageHeader";
import { StatTiles } from "@/components/page/StatTiles";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { usePermission } from "@/lib/auth/permissions";
import {
  SERIAL_STATES,
  useSerialSummary,
  useSerialUnits,
  type SerialState,
  type SerialUnit,
} from "./api";
import { SendToRepairDialog } from "./RepairDialogs";
import { RepairsTable } from "./RepairsTable";
import { useRepairs } from "./repairs-api";
import { SerialStateBadge } from "./labels";

const SENDABLE: SerialState[] = ["REMOVED", "IN_STOCK"];

function UnitsTab() {
  const { t } = useTranslation();
  const canSend = usePermission("work.add_componentrepair");
  const [state, setState] = useState<SerialState>("REMOVED");
  const [search, setSearch] = useState("");
  const [sending, setSending] = useState<SerialUnit | null>(null);
  const { data: summary = [] } = useSerialSummary({ search });
  const { data, isPending } = useSerialUnits({ state: [state], search, pageSize: 200 });
  const count = (value: SerialState) => summary.find((row) => row.state === value)?.count ?? 0;
  const units = data?.results ?? [];
  return (
    <div className="grid gap-4">
      <StatTiles
        tiles={SERIAL_STATES.map((value) => ({
          id: value,
          label: t(`serials.states.${value}`),
          value: count(value),
          active: state === value,
          tone: value === "REMOVED" || value === "MISSING" ? "orange" : "default",
          onClick: () => setState(value),
        }))}
      />
      <div className="max-w-sm">
        <Input
          aria-label={t("rotables.search")}
          placeholder={t("rotables.search")}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : units.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("serials.noUnit")}</p>
      ) : (
        <table className="w-full text-sm" aria-label={t("rotables.units")}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-2 pr-3 font-medium">{t("serials.number")}</th>
              <th className="py-2 pr-3 font-medium">{t("stock.item")}</th>
              <th className="py-2 pr-3 font-medium">{t("serials.state")}</th>
              <th className="py-2 pr-3 font-medium">{t("serials.where")}</th>
              <th className="py-2 pr-3 text-right font-medium">{t("serials.usageSinceRepair")}</th>
              <th className="py-2 font-medium">
                <span className="sr-only">{t("rotables.actions")}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {units.map((unit) => (
              <tr key={unit.id} className="border-b">
                <td className="py-2 pr-3">
                  <Link
                    to="/stock/serial-units/$unitId"
                    params={{ unitId: unit.id }}
                    className="font-mono underline-offset-2 hover:underline"
                  >
                    {unit.serial_number}
                  </Link>
                </td>
                <td className="py-2 pr-3">
                  <span className="font-mono">{unit.item_code}</span> {unit.item_name}
                </td>
                <td className="py-2 pr-3">
                  <SerialStateBadge state={unit.state} label={unit.state_display} />
                </td>
                <td className="py-2 pr-3">
                  {unit.warehouse_code ??
                    (unit.component_code
                      ? `${unit.component_code} (${unit.machine_code})`
                      : (unit.site_code ?? "—"))}
                </td>
                <td className="py-2 pr-3 text-right tabular-nums">
                  {Number(unit.usage_since_repair).toLocaleString()}
                </td>
                <td className="py-2 text-right">
                  {canSend && SENDABLE.includes(unit.state) && (
                    <Button size="sm" variant="outline" onClick={() => setSending(unit)}>
                      {t("repairs.send")}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {sending && <SendToRepairDialog unit={sending} onClose={() => setSending(null)} />}
    </div>
  );
}

function RepairsTab() {
  const { t } = useTranslation();
  const [view, setView] = useState<"open" | "overdue" | "closed">("open");
  const { data, isPending } = useRepairs(
    view === "closed"
      ? { status: ["CLOSED", "CANCELLED"] }
      : view === "overdue"
        ? { status: ["IN_REPAIR"], overdue: true }
        : { status: ["IN_REPAIR"] },
  );
  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap gap-2" role="group" aria-label={t("repairs.filter")}>
        {(["open", "overdue", "closed"] as const).map((value) => (
          <Button
            key={value}
            size="sm"
            variant={view === value ? "default" : "outline"}
            aria-pressed={view === value}
            onClick={() => setView(value)}
          >
            {t(`repairs.views.${value}`)}
          </Button>
        ))}
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : (
        <RepairsTable repairs={data?.results ?? []} />
      )}
    </div>
  );
}

/** Page « Rotables » (lot 20.2) : unités sérialisées par état, réparations. */
export function RotablesPage() {
  const { t } = useTranslation();
  const canSeeRepairs = usePermission("work.view_componentrepair");
  const [tab, setTab] = useState("units");
  return (
    <div className="grid gap-4">
      <PageHeader title={t("rotables.title")} description={t("rotables.subtitle")}></PageHeader>
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="units">{t("rotables.units")}</TabsTrigger>
          {canSeeRepairs && <TabsTrigger value="repairs">{t("repairs.title")}</TabsTrigger>}
        </TabsList>
        <TabsContent value="units" className="pt-4">
          <UnitsTab />
        </TabsContent>
        {canSeeRepairs && (
          <TabsContent value="repairs" className="pt-4">
            <RepairsTab />
          </TabsContent>
        )}
      </Tabs>
    </div>
  );
}
