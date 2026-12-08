import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { errorMessage } from "@/features/purchasing/messages";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import { useSaveBudget, useTrainingPlan, useTrainings, type TrainingPlan } from "./api";
import { NewTrainingDialog, TrainingsTable } from "./TrainingViews";

function money(value: string | null | undefined, locale?: string): string {
  if (value == null) return "—";
  return `${Number(value).toLocaleString(locale ?? "fr", { maximumFractionDigits: 0 })} TND`;
}

/** Besoins issus des écarts de la matrice, couverts ou non par une formation prévue. */
function NeedsTable({ needs }: { needs: TrainingPlan["needs"] }) {
  const { t } = useTranslation();
  if (needs.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("trainings.noNeeds")}</p>;
  }
  return (
    <table className="w-full max-w-4xl text-sm" aria-label={t("trainings.needsTable")}>
      <thead>
        <tr className="border-b text-left text-muted-foreground">
          <th className="py-2 pr-3 font-medium">{t("trainings.person")}</th>
          <th className="py-2 pr-3 font-medium">{t("trainings.skill")}</th>
          <th className="py-2 pr-3 font-medium">{t("trainings.levelGap")}</th>
          <th className="py-2 font-medium">{t("trainings.coverage")}</th>
        </tr>
      </thead>
      <tbody>
        {needs.map((row) => (
          <tr key={`${row.employee}-${row.skill}`} className="border-b">
            <td className="py-2 pr-3">{row.employee_name}</td>
            <td className="py-2 pr-3">{row.skill_name}</td>
            <td className="py-2 pr-3">
              {row.level} / {row.target}
            </td>
            <td className="py-2">
              {row.covered ? (
                <Badge className="border-transparent bg-emerald-100 text-emerald-900">
                  {t("trainings.covered")}
                </Badge>
              ) : (
                <Badge className="border-transparent bg-amber-100 text-amber-900">
                  {t("trainings.toPlan")}
                </Badge>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Personnel › Formations (lot 24.1, SPEC 9.6) : plan annuel (besoins, budget) et formations. */
export function TrainingsPage() {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [site] = useCurrentSite();
  const thisYear = new Date().getFullYear();
  const [year, setYear] = useState(thisYear);
  const { data: plan, isPending } = useTrainingPlan(year, site);
  const { data: trainings = [] } = useTrainings({ year, site });
  const [creating, setCreating] = useState(false);
  const [budget, setBudget] = useState("");
  const saveBudget = useSaveBudget();
  const canCreate = Boolean(site) && hasPerm(me, "people.add_training", site);
  const canBudget = Boolean(site) && hasPerm(me, "people.add_trainingbudget", site);
  const needs = plan?.needs ?? [];
  const uncovered = needs.filter((row) => !row.covered).length;

  async function defineBudget() {
    if (!site) return;
    try {
      await saveBudget.mutateAsync({ site, year, amount: budget });
      toast.success(t("trainings.budgetSaved"));
      setBudget("");
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold">{t("trainings.pageTitle")}</h1>
        <div className="flex items-center gap-2">
          <NativeSelect
            aria-label={t("trainings.year")}
            value={String(year)}
            onChange={(event) => setYear(Number(event.target.value))}
          >
            {[thisYear - 1, thisYear, thisYear + 1].map((value) => (
              <NativeSelectOption key={value} value={String(value)}>
                {value}
              </NativeSelectOption>
            ))}
          </NativeSelect>
          {canCreate && <Button onClick={() => setCreating(true)}>{t("trainings.new")}</Button>}
        </div>
      </div>
      <Tabs defaultValue="plan">
        <TabsList>
          <TabsTrigger value="plan">{t("trainings.planTab", { year })}</TabsTrigger>
          <TabsTrigger value="list">{t("trainings.listTab")}</TabsTrigger>
        </TabsList>
        <TabsContent value="plan" className="grid gap-4 pt-4">
          {isPending ? (
            <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
          ) : (
            <>
              <dl className="grid max-w-3xl grid-cols-3 gap-3" aria-label={t("trainings.budget")}>
                {(
                  [
                    ["budget", plan?.budget],
                    ["committed", plan?.committed],
                    ["remaining", plan?.remaining],
                  ] as const
                ).map(([key, value]) => (
                  <div key={key} className="rounded-md border p-3">
                    <dt className="text-xs text-muted-foreground">{t(`trainings.${key}`)}</dt>
                    <dd className="text-lg font-semibold">{money(value, i18n.resolvedLanguage)}</dd>
                  </div>
                ))}
              </dl>
              {plan?.budget == null && canBudget && (
                <div className="flex max-w-md items-end gap-2">
                  <Input
                    aria-label={t("trainings.budgetAmount")}
                    inputMode="decimal"
                    placeholder={t("trainings.budgetAmount")}
                    value={budget}
                    onChange={(event) => setBudget(event.target.value)}
                  />
                  <Button variant="outline" disabled={!budget} onClick={() => void defineBudget()}>
                    {t("trainings.defineBudget")}
                  </Button>
                </div>
              )}
              <section className="grid gap-2">
                <h2 className="text-lg font-semibold">
                  {t("trainings.needs", { count: needs.length, uncovered })}
                </h2>
                <p className="text-sm text-muted-foreground">{t("trainings.needsHelp")}</p>
                <NeedsTable needs={needs} />
              </section>
            </>
          )}
        </TabsContent>
        <TabsContent value="list" className="pt-4">
          <TrainingsTable rows={trainings} label={t("trainings.listTab")} />
        </TabsContent>
      </Tabs>
      {creating && site && (
        <NewTrainingDialog site={site} year={year} onClose={() => setCreating(false)} />
      )}
    </div>
  );
}
