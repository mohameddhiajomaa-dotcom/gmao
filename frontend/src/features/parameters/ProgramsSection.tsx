import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { useUploadDocument } from "@/features/attachments/api";
import { formatTimestamp } from "@/features/audit/format";
import { errorMessage } from "@/features/purchasing/messages";
import { usePermission } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCreateProgram, usePrograms, type ControllerProgram } from "./api";

const TYPES = ["PLC", "HMI", "ROBOT", "CNC", "DRIVE", "FIRMWARE", "OTHER"] as const;

/** Programmes automates, IHM, robots et firmwares : versions et sauvegardes (lot 18.2). */
export function ProgramsSection({ assetId, siteId }: { assetId: string; siteId: string }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const zone = me?.organisation?.timezone ?? "Africa/Tunis";
  const { data: rows = [] } = usePrograms(assetId);
  const canAdd = usePermission("assets.add_controllerprogram", siteId);
  const [adding, setAdding] = useState<Partial<ControllerProgram> | null>(null);
  return (
    <section className="grid gap-3" aria-labelledby="programs-title">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="grid gap-0.5">
          <h2 id="programs-title" className="text-lg font-semibold">
            {t("programs.title")}
          </h2>
          <p className="text-sm text-muted-foreground">{t("programs.hint")}</p>
        </div>
        {canAdd && (
          <Button size="sm" variant="outline" onClick={() => setAdding({})}>
            {t("programs.add")}
          </Button>
        )}
      </div>
      {rows.length === 0 ? (
        <p className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
          {t("programs.empty")}
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full text-sm" aria-label={t("programs.title")}>
            <thead className="bg-muted/40">
              <tr className="text-left text-muted-foreground">
                <th className="px-3 py-2 font-medium">{t("programs.device")}</th>
                <th className="px-3 py-2 font-medium">{t("programs.version")}</th>
                <th className="px-3 py-2 font-medium">{t("programs.backedUpAt")}</th>
                <th className="px-3 py-2 font-medium">{t("programs.note")}</th>
                <th className="px-3 py-2 font-medium">{t("programs.backup")}</th>
                <th className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr
                  key={row.id}
                  className={row.is_current ? "border-t" : "border-t text-muted-foreground"}
                >
                  <td className="px-3 py-2">
                    <span className="font-medium">{row.device}</span>
                    <span className="block text-xs text-muted-foreground">
                      {t(`programs.types.${row.program_type}`)}
                    </span>
                  </td>
                  <td className="px-3 py-2">
                    <span className="flex items-center gap-1.5">
                      <span className="font-mono">{row.version_label}</span>
                      {row.is_current && <Badge>{t("programs.current")}</Badge>}
                    </span>
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap">
                    {formatTimestamp(row.backed_up_at ?? "", language, zone)}
                    {row.author_name && (
                      <span className="block text-xs text-muted-foreground">{row.author_name}</span>
                    )}
                  </td>
                  <td className="px-3 py-2">{row.change_note}</td>
                  <td className="px-3 py-2">
                    {row.backup_name ? (
                      <span className="grid leading-tight">
                        <span>{row.backup_name}</span>
                        <span
                          className="font-mono text-[10px] text-muted-foreground"
                          title={row.checksum_sha256}
                        >
                          SHA-256 {row.checksum_sha256.slice(0, 12)}…
                        </span>
                      </span>
                    ) : (
                      <span className="text-muted-foreground">{t("programs.noBackup")}</span>
                    )}
                  </td>
                  <td className="px-3 py-2 text-right">
                    {canAdd && row.is_current && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() =>
                          setAdding({ program_type: row.program_type, device: row.device })
                        }
                      >
                        {t("programs.newVersion")}
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {adding && (
        <ProgramDialog assetId={assetId} initial={adding} onClose={() => setAdding(null)} />
      )}
    </section>
  );
}

function ProgramDialog({
  assetId,
  initial,
  onClose,
}: {
  assetId: string;
  initial: Partial<ControllerProgram>;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const create = useCreateProgram();
  const upload = useUploadDocument(`assets.asset:${assetId}`);
  const [type, setType] = useState<string>(initial.program_type ?? "PLC");
  const [device, setDevice] = useState(initial.device ?? "");
  const [version, setVersion] = useState("");
  const [note, setNote] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const document = file
        ? await upload.mutateAsync({ kind: "PLC_BACKUP", title: `${device} ${version}`, file })
        : null;
      await create.mutateAsync({
        asset: assetId,
        program_type: type as ControllerProgram["program_type"],
        device: device.trim(),
        version_label: version.trim(),
        change_note: note.trim(),
        backup_document: document?.id ?? null,
      });
      toast.success(t("programs.saved"));
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("programs.add")}</DialogTitle>
        </DialogHeader>
        <form noValidate onSubmit={submit} className="grid gap-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field id="program-type" label={t("programs.type")}>
              <NativeSelect
                id="program-type"
                className="w-full"
                value={type}
                onChange={(e) => setType(e.target.value)}
              >
                {TYPES.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`programs.types.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="program-version" label={t("programs.version")}>
              <Input
                id="program-version"
                value={version}
                onChange={(e) => setVersion(e.target.value)}
              />
            </Field>
          </div>
          <Field id="program-device" label={t("programs.device")}>
            <Input id="program-device" value={device} onChange={(e) => setDevice(e.target.value)} />
          </Field>
          <Field id="program-note" label={t("programs.note")}>
            <Textarea
              id="program-note"
              rows={2}
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </Field>
          <Field id="program-file" label={t("programs.backupFile")}>
            <Input
              id="program-file"
              type="file"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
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
            <Button
              type="submit"
              disabled={create.isPending || upload.isPending || !device.trim() || !version.trim()}
            >
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
