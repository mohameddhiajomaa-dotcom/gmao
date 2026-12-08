import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAssetClasses } from "@/features/asset-classes/api";
import { AssetPicker, type AssetOption } from "@/features/assets/AssetPicker";
import { useAsset } from "@/features/assets/api";
import { isApiError } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import { cn } from "@/lib/utils";
import {
  useCreateWeibull,
  useWeibullAnalyses,
  type WeibullAnalysis,
  type WeibullInput,
} from "./api";
import { analysisTitle } from "./format";
import { ProbabilityPlot, ReliabilityChart } from "./WeibullCharts";

type Kind = "machine" | "type";
type Method = "MLE" | "RANK_REGRESSION";

function number(value: number, language: string, digits: number): string {
  return value.toLocaleString(language, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function hours(value: number, language: string): string {
  return `${Math.round(value).toLocaleString(language)} h`;
}

function day(value: string, language: string): string {
  return new Date(`${value}T12:00:00`).toLocaleDateString(language);
}

/** Loi de Weibull (lot 29.2, SPEC 12) : ajustement sur les temps entre défaillances d'une
 *  machine ou d'un type de machine, interprétation et intervalle préventif recommandé. */
export function WeibullPage({ asset, assetClass }: { asset?: string; assetClass?: string }) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const canCompute = hasPerm(me, "reliability.add_weibullanalysis");
  const history = useWeibullAnalyses();
  const create = useCreateWeibull();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [computed, setComputed] = useState<WeibullAnalysis | null>(null);
  const rows = history.data ?? [];
  const shown =
    (selectedId &&
      (rows.find((row) => row.id === selectedId) ??
        (computed?.id === selectedId ? computed : undefined))) ||
    // Venu d'une fiche (?asset=) ou d'un type (?assetClass=) : son analyse la plus récente.
    rows.find(
      (row) => (asset && row.asset === asset) || (assetClass && row.asset_class === assetClass),
    ) ||
    rows[0] ||
    null;
  const error = create.error && isApiError(create.error) ? create.error.detail : null;
  return (
    <div className="grid gap-4">
      <div className="grid gap-1">
        <h1 className="text-2xl font-semibold">{t("weibull.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("weibull.help")}</p>
      </div>
      {canCompute && (
        <WeibullForm
          initialAsset={asset}
          initialClass={assetClass}
          pending={create.isPending}
          onSubmit={(body) =>
            create.mutate(body, {
              onSuccess: (result) => {
                setComputed(result);
                setSelectedId(result.id);
              },
            })
          }
        />
      )}
      {error && (
        <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {error}
        </p>
      )}
      {shown && <Result analysis={shown} />}
      {rows.length > 0 && (
        <History rows={rows} selected={shown?.id ?? null} onChoose={setSelectedId} />
      )}
    </div>
  );
}

function WeibullForm({
  initialAsset,
  initialClass,
  pending,
  onSubmit,
}: {
  initialAsset?: string;
  initialClass?: string;
  pending: boolean;
  onSubmit: (body: WeibullInput) => void;
}) {
  const { t } = useTranslation();
  const [currentSite] = useCurrentSite();
  const [kind, setKind] = useState<Kind>(initialClass ? "type" : "machine");
  const prefill = useAsset(initialAsset);
  const [picked, setPicked] = useState<AssetOption | null | undefined>(undefined);
  const machine =
    picked !== undefined
      ? picked
      : prefill.data
        ? { id: prefill.data.id, code: prefill.data.code, name: prefill.data.name }
        : null;
  const [classId, setClassId] = useState(initialClass ?? "");
  const [siteId, setSiteId] = useState(currentSite ?? "");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [method, setMethod] = useState<Method>("MLE");
  const [target, setTarget] = useState("90");
  const ready = kind === "machine" ? Boolean(machine) : Boolean(classId && siteId);

  function submit(event: FormEvent) {
    event.preventDefault();
    const body: WeibullInput = { method, target_reliability: Number(target) / 100 };
    if (kind === "machine" && machine) body.asset = machine.id;
    if (kind === "type") {
      body.asset_class = classId;
      body.site = siteId;
    }
    if (start) body.period_start = start;
    if (end) body.period_end = end;
    onSubmit(body);
  }

  return (
    <form
      onSubmit={submit}
      aria-label={t("weibull.form.label")}
      className="grid gap-3 rounded-xl border bg-card p-4"
    >
      <fieldset className="flex flex-wrap gap-4 text-sm">
        <legend className="sr-only">{t("weibull.form.target")}</legend>
        {(["machine", "type"] as const).map((value) => (
          <label key={value} className="flex items-center gap-2">
            <input
              type="radio"
              name="weibull-target"
              checked={kind === value}
              onChange={() => setKind(value)}
            />
            {t(`weibull.form.kinds.${value}`)}
          </label>
        ))}
      </fieldset>
      <div className="grid gap-3 md:grid-cols-2">
        {kind === "machine" ? (
          <AssetPicker
            id="weibull-machine"
            label={t("weibull.form.machine")}
            value={machine}
            onChange={setPicked}
            siteId={currentSite}
            nodeType="MACHINE"
          />
        ) : (
          <TypeFields classId={classId} onClass={setClassId} siteId={siteId} onSite={setSiteId} />
        )}
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="grid gap-1.5">
          <Label htmlFor="weibull-start">{t("weibull.form.start")}</Label>
          <Input
            id="weibull-start"
            type="date"
            value={start}
            onChange={(event) => setStart(event.target.value)}
          />
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="weibull-end">{t("weibull.form.end")}</Label>
          <Input
            id="weibull-end"
            type="date"
            value={end}
            onChange={(event) => setEnd(event.target.value)}
          />
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="weibull-method">{t("weibull.form.method")}</Label>
          <select
            id="weibull-method"
            value={method}
            onChange={(event) => setMethod(event.target.value as Method)}
            className="h-9 rounded-md border bg-background px-2 text-sm"
          >
            <option value="MLE">{t("weibull.methods.MLE")}</option>
            <option value="RANK_REGRESSION">{t("weibull.methods.RANK_REGRESSION")}</option>
          </select>
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="weibull-reliability">{t("weibull.form.reliability")}</Label>
          <Input
            id="weibull-reliability"
            type="number"
            min={50}
            max={99}
            step={1}
            value={target}
            onChange={(event) => setTarget(event.target.value)}
          />
        </div>
      </div>
      <p className="text-xs text-muted-foreground">{t("weibull.form.periodHelp")}</p>
      <div>
        <Button type="submit" disabled={!ready || pending}>
          {t("weibull.form.compute")}
        </Button>
      </div>
    </form>
  );
}

function TypeFields({
  classId,
  onClass,
  siteId,
  onSite,
}: {
  classId: string;
  onClass: (value: string) => void;
  siteId: string;
  onSite: (value: string) => void;
}) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const { data: classes = [] } = useAssetClasses("MACHINE_FAMILY");
  return (
    <>
      <div className="grid gap-1.5">
        <Label htmlFor="weibull-class">{t("weibull.form.type")}</Label>
        <select
          id="weibull-class"
          value={classId}
          onChange={(event) => onClass(event.target.value)}
          className="h-9 rounded-md border bg-background px-2 text-sm"
        >
          <option value="">{t("weibull.form.choose")}</option>
          {classes.map((row) => (
            <option key={row.id} value={row.id}>
              {row.name}
            </option>
          ))}
        </select>
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor="weibull-site">{t("weibull.form.site")}</Label>
        <select
          id="weibull-site"
          value={siteId}
          onChange={(event) => onSite(event.target.value)}
          className="h-9 rounded-md border bg-background px-2 text-sm"
        >
          <option value="">{t("weibull.form.choose")}</option>
          {(me?.sites ?? []).map((site) => (
            <option key={site.id} value={site.id}>
              {site.code} · {site.name}
            </option>
          ))}
        </select>
      </div>
    </>
  );
}

const TONE: Record<WeibullAnalysis["interpretation"], string> = {
  INFANT: "bg-sky-100 text-sky-900",
  RANDOM: "bg-slate-100 text-slate-900",
  WEAR_OUT: "bg-amber-100 text-amber-900",
};

function Result({ analysis }: { analysis: WeibullAnalysis }) {
  const { t, i18n } = useTranslation();
  const language = i18n.language;
  const interval = analysis.recommended_interval_hours;
  const tiles = [
    { label: t("weibull.result.beta"), value: number(analysis.beta, language, 2) },
    { label: t("weibull.result.eta"), value: hours(analysis.eta_hours, language) },
    {
      label: t("weibull.result.r2"),
      value: analysis.r_squared === null ? "—" : number(analysis.r_squared, language, 2),
    },
  ];
  return (
    <section aria-labelledby="weibull-result" className="grid gap-3 rounded-xl border bg-card p-4">
      <header className="grid gap-1">
        <h2 id="weibull-result" className="text-sm font-medium text-muted-foreground">
          {t("weibull.result.title")}
        </h2>
        <p className="text-lg font-semibold">{analysisTitle(analysis)}</p>
        <p className="text-sm text-muted-foreground">
          {t("weibull.result.counts", {
            failures: t("weibull.result.failures", { count: analysis.failure_count }),
            suspensions: t("weibull.result.suspensions", { count: analysis.suspension_count }),
          })}
        </p>
      </header>
      <dl className="grid grid-cols-3 gap-3">
        {tiles.map((tile) => (
          <div key={tile.label} className="rounded-lg border p-3">
            <dt className="text-xs text-muted-foreground">{tile.label}</dt>
            <dd className="text-2xl font-semibold tabular-nums">{tile.value}</dd>
          </div>
        ))}
      </dl>
      {analysis.few_failures && (
        <p className="rounded-md bg-amber-50 p-2 text-sm text-amber-900">
          {t("weibull.result.fewFailures", { count: analysis.failure_count })}
        </p>
      )}
      <p className={cn("rounded-md p-2 text-sm", TONE[analysis.interpretation])}>
        {t(`weibull.interpretation.${analysis.interpretation}`)}
      </p>
      <p className="text-sm font-medium">
        {interval !== null && interval !== undefined
          ? analysis.interval_days !== null && analysis.interval_days !== undefined
            ? t("weibull.result.interval", {
                hours: Math.round(interval).toLocaleString(language),
                days: Math.round(analysis.interval_days).toLocaleString(language),
                target: Math.round(analysis.target_reliability * 100),
              })
            : t("weibull.result.intervalHours", {
                hours: Math.round(interval).toLocaleString(language),
                target: Math.round(analysis.target_reliability * 100),
              })
          : t("weibull.result.noInterval")}
      </p>
      <p className="text-sm">
        {t("weibull.result.mtbf", {
          law: hours(analysis.mtbf_hours, language),
          observed:
            analysis.observed_mtbf_hours === null
              ? "—"
              : hours(analysis.observed_mtbf_hours, language),
        })}
      </p>
      <div className="grid gap-4 lg:grid-cols-2">
        <ProbabilityPlot analysis={analysis} />
        <ReliabilityChart analysis={analysis} />
      </div>
      <p className="text-xs text-muted-foreground">
        {t("weibull.result.scope", {
          from: day(analysis.observed_from, language),
          to: day(analysis.period_end, language),
          method: t(`weibull.methods.${analysis.method}`),
          machines: analysis.machines.join(", "),
        })}
      </p>
    </section>
  );
}

function History({
  rows,
  selected,
  onChoose,
}: {
  rows: WeibullAnalysis[];
  selected: string | null;
  onChoose: (id: string) => void;
}) {
  const { t, i18n } = useTranslation();
  return (
    <section className="grid gap-2">
      <h2 className="font-semibold">{t("weibull.history.title")}</h2>
      <div className="overflow-x-auto rounded-md border bg-card">
        <table aria-label={t("weibull.history.title")} className="w-full text-sm">
          <thead>
            <tr>
              <th className="px-3 py-2 text-left">{t("weibull.history.target")}</th>
              <th className="px-3 py-2 text-left">{t("weibull.history.date")}</th>
              <th className="px-3 py-2 text-right normal-case">β</th>
              <th className="px-3 py-2 text-left">{t("weibull.history.interpretation")}</th>
              <th className="px-3 py-2 text-right">{t("weibull.history.interval")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr
                key={row.id}
                className={cn(
                  "border-t [&>td]:px-3 [&>td]:py-2",
                  row.id === selected && "bg-muted/60",
                )}
              >
                <td>
                  <button
                    type="button"
                    aria-pressed={row.id === selected}
                    onClick={() => onChoose(row.id)}
                    className="text-left hover:underline"
                  >
                    {analysisTitle(row)}
                  </button>
                </td>
                <td>{new Date(row.computed_at).toLocaleDateString(i18n.language)}</td>
                <td className="text-right tabular-nums">{number(row.beta, i18n.language, 2)}</td>
                <td>{t(`weibull.bands.${row.interpretation}`)}</td>
                <td className="text-right tabular-nums">
                  {row.recommended_interval_hours === null ||
                  row.recommended_interval_hours === undefined
                    ? "—"
                    : hours(row.recommended_interval_hours, i18n.language)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
