import { useId, useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import type { Item } from "@/features/items/api";
import { errorMessage } from "@/features/purchasing/messages";
import { useOrgPermission } from "@/lib/auth/permissions";
import {
  SUPPLY_POLICIES,
  useItemClassification,
  useSetItemPolicy,
  type ItemClassification,
  type SupplyPolicy,
} from "./classification-api";

const CRITERIA = [
  "VALUE",
  "CRITICALITY",
  "ASSET_CRITICALITY",
  "LEAD_TIME",
  "SUPPLY_RISK",
  "SUBSTITUTABILITY",
] as const;
const MIN_DAYS = 7;
const MAX_DAYS = 730;

/** Fiche article, onglet Stock : segment, notes des critères, raison ; politique
 * d'approvisionnement et fréquence de comptage choisies (vides : suivre la proposition). */
export function ItemPolicySection({ item }: { item: Item }) {
  const { t } = useTranslation();
  const headingId = useId();
  const { data: row, isLoading } = useItemClassification(item.id);
  return (
    <section aria-labelledby={headingId} className="grid gap-3 rounded-md border p-3">
      <h2 id={headingId} className="text-lg font-semibold">
        {t("classification.section")}
      </h2>
      {isLoading ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : row ? (
        <ClassificationSummary row={row} />
      ) : (
        <p className="text-sm text-muted-foreground">{t("classification.notClassified")}</p>
      )}
      <PolicyForm
        key={`${item.updated_at}-${item.supply_policy}-${item.count_frequency_days}`}
        item={item}
        row={row ?? null}
      />
    </section>
  );
}

function ClassificationSummary({ row }: { row: ItemClassification }) {
  const { t } = useTranslation();
  return (
    <div className="grid gap-3 md:grid-cols-[1fr_1fr]">
      <div className="grid content-start gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="secondary" className="font-mono">
            {t("classification.segment", { segment: row.segment })}
          </Badge>
          <span className="text-sm">
            {t("classification.score", { score: Math.round(Number(row.score) * 100) })}
          </span>
        </div>
        <p className="text-sm text-muted-foreground">
          {t(`classification.importance.${row.importance}`)} · {t(`classification.xyz.${row.xyz}`)}{" "}
          · {t(`classification.fsn.${row.fsn}`)}
        </p>
        <p className="text-sm">{row.reason}</p>
      </div>
      <ul aria-label={t("classification.criteriaScores")} className="grid gap-1.5 text-sm">
        {CRITERIA.map((code) => {
          const score = row.scores[code] ?? 0;
          return (
            <li key={code} className="grid gap-0.5">
              <div className="flex justify-between">
                <span>{t(`classification.criteria.${code}`)}</span>
                <span className="tabular-nums">{Math.round(score * 100)}</span>
              </div>
              <div className="h-1.5 rounded bg-muted">
                <div
                  className="h-1.5 rounded bg-primary"
                  style={{ width: `${Math.round(score * 100)}%` }}
                />
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function PolicyForm({ item, row }: { item: Item; row: ItemClassification | null }) {
  const { t } = useTranslation();
  const canSet = useOrgPermission("inventory.set_supply_policy");
  const save = useSetItemPolicy(item.id);
  const [policy, setPolicy] = useState<SupplyPolicy | "">(item.supply_policy ?? "");
  const [days, setDays] = useState(item.count_frequency_days?.toString() ?? "");
  const [error, setError] = useState<string | null>(null);
  const policyId = useId();
  const daysId = useId();
  const proposed = row?.proposed_policy;

  async function submit() {
    const value = days.trim() === "" ? null : Number(days);
    if (value !== null && (!Number.isInteger(value) || value < MIN_DAYS || value > MAX_DAYS)) {
      setError(t("classification.daysRange"));
      return;
    }
    setError(null);
    try {
      await save.mutateAsync({ supply_policy: policy, count_frequency_days: value });
      toast.success(t("classification.policySaved"));
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <div className="grid gap-2 border-t pt-3">
      <div className="flex flex-wrap items-end gap-3">
        <div className="grid gap-1">
          <label htmlFor={policyId} className="text-sm font-medium">
            {t("classification.policy")}
          </label>
          <NativeSelect
            id={policyId}
            disabled={!canSet}
            value={policy}
            onChange={(event) => setPolicy(event.target.value as SupplyPolicy | "")}
          >
            <NativeSelectOption value="">
              {proposed
                ? t("classification.follow", {
                    policy: t(`classification.policies.${proposed}`),
                  })
                : t("classification.followsProposal")}
            </NativeSelectOption>
            {SUPPLY_POLICIES.map((code) => (
              <NativeSelectOption key={code} value={code}>
                {t(`classification.policies.${code}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        <div className="grid gap-1">
          <label htmlFor={daysId} className="text-sm font-medium">
            {t("classification.countDays")}
          </label>
          <Input
            id={daysId}
            type="number"
            inputMode="numeric"
            min={MIN_DAYS}
            max={MAX_DAYS}
            className="w-40"
            disabled={!canSet}
            placeholder={
              row?.proposed_count_days
                ? t("classification.countPlaceholder", { days: row.proposed_count_days })
                : ""
            }
            value={days}
            onChange={(event) => setDays(event.target.value)}
          />
        </div>
        {canSet && (
          <Button disabled={save.isPending} onClick={() => void submit()}>
            {t("classification.savePolicy")}
          </Button>
        )}
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
      <p className="text-xs text-muted-foreground">
        {t("classification.effective", {
          policy: t(`classification.policies.${item.effective_policy}`),
          days: item.effective_count_days,
        })}
      </p>
    </div>
  );
}
