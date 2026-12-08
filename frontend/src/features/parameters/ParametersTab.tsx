import { Link } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { RowActions } from "@/components/page/RowActions";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { formatTimestamp } from "@/features/audit/format";
import { errorMessage } from "@/features/purchasing/messages";
import { useUnits } from "@/features/reference/units/api";
import { usePermission } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { cn } from "@/lib/utils";
import {
  importReadings,
  useCreateParameter,
  useParameterHistory,
  useParameterReadings,
  useParameters,
  usePendingChanges,
  useProducts,
  useRecordReading,
  useRequestChange,
  type MachineParameter,
} from "./api";
import { num, tolerance } from "./format";
import { ProgramsSection } from "./ProgramsSection";
import { RecipesSection } from "./RecipesSection";

const CATEGORIES = ["MECHANICAL", "ELECTRICAL", "PROCESS", "SAFETY"] as const;

/** Onglet « Paramètres et recettes » de la fiche machine (lot 18, SPEC 2.3, règle 4). */
export function ParametersTab({ assetId, siteId }: { assetId: string; siteId: string }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: rows = [], isPending } = useParameters(assetId);
  const { data: pending = [] } = usePendingChanges(assetId);
  const canAdd = usePermission("assets.add_machineparameter", siteId);
  const canRequest = usePermission("assets.request_parameterchange", siteId);
  const canRead = usePermission("assets.add_parameterreading", siteId);
  const [adding, setAdding] = useState(false);
  const [changing, setChanging] = useState<MachineParameter | null>(null);
  const [reading, setReading] = useState<MachineParameter | null>(null);
  const [history, setHistory] = useState<MachineParameter | null>(null);
  const [importing, setImporting] = useState(false);

  return (
    <div className="grid gap-6">
      <section className="grid gap-3" aria-labelledby="parameters-title">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="grid gap-0.5">
            <h2 id="parameters-title" className="text-lg font-semibold">
              {t("parameters.title")}
            </h2>
            <p className="text-sm text-muted-foreground">{t("parameters.hint")}</p>
          </div>
          <span className="flex flex-wrap gap-2">
            {pending.length > 0 && (
              <Link
                to="/parameter-changes"
                className="text-sm font-medium text-amber-700 underline-offset-4 hover:underline dark:text-amber-400"
              >
                {t("parameters.pendingLink", { count: pending.length })}
              </Link>
            )}
            {canRead && rows.length > 0 && (
              <Button variant="outline" size="sm" onClick={() => setImporting(true)}>
                {t("parameters.import")}
              </Button>
            )}
            {canAdd && (
              <Button size="sm" onClick={() => setAdding(true)}>
                {t("parameters.add")}
              </Button>
            )}
          </span>
        </div>
        {isPending ? (
          <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
        ) : rows.length === 0 ? (
          <p className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
            {t("parameters.empty")}
          </p>
        ) : (
          <div className="overflow-x-auto rounded-lg border">
            <table className="w-full text-sm" aria-label={t("parameters.title")}>
              <thead className="bg-muted/40">
                <tr className="text-left text-muted-foreground">
                  <th className="px-3 py-2 font-medium">{t("parameters.parameter")}</th>
                  <th className="px-3 py-2 font-medium">{t("parameters.category")}</th>
                  <th className="px-3 py-2 text-right font-medium">{t("parameters.nominal")}</th>
                  <th className="px-3 py-2 text-right font-medium">{t("parameters.tolerance")}</th>
                  <th className="px-3 py-2 font-medium">{t("parameters.lastReading")}</th>
                  <th className="px-3 py-2" />
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => {
                  const last = row.last_reading as {
                    value: string;
                    read_at: string;
                    status: string;
                  } | null;
                  const out = last?.status === "OUT_OF_TOLERANCE";
                  return (
                    <tr key={row.id} className="border-t align-top">
                      <td className="px-3 py-2">
                        <span className="flex flex-wrap items-center gap-1.5">
                          <span className="font-medium">{row.name}</span>
                          {row.is_critical && (
                            <Badge variant="destructive">{t("parameters.critical")}</Badge>
                          )}
                          {(row.pending_changes ?? 0) > 0 && (
                            <Badge
                              variant="outline"
                              className="border-amber-400 text-amber-800 dark:text-amber-300"
                            >
                              {t("parameters.pending", { count: row.pending_changes })}
                            </Badge>
                          )}
                        </span>
                        <span className="font-mono text-xs text-muted-foreground">{row.code}</span>
                      </td>
                      <td className="px-3 py-2 text-muted-foreground">
                        {t(`parameters.categories.${row.category}`)}
                      </td>
                      <td className="px-3 py-2 text-right font-semibold tabular-nums">
                        {num(row.nominal_value, language)} {row.unit_code ?? ""}
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums text-muted-foreground">
                        {tolerance(row, language)}
                      </td>
                      <td className="px-3 py-2">
                        {last ? (
                          <span className="grid leading-tight">
                            <span
                              className={cn(
                                "inline-flex w-fit items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium tabular-nums",
                                out
                                  ? "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-200"
                                  : "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200",
                              )}
                            >
                              {num(last.value, language)} · {t(`parameters.status.${last.status}`)}
                            </span>
                            <span className="text-xs text-muted-foreground">
                              {formatTimestamp(last.read_at, language, "Africa/Tunis")}
                            </span>
                          </span>
                        ) : (
                          <span className="text-muted-foreground">—</span>
                        )}
                      </td>
                      <td className="px-3 py-2 text-right">
                        <RowActions
                          label={t("parameters.actionsOf", { code: row.code })}
                          items={[
                            ...(canRequest
                              ? [
                                  {
                                    label: t("parameters.change"),
                                    onSelect: () => setChanging(row),
                                  },
                                ]
                              : []),
                            ...(canRead
                              ? [{ label: t("parameters.read"), onSelect: () => setReading(row) }]
                              : []),
                            { label: t("parameters.history"), onSelect: () => setHistory(row) },
                          ]}
                        />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <RecipesSection assetId={assetId} siteId={siteId} parameters={rows} />
      <ProgramsSection assetId={assetId} siteId={siteId} />
      {adding && <AddDialog assetId={assetId} onClose={() => setAdding(false)} />}
      {changing && <ChangeDialog parameter={changing} onClose={() => setChanging(null)} />}
      {reading && <ReadingDialog parameter={reading} onClose={() => setReading(null)} />}
      {history && <HistoryDialog parameter={history} onClose={() => setHistory(null)} />}
      {importing && <ImportDialog assetId={assetId} onClose={() => setImporting(false)} />}
    </div>
  );
}

function AddDialog({ assetId, onClose }: { assetId: string; onClose: () => void }) {
  const { t } = useTranslation();
  const create = useCreateParameter();
  const { data: units } = useUnits(1);
  const [form, setForm] = useState({
    code: "",
    name: "",
    category: "PROCESS",
    unit: "",
    nominal: "",
    min: "",
    max: "",
    critical: false,
    withRequest: false,
  });
  const [error, setError] = useState<string | null>(null);
  const set = (patch: Partial<typeof form>) => setForm((current) => ({ ...current, ...patch }));
  const decimal = (value: string) => (value.trim() ? value.trim().replace(",", ".") : null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await create.mutateAsync({
        asset: assetId,
        code: form.code.trim(),
        name: form.name.trim(),
        category: form.category as MachineParameter["category"],
        unit: form.unit || null,
        nominal_value: decimal(form.nominal) ?? "",
        min_value: decimal(form.min),
        max_value: decimal(form.max),
        is_critical: form.critical,
        deviation_action: form.withRequest ? "ALERT_AND_WR" : "ALERT",
      });
      toast.success(t("parameters.saved"));
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("parameters.add")}</DialogTitle>
        </DialogHeader>
        <form noValidate onSubmit={submit} className="grid gap-3">
          <div className="grid gap-3 sm:grid-cols-3">
            <Field id="param-code" label={t("parameters.code")}>
              <Input
                id="param-code"
                value={form.code}
                onChange={(e) => set({ code: e.target.value })}
              />
            </Field>
            <div className="sm:col-span-2">
              <Field id="param-name" label={t("parameters.name")}>
                <Input
                  id="param-name"
                  value={form.name}
                  onChange={(e) => set({ name: e.target.value })}
                />
              </Field>
            </div>
            <Field id="param-category" label={t("parameters.category")}>
              <NativeSelect
                id="param-category"
                className="w-full"
                value={form.category}
                onChange={(e) => set({ category: e.target.value })}
              >
                {CATEGORIES.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`parameters.categories.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="param-unit" label={t("parameters.unit")}>
              <NativeSelect
                id="param-unit"
                className="w-full"
                value={form.unit}
                onChange={(e) => set({ unit: e.target.value })}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {(units?.results ?? []).map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {row.code}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="param-nominal" label={t("parameters.nominal")}>
              <Input
                id="param-nominal"
                inputMode="decimal"
                value={form.nominal}
                onChange={(e) => set({ nominal: e.target.value })}
              />
            </Field>
            <Field id="param-min" label={t("parameters.min")}>
              <Input
                id="param-min"
                inputMode="decimal"
                value={form.min}
                onChange={(e) => set({ min: e.target.value })}
              />
            </Field>
            <Field id="param-max" label={t("parameters.max")}>
              <Input
                id="param-max"
                inputMode="decimal"
                value={form.max}
                onChange={(e) => set({ max: e.target.value })}
              />
            </Field>
          </div>
          <div className="flex flex-wrap gap-4 text-sm">
            <div className="flex items-center gap-2">
              <Checkbox
                id="param-critical"
                checked={form.critical}
                onCheckedChange={(v) => set({ critical: v === true })}
              />
              <Label htmlFor="param-critical">{t("parameters.criticalField")}</Label>
            </div>
            <div className="flex items-center gap-2">
              <Checkbox
                id="param-request"
                checked={form.withRequest}
                onCheckedChange={(v) => set({ withRequest: v === true })}
              />
              <Label htmlFor="param-request">{t("parameters.withRequest")}</Label>
            </div>
          </div>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button
              type="submit"
              disabled={create.isPending || !form.code.trim() || !form.nominal.trim()}
            >
              {t("common.create")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ChangeDialog({
  parameter,
  onClose,
}: {
  parameter: MachineParameter;
  onClose: () => void;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const request = useRequestChange();
  const [field, setField] = useState<"NOMINAL" | "MIN" | "MAX">("NOMINAL");
  const [value, setValue] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const current = {
    NOMINAL: parameter.nominal_value,
    MIN: parameter.min_value,
    MAX: parameter.max_value,
  }[field];

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const change = await request.mutateAsync({
        id: parameter.id,
        body: { field, new_value: value.trim() ? value.trim().replace(",", ".") : null, reason },
      });
      toast.success(
        change.status === "PENDING_APPROVAL"
          ? t("parameters.sentForApproval")
          : t("parameters.applied"),
      );
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("parameters.changeTitle", { name: parameter.name })}</DialogTitle>
        </DialogHeader>
        <form noValidate onSubmit={submit} className="grid gap-3">
          {parameter.is_critical && (
            <p className="rounded-md border border-amber-300 bg-amber-50 p-2 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100">
              {t("parameters.criticalNotice")}
            </p>
          )}
          <div className="grid gap-3 sm:grid-cols-2">
            <Field id="change-field" label={t("parameters.field")}>
              <NativeSelect
                id="change-field"
                className="w-full"
                value={field}
                onChange={(e) => setField(e.target.value as typeof field)}
              >
                {(["NOMINAL", "MIN", "MAX"] as const).map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`parameters.fields.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field
              id="change-value"
              label={t("parameters.newValue", { current: num(current, language) })}
            >
              <Input
                id="change-value"
                inputMode="decimal"
                value={value}
                onChange={(e) => setValue(e.target.value)}
              />
            </Field>
          </div>
          <Field id="change-reason" label={t("parameters.reason")}>
            <Textarea
              id="change-reason"
              rows={3}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </Field>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={request.isPending || !reason.trim()}>
              {parameter.is_critical ? t("parameters.askApproval") : t("parameters.apply")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ReadingDialog({
  parameter,
  onClose,
}: {
  parameter: MachineParameter;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const record = useRecordReading();
  const { data: products = [] } = useProducts();
  const [value, setValue] = useState("");
  const [product, setProduct] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const saved = await record.mutateAsync({
        id: parameter.id,
        value: value.trim().replace(",", "."),
        product: product || null,
      });
      if (saved.status === "OUT_OF_TOLERANCE") {
        toast.error(
          saved.work_request_code
            ? t("parameters.outWithRequest", { code: saved.work_request_code })
            : t("parameters.outAlert"),
        );
      } else {
        toast.success(t("parameters.inTolerance"));
      }
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("parameters.readTitle", { name: parameter.name })}</DialogTitle>
        </DialogHeader>
        <form noValidate onSubmit={submit} className="grid gap-3">
          <Field
            id="reading-value"
            label={t("parameters.value", { unit: parameter.unit_code ?? "" })}
          >
            <Input
              id="reading-value"
              inputMode="decimal"
              value={value}
              onChange={(e) => setValue(e.target.value)}
            />
          </Field>
          <Field id="reading-product" label={t("parameters.product")}>
            <NativeSelect
              id="reading-product"
              className="w-full"
              value={product}
              onChange={(e) => setProduct(e.target.value)}
            >
              <NativeSelectOption value="">{t("parameters.noProduct")}</NativeSelectOption>
              {products.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {row.code} · {row.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={record.isPending || !value.trim()}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function HistoryDialog({
  parameter,
  onClose,
}: {
  parameter: MachineParameter;
  onClose: () => void;
}) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const zone = me?.organisation?.timezone ?? "Africa/Tunis";
  const { data: changes = [] } = useParameterHistory(parameter.id);
  const { data: readings = [] } = useParameterReadings(parameter.id);
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>{t("parameters.historyTitle", { name: parameter.name })}</DialogTitle>
        </DialogHeader>
        <section className="grid gap-2" aria-label={t("parameters.changes")}>
          <h3 className="font-medium">{t("parameters.changes")}</h3>
          {changes.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("parameters.noChange")}</p>
          ) : (
            <ul className="grid gap-2 text-sm">
              {changes.map((row) => (
                <li key={row.id} className="rounded-md border p-2">
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">
                      {t(`parameters.fields.${row.field}`)} : {num(row.old_value, language)} →{" "}
                      {num(row.new_value, language)}
                    </span>
                    {row.recipe_label && <Badge variant="outline">{row.recipe_label}</Badge>}
                    <Badge variant={row.status === "REJECTED" ? "destructive" : "secondary"}>
                      {t(`parameters.changeStatus.${row.status}`)}
                    </Badge>
                  </span>
                  <span className="block text-muted-foreground">{row.reason}</span>
                  <span className="block text-xs text-muted-foreground">
                    {row.requested_by_name} · {formatTimestamp(row.requested_at, language, zone)}
                    {row.decided_by_name &&
                      ` · ${t("parameters.decidedBy", { name: row.decided_by_name })}`}
                    {row.decision_comment && ` — ${row.decision_comment}`}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
        <section className="grid gap-2" aria-label={t("parameters.readings")}>
          <h3 className="font-medium">{t("parameters.readings")}</h3>
          {readings.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("parameters.noReading")}</p>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-1 pr-3 font-medium">{t("parameters.readAt")}</th>
                  <th className="py-1 pr-3 text-right font-medium">{t("parameters.valueShort")}</th>
                  <th className="py-1 pr-3 text-right font-medium">{t("parameters.reference")}</th>
                  <th className="py-1 font-medium">{t("parameters.state")}</th>
                </tr>
              </thead>
              <tbody>
                {readings.map((row) => (
                  <tr key={row.id} className="border-b tabular-nums">
                    <td className="py-1 pr-3">
                      {formatTimestamp(row.read_at ?? "", language, zone)}
                    </td>
                    <td className="py-1 pr-3 text-right font-medium">{num(row.value, language)}</td>
                    <td className="py-1 pr-3 text-right text-muted-foreground">
                      {num(row.reference_value, language)} ({tolerance(row, language)})
                      {row.recipe_label && ` · ${row.recipe_label}`}
                    </td>
                    <td className="py-1">
                      <span
                        className={
                          row.status === "OUT_OF_TOLERANCE"
                            ? "font-medium text-red-700 dark:text-red-400"
                            : ""
                        }
                      >
                        {t(`parameters.status.${row.status}`)}
                      </span>
                      {row.work_request_code && ` · ${row.work_request_code}`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </DialogContent>
    </Dialog>
  );
}

function ImportDialog({ assetId, onClose }: { assetId: string; onClose: () => void }) {
  const { t } = useTranslation();
  const [file, setFile] = useState<File | null>(null);
  const [report, setReport] = useState<{
    created: number;
    errors: { line: number; message: string }[];
  } | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    setBusy(true);
    try {
      setReport(await importReadings(assetId, file));
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("parameters.import")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={submit} className="grid gap-3">
          <p className="text-sm text-muted-foreground">{t("parameters.importHint")}</p>
          <Input
            type="file"
            accept=".csv,text/csv"
            aria-label={t("parameters.importFile")}
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          />
          {report && (
            <div role="status" className="grid gap-1 text-sm">
              <p className="font-medium">{t("parameters.imported", { count: report.created })}</p>
              {report.errors.map((row) => (
                <p key={row.line} className="text-destructive">
                  {t("parameters.importLine", { line: row.line, message: row.message })}
                </p>
              ))}
            </div>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.close")}
            </Button>
            <Button type="submit" disabled={!file || busy}>
              {t("parameters.importSubmit")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
