import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { errorMessage } from "@/features/purchasing/messages";
import {
  useReplenishmentSettings,
  useSaveReplenishmentSettings,
  type ReplenishmentSettings,
} from "./replenishment-api";

const CRITICALITIES = ["VITAL", "IMPORTANT", "STANDARD"] as const;
type Criticality = (typeof CRITICALITIES)[number];
const SIMPLE = [
  "ordering_cost",
  "poisson_max_mean",
  "calendar_period_days",
  "jit_margin_days",
] as const;

const number = (value: string) => Number(value.trim().replace(",", "."));
const percent = (value: number) => String(Math.round(value * 1000) / 10).replace(".", ",");

/** Paramètres du réapprovisionnement (organisation) : taux de service et délai par défaut selon
 * la criticité, coûts de passation et de possession, seuil de Poisson, période calendaire,
 * marge du juste-à-temps. */
export function ReplenishmentSettingsPage() {
  const { t } = useTranslation();
  const { data } = useReplenishmentSettings();
  if (!data) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  return <SettingsForm key={JSON.stringify(data)} data={data} />;
}

function SettingsForm({ data }: { data: ReplenishmentSettings }) {
  const { t } = useTranslation();
  const save = useSaveReplenishmentSettings();
  const [levels, setLevels] = useState<Record<Criticality, string>>(
    Object.fromEntries(
      CRITICALITIES.map((code) => [code, percent(data.service_levels[code])]),
    ) as Record<Criticality, string>,
  );
  const [leads, setLeads] = useState<Record<Criticality, string>>(
    Object.fromEntries(
      CRITICALITIES.map((code) => [code, String(data.default_lead_days[code])]),
    ) as Record<Criticality, string>,
  );
  const [holding, setHolding] = useState(percent(data.holding_rate));
  const [simple, setSimple] = useState<Record<(typeof SIMPLE)[number], string>>(
    Object.fromEntries(SIMPLE.map((key) => [key, String(data[key]).replace(".", ",")])) as Record<
      (typeof SIMPLE)[number],
      string
    >,
  );
  const disabled = !data.can_change;

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    const body = {
      service_levels: Object.fromEntries(
        CRITICALITIES.map((code) => [code, Math.round(number(levels[code]) * 10) / 1000]),
      ) as ReplenishmentSettings["service_levels"],
      default_lead_days: Object.fromEntries(
        CRITICALITIES.map((code) => [code, Math.round(number(leads[code]))]),
      ) as ReplenishmentSettings["default_lead_days"],
      holding_rate: Math.round(number(holding) * 10) / 1000,
      ordering_cost: number(simple.ordering_cost),
      poisson_max_mean: number(simple.poisson_max_mean),
      calendar_period_days: Math.round(number(simple.calendar_period_days)),
      jit_margin_days: Math.round(number(simple.jit_margin_days)),
    };
    save.mutate(body, {
      onSuccess: () => toast.success(t("replenishmentSettings.saved")),
      onError: (error) => toast.error(errorMessage(error, t("common.unexpectedError"))),
    });
  };

  const field = (id: string, label: string, value: string, onChange: (value: string) => void) => (
    <div key={id} className="grid gap-1">
      <Label htmlFor={id}>{label}</Label>
      <Input
        id={id}
        inputMode="decimal"
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
      />
    </div>
  );

  return (
    <form className="grid max-w-3xl gap-6" onSubmit={submit} noValidate>
      <div className="grid gap-1">
        <Link to="/stock/proposals" className="text-sm text-muted-foreground hover:underline">
          ‹ {t("proposals.title")}
        </Link>
        <h1 className="text-2xl font-semibold">{t("replenishmentSettings.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("replenishmentSettings.subtitle")}</p>
      </div>
      <fieldset className="grid gap-3 sm:grid-cols-3">
        <legend className="mb-2 font-medium">{t("replenishmentSettings.byCriticality")}</legend>
        {CRITICALITIES.map((code) =>
          field(
            `level-${code}`,
            t("replenishmentSettings.serviceLevel", {
              criticality: t(`items.criticalities.${code}`),
            }),
            levels[code],
            (value) => setLevels({ ...levels, [code]: value }),
          ),
        )}
        {CRITICALITIES.map((code) =>
          field(
            `lead-${code}`,
            t("replenishmentSettings.defaultLead", {
              criticality: t(`items.criticalities.${code}`),
            }),
            leads[code],
            (value) => setLeads({ ...leads, [code]: value }),
          ),
        )}
      </fieldset>
      <fieldset className="grid gap-3 sm:grid-cols-3">
        <legend className="mb-2 font-medium">{t("replenishmentSettings.costs")}</legend>
        {field(
          "ordering_cost",
          t("replenishmentSettings.orderingCost"),
          simple.ordering_cost,
          (value) => setSimple({ ...simple, ordering_cost: value }),
        )}
        {field("holding_rate", t("replenishmentSettings.holdingRate"), holding, setHolding)}
        {field(
          "poisson_max_mean",
          t("replenishmentSettings.poisson"),
          simple.poisson_max_mean,
          (value) => setSimple({ ...simple, poisson_max_mean: value }),
        )}
        {field(
          "calendar_period_days",
          t("replenishmentSettings.calendarPeriod"),
          simple.calendar_period_days,
          (value) => setSimple({ ...simple, calendar_period_days: value }),
        )}
        {field(
          "jit_margin_days",
          t("replenishmentSettings.jitMargin"),
          simple.jit_margin_days,
          (value) => setSimple({ ...simple, jit_margin_days: value }),
        )}
      </fieldset>
      {data.can_change ? (
        <div>
          <Button type="submit" disabled={save.isPending}>
            {t("common.save")}
          </Button>
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">{t("replenishmentSettings.readOnly")}</p>
      )}
    </form>
  );
}
