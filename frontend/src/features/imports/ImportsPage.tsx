import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { DataTable } from "@/components/data-table/DataTable";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { downloadFile } from "@/lib/api/files";
import { isApiError } from "@/lib/api/errors";
import { useMe } from "@/lib/auth/session";
import { formatTimestamp } from "@/features/audit/format";
import {
  useImportHistory,
  useImportJob,
  useImportResources,
  useStartImport,
  type ImportJob,
} from "./api";

/** Erreur d'une ligne du rapport (champ JSON `errors` de l'import). */
type ImportError = { row: number; column: string; message: string };

export function ImportsPage() {
  const { t } = useTranslation();
  const { data: resources } = useImportResources();
  if (!resources) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  if (resources.length === 0)
    return <p className="text-muted-foreground">{t("imports.noneAllowed")}</p>;
  return <ImportForm resources={resources} />;
}

function ImportForm({
  resources,
}: {
  resources: NonNullable<ReturnType<typeof useImportResources>["data"]>;
}) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [resource, setResource] = useState(resources[0].resource);
  const [file, setFile] = useState<File | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const start = useStartImport();
  const { data: job } = useImportJob(jobId);
  const { data: history = [] } = useImportHistory();
  const current = resources.find((item) => item.resource === resource) ?? resources[0];
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";

  function reportError(error: unknown) {
    toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
  }

  async function handleImport() {
    if (!file) {
      toast.error(t("imports.chooseFile"));
      return;
    }
    try {
      const created = await start.mutateAsync({ resource, file });
      setJobId(created.id);
    } catch (error) {
      const fieldError = isApiError(error) ? Object.values(error.errors ?? {}).flat()[0] : null;
      if (fieldError) toast.error(String(fieldError));
      else reportError(error);
    }
  }

  const errorColumns: ColumnDef<ImportError>[] = [
    { accessorKey: "row", header: t("imports.row") },
    { accessorKey: "column", header: t("imports.column") },
    { accessorKey: "message", header: t("imports.error") },
  ];
  const historyColumns: ColumnDef<ImportJob>[] = [
    {
      accessorKey: "created_at",
      header: t("imports.date"),
      cell: (info) => formatTimestamp(info.getValue<string>(), language, timeZone),
    },
    { accessorKey: "original_name", header: t("imports.file") },
    {
      accessorKey: "status",
      header: t("imports.status"),
      cell: (info) => t(`imports.statuses.${info.getValue<string>()}`),
    },
    {
      id: "rows",
      header: t("imports.rows"),
      cell: ({ row }) => `${row.original.rows_ok} / ${row.original.rows_total}`,
    },
  ];
  const running = job && (job.status === "PENDING" || job.status === "RUNNING");

  return (
    <div className="grid max-w-4xl gap-4">
      <h1 className="text-2xl font-semibold">{t("imports.title")}</h1>
      <Card>
        <CardContent className="grid gap-4 pt-6">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="import-resource" label={t("imports.resource")}>
              <NativeSelect
                id="import-resource"
                className="w-full"
                value={resource}
                onChange={(event) => setResource(event.target.value)}
              >
                {resources.map((item) => (
                  <NativeSelectOption key={item.resource} value={item.resource}>
                    {item.label}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <div className="flex items-end">
              <Button
                variant="outline"
                onClick={() =>
                  void downloadFile(
                    `/api/v1/imports/templates/${resource}/`,
                    `modele-${resource}.xlsx`,
                  ).catch(reportError)
                }
              >
                {t("imports.template")}
              </Button>
            </div>
          </div>
          <div className="grid gap-1 text-sm">
            <p className="font-medium">{t("imports.expectedColumns")}</p>
            <ul className="flex flex-wrap gap-1">
              {current.columns.map((column) => (
                <li key={column.key}>
                  <Badge variant={column.required ? "default" : "outline"} title={column.help}>
                    {column.required
                      ? t("imports.requiredColumn", { header: column.header })
                      : column.header}
                  </Badge>
                </li>
              ))}
            </ul>
          </div>
          <div className="grid items-end gap-4 sm:grid-cols-[1fr_auto]">
            <Field id="import-file" label={t("imports.file")} hint={t("imports.fileHint")}>
              <Input
                id="import-file"
                type="file"
                accept=".xlsx,.csv"
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              />
            </Field>
            <Button
              disabled={start.isPending || Boolean(running)}
              onClick={() => void handleImport()}
            >
              {t("imports.run")}
            </Button>
          </div>
        </CardContent>
      </Card>
      {job && (
        <Card>
          <CardContent className="grid gap-3 pt-6">
            <p className="font-medium">{t(`imports.statuses.${job.status}`)}</p>
            {job.status === "DONE" && (
              <p className="text-sm">
                {t("imports.summary", { ok: job.rows_ok, total: job.rows_total })}
              </p>
            )}
            {(job.errors as ImportError[]).length > 0 && (
              <DataTable
                columns={errorColumns}
                data={job.errors as ImportError[]}
                isPending={false}
                emptyLabel=""
              />
            )}
          </CardContent>
        </Card>
      )}
      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("imports.history")}</h2>
        <DataTable
          columns={historyColumns}
          data={history}
          isPending={false}
          emptyLabel={t("imports.noHistory")}
        />
      </section>
    </div>
  );
}
