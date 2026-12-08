import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { errorMessage } from "@/features/purchasing/messages";
import { useMe } from "@/lib/auth/session";
import { hasPerm } from "@/lib/auth/permissions";
import { useImportMeasurements, type ImportReport } from "./api";

/** Import CSV « machine ; point ; valeur ; date » d'un site, avec le rapport des lignes. */
export function ImportTab() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const sites = (me?.sites ?? []).filter((site) =>
    hasPerm(me, "monitoring.add_measurement", site.id),
  );
  const [site, setSite] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [report, setReport] = useState<ImportReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const run = useImportMeasurements();

  async function submit() {
    if (!file) return;
    setError(null);
    try {
      setReport(await run.mutateAsync({ site, file }));
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <div className="grid max-w-2xl gap-3">
      <p className="text-sm text-muted-foreground">{t("monitoring.import.help")}</p>
      <div className="grid gap-1">
        <Label htmlFor="import-site">{t("monitoring.import.site")}</Label>
        <NativeSelect
          id="import-site"
          value={site}
          onChange={(event) => setSite(event.target.value)}
        >
          <NativeSelectOption value="">{t("monitoring.round.chooseSite")}</NativeSelectOption>
          {sites.map((row) => (
            <NativeSelectOption key={row.id} value={row.id}>
              {row.code} — {row.name}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </div>
      <div className="grid gap-1">
        <Label htmlFor="import-file">{t("monitoring.import.file")}</Label>
        <Input
          id="import-file"
          type="file"
          accept=".csv,text/csv"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
      </div>
      <div>
        <Button disabled={!site || !file || run.isPending} onClick={() => void submit()}>
          {t("monitoring.import.run")}
        </Button>
      </div>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      {report && (
        <div className="grid gap-1 rounded-md border p-3 text-sm">
          <p className="font-medium">
            {t("monitoring.import.report", { created: report.created, skipped: report.skipped })}
          </p>
          {report.errors.map((row) => (
            <p key={row.line} className="text-destructive">
              {t("monitoring.import.line", { line: row.line, message: row.message })}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
