import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { QrScanner } from "@/components/scan/QrScanner";
import { Button } from "@/components/ui/button";
import { useTerrain } from "./offline/context";
import { WorkOrderCard } from "./WorkOrderCard";

const UUID = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i;

/** Scanner (lot 26.3) : QR d'une machine → fiche allégée de l'instantané, même hors-ligne. */
export function TerrainScanPage() {
  const { t } = useTranslation();
  const { view, online } = useTerrain();
  const [open, setOpen] = useState(true);
  const [code, setCode] = useState<string | null>(null);
  const machines = view?.machines ?? [];
  const id = code ? UUID.exec(code)?.[0]?.toLowerCase() : undefined;
  const machine = code
    ? machines.find(
        (row) =>
          row.id.toLowerCase() === id || row.code.toLowerCase() === code.trim().toLowerCase(),
      )
    : undefined;
  const mine = machine ? (view?.workOrders ?? []).filter((wo) => wo.asset?.id === machine.id) : [];

  return (
    <div className="grid gap-4">
      <h1 className="text-xl font-semibold">{t("terrain.scan.title")}</h1>
      <Button size="lg" onClick={() => setOpen(true)}>
        {code ? t("terrain.scan.again") : t("terrain.scan.open")}
      </Button>
      <QrScanner
        open={open}
        title={t("terrain.scan.title")}
        onResult={(text) => {
          setCode(text);
          setOpen(false);
        }}
        onClose={() => setOpen(false)}
      />
      {code && !machine && (
        <p role="alert" className="text-sm text-destructive">
          {t("terrain.scan.unknown")}
        </p>
      )}
      {machine && (
        <section aria-label={machine.code} className="grid gap-3 rounded-lg border p-3">
          <div>
            <p className="text-lg font-semibold">
              {machine.code} — {machine.name}
            </p>
            {machine.place && <p className="text-sm text-muted-foreground">{machine.place}</p>}
          </div>
          <h2 className="text-sm font-semibold">{t("terrain.scan.myWork")}</h2>
          {mine.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("terrain.scan.noWork")}</p>
          ) : (
            mine.map((wo) => <WorkOrderCard key={wo.id} wo={wo} />)
          )}
          <Button asChild size="lg">
            <Link to="/terrain/request" search={{ asset: machine.id }}>
              {t("terrain.scan.newRequest")}
            </Link>
          </Button>
          {online && (
            <Link
              to="/assets/$assetId"
              params={{ assetId: machine.id }}
              className="text-sm underline"
            >
              {t("terrain.scan.fullSheet")}
            </Link>
          )}
        </section>
      )}
    </div>
  );
}
