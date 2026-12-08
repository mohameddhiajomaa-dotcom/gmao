import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { formatTimestamp } from "@/features/audit/format";
import { useMe } from "@/lib/auth/session";
import { formatRate } from "./format";
import { errorMessage } from "./messages";
import {
  useSaveScoring,
  useScoringPreview,
  useSupplierScoring,
  type Comparisons,
} from "./scoring-api";

/** Pondération AHP (fournisseurs, articles) : critères, paires, poids, cohérence. */
export interface ScoringData {
  criteria: string[];
  pairs: string[];
  comparisons: Record<string, number>;
  weights: Record<string, number>;
  consistency_ratio: number;
  consistent: boolean;
  updated_at: string;
  updated_by_name: string | null;
  can_edit: boolean;
}

interface ScoringPreview {
  weights: Record<string, number>;
  consistency_ratio: number;
  consistent: boolean;
}

interface ScoringFormProps {
  scoring: ScoringData;
  criterionLabel: (code: string) => string;
  /** Hook d'aperçu des poids (appelé à chaque changement des comparaisons). */
  usePreview: (comparisons: Comparisons) => { data?: ScoringPreview };
  onSave: (comparisons: Comparisons) => Promise<unknown>;
  saving: boolean;
}

const INTENSITIES = [9, 8, 7, 6, 5, 4, 3, 2] as const;
const KEYS = [
  ...INTENSITIES.map(String),
  "1",
  ...[...INTENSITIES].reverse().map((value) => `1/${value}`),
];

function toNumber(key: string): number {
  return key.startsWith("1/") ? 1 / Number(key.slice(2)) : Number(key);
}

function toKey(value: number): string {
  return KEYS.reduce((best, key) =>
    Math.abs(toNumber(key) - value) < Math.abs(toNumber(best) - value) ? key : best,
  );
}

/** Pondération des critères de classement des fournisseurs (AHP, comparaisons par paires). */
export function ScoringPage() {
  const { t } = useTranslation();
  const { data } = useSupplierScoring();
  const save = useSaveScoring();
  return (
    <div className="grid gap-4">
      <Link
        to="/purchasing/supplier-ranking"
        className="text-sm text-muted-foreground hover:underline"
      >
        ‹ {t("purchasing.ranking.title")}
      </Link>
      <div>
        <h1 className="text-2xl font-semibold">{t("purchasing.scoring.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("purchasing.scoring.subtitle")}</p>
      </div>
      {data ? (
        <ScoringForm
          key={data.updated_at}
          scoring={data}
          criterionLabel={(code) => t(`purchasing.scoring.criteria.${code}`)}
          usePreview={useScoringPreview}
          onSave={save.mutateAsync}
          saving={save.isPending}
        />
      ) : (
        <p className="text-muted-foreground">{t("common.loading")}</p>
      )}
    </div>
  );
}

/** Formulaire de pondération par comparaisons par paires (échelle de Saaty). */
export function ScoringForm({
  scoring,
  criterionLabel,
  usePreview,
  onSave,
  saving,
}: ScoringFormProps) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const [comparisons, setComparisons] = useState<Comparisons>(() => ({ ...scoring.comparisons }));
  const { data: preview } = usePreview(comparisons);
  const shown = preview ?? scoring;
  const criterion = criterionLabel;

  function optionLabel(pair: string, key: string): string {
    const [first, second] = pair.split(":");
    if (key === "1") return t("purchasing.scoring.equal");
    const favoured = key.startsWith("1/") ? second : first;
    const intensity = key.startsWith("1/") ? key.slice(2) : key;
    return t("purchasing.scoring.more", {
      criterion: criterion(favoured),
      intensity: t(`purchasing.scoring.intensity.${intensity}`),
      value: intensity,
    });
  }

  async function submit() {
    try {
      await onSave(comparisons);
      toast.success(t("purchasing.scoring.saved"));
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
      <section className="grid gap-3">
        <h2 className="text-lg font-semibold">{t("purchasing.scoring.comparisons")}</h2>
        <p className="text-sm text-muted-foreground">{t("purchasing.scoring.hint")}</p>
        {scoring.pairs.map((pair) => {
          const [first, second] = pair.split(":");
          const label = t("purchasing.scoring.pair", {
            first: criterion(first),
            second: criterion(second),
          });
          const id = `pair-${pair.replace(":", "-")}`;
          return (
            <div key={pair} className="grid gap-1 sm:grid-cols-[14rem_1fr] sm:items-center">
              <label htmlFor={id} className="text-sm font-medium">
                {label}
              </label>
              <NativeSelect
                id={id}
                className="w-full"
                disabled={!scoring.can_edit}
                value={toKey(comparisons[pair] ?? 1)}
                onChange={(event) =>
                  setComparisons({ ...comparisons, [pair]: toNumber(event.target.value) })
                }
              >
                {KEYS.map((key) => (
                  <NativeSelectOption key={key} value={key}>
                    {optionLabel(pair, key)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </div>
          );
        })}
      </section>
      <aside className="grid content-start gap-3 rounded-md border p-3">
        <h2 className="font-semibold">{t("purchasing.scoring.weights")}</h2>
        <ul aria-label={t("purchasing.scoring.weights")} className="grid gap-2 text-sm">
          {scoring.criteria.map((code) => {
            const weight = shown.weights[code] ?? 0;
            return (
              <li key={code} className="grid gap-1">
                <div className="flex justify-between">
                  <span>{criterion(code)}</span>
                  <span className="tabular-nums">{formatRate(weight, language)}</span>
                </div>
                <div className="h-2 rounded bg-muted">
                  <div
                    className="h-2 rounded bg-primary"
                    style={{ width: `${Math.round(weight * 100)}%` }}
                  />
                </div>
              </li>
            );
          })}
        </ul>
        <p className={shown.consistent ? "text-sm" : "text-sm text-destructive"}>
          {t("purchasing.scoring.ratio", {
            ratio: new Intl.NumberFormat(language, { maximumFractionDigits: 2 }).format(
              shown.consistency_ratio,
            ),
          })}{" "}
          —{" "}
          {shown.consistent
            ? t("purchasing.scoring.consistent")
            : t("purchasing.scoring.inconsistent")}
        </p>
        {scoring.updated_by_name && (
          <p className="text-xs text-muted-foreground">
            {t("purchasing.scoring.updated", {
              date: formatTimestamp(scoring.updated_at, language, timeZone),
              name: scoring.updated_by_name,
            })}
          </p>
        )}
        {scoring.can_edit && (
          <Button disabled={!shown.consistent || saving} onClick={() => void submit()}>
            {t("purchasing.scoring.save")}
          </Button>
        )}
      </aside>
    </div>
  );
}
