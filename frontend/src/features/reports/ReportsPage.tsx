import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { AssetPicker } from "@/features/assets/AssetPicker";
import { errorMessage } from "@/features/purchasing/messages";
import { downloadFile } from "@/lib/api/files";
import { useMe } from "@/lib/auth/session";
import { useReportExports, useReports, useRequestExport, type Report } from "./api";

const TONE: Record<string, string> = {
  PENDING: "bg-muted text-muted-foreground",
  RUNNING: "bg-sky-100 text-sky-900",
  DONE: "bg-emerald-100 text-emerald-900",
  FAILED: "bg-red-100 text-red-900",
  EXPIRED: "bg-muted text-muted-foreground",
};

/** Un rapport du catalogue : ses paramètres, son format, « Exporter ». */
function ReportCard({ report }: { report: Report }) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const request = useRequestExport();
  const [format, setFormat] = useState<"PDF" | "XLSX">(report.formats[0] as "PDF" | "XLSX");
  const [params, setParams] = useState<Record<string, string>>({});
  const [asset, setAsset] = useState<{ id: string; code: string; name: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const set = (key: string, value: string) =>
    setParams((current) => ({ ...current, [key]: value }));
  const id = (key: string) => `report-${report.code}-${key}`;

  async function submit() {
    setError(null);
    try {
      await request.mutateAsync({
        code: report.code,
        format,
        params: { ...params, ...(asset ? { asset: asset.id } : {}) },
      });
      toast.success(t("reports.requested"));
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <section className="grid content-start gap-3 rounded-lg border p-4" aria-label={report.title}>
      <div>
        <h2 className="font-semibold">{report.title}</h2>
        <p className="text-sm text-muted-foreground">{report.description}</p>
      </div>
      <div className="grid gap-2 sm:grid-cols-2">
        {report.params.includes("site") && (
          <Field id={id("site")} label={t("reports.site")}>
            <NativeSelect
              id={id("site")}
              value={params.site ?? ""}
              onChange={(event) => set("site", event.target.value)}
            >
              <NativeSelectOption value="">{t("reports.allSites")}</NativeSelectOption>
              {(me?.sites ?? []).map((site) => (
                <NativeSelectOption key={site.id} value={site.id}>
                  {site.code} — {site.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
        )}
        {report.params.includes("asset") && (
          <div className="sm:col-span-2">
            <AssetPicker
              id={id("asset")}
              label={t("reports.machine")}
              value={asset}
              onChange={(value) => setAsset(value ?? null)}
            />
          </div>
        )}
        {report.params.includes("from") && (
          <Field id={id("from")} label={t("reports.from")}>
            <Input
              id={id("from")}
              type="date"
              value={params.from ?? ""}
              onChange={(event) => set("from", event.target.value)}
            />
          </Field>
        )}
        {report.params.includes("to") && (
          <Field id={id("to")} label={t("reports.to")}>
            <Input
              id={id("to")}
              type="date"
              value={params.to ?? ""}
              onChange={(event) => set("to", event.target.value)}
            />
          </Field>
        )}
        <Field id={id("format")} label={t("reports.format")}>
          <NativeSelect
            id={id("format")}
            value={format}
            onChange={(event) => setFormat(event.target.value as "PDF" | "XLSX")}
          >
            {report.formats.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {value === "XLSX" ? "Excel" : "PDF"}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
      </div>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <div>
        <Button
          onClick={() => void submit()}
          disabled={request.isPending || (report.params.includes("asset") && !asset)}
          aria-label={t("reports.exportOf", { title: report.title })}
        >
          {t("reports.export")}
        </Button>
      </div>
    </section>
  );
}

/** Rapports (lot 25.2, SPEC 14) : catalogue → paramètres → export en tâche de fond. */
export function ReportsPage() {
  const { t, i18n } = useTranslation();
  const { data: reports = [], isPending } = useReports();
  const { data: exports = [] } = useReportExports();
  const when = (value?: string | null) =>
    value
      ? new Date(value).toLocaleString(i18n.language, { dateStyle: "short", timeStyle: "short" })
      : "—";
  return (
    <div className="grid gap-4">
      <div className="grid gap-1">
        <h1 className="text-2xl font-semibold">{t("reports.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("reports.help")}</p>
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : reports.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("reports.none")}</p>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {reports.map((report) => (
            <ReportCard key={report.code} report={report} />
          ))}
        </div>
      )}
      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("reports.mine")}</h2>
        {exports.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("reports.noExport")}</p>
        ) : (
          <table className="w-full max-w-4xl text-sm" aria-label={t("reports.mine")}>
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="py-2 pr-3 font-medium">{t("reports.report")}</th>
                <th className="py-2 pr-3 font-medium">{t("reports.format")}</th>
                <th className="py-2 pr-3 font-medium">{t("reports.requestedAt")}</th>
                <th className="py-2 pr-3 font-medium">{t("reports.status")}</th>
                <th className="py-2 font-medium" />
              </tr>
            </thead>
            <tbody>
              {exports.map((row) => (
                <tr key={row.id} className="border-b align-top" aria-label={row.title}>
                  <td className="py-2 pr-3">{row.title}</td>
                  <td className="py-2 pr-3">{row.file_format === "XLSX" ? "Excel" : "PDF"}</td>
                  <td className="py-2 pr-3">{when(row.created_at)}</td>
                  <td className="py-2 pr-3">
                    <Badge
                      variant="outline"
                      className={`border-transparent ${TONE[row.status ?? "PENDING"] ?? ""}`}
                    >
                      {t(`reports.statuses.${row.status ?? "PENDING"}`)}
                    </Badge>
                    {row.status === "FAILED" && row.error && (
                      <span className="block text-xs text-destructive">{row.error}</span>
                    )}
                  </td>
                  <td className="py-2 text-right">
                    {row.status === "DONE" && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          void downloadFile(
                            `/api/v1/report-exports/${row.id}/download/`,
                            row.filename || "rapport",
                          ).catch(() => toast.error(t("common.unexpectedError")))
                        }
                      >
                        {t("reports.download")}
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <p className="text-xs text-muted-foreground">{t("reports.retention")}</p>
      </section>
    </div>
  );
}
