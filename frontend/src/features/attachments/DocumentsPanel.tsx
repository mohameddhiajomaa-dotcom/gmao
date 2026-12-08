import type { ColumnDef } from "@tanstack/react-table";
import { Download, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { DataTable } from "@/components/data-table/DataTable";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { downloadFile } from "@/lib/api/files";
import { documentKindEnumValues } from "@/lib/api/schema";
import { applyFieldErrors, isApiError } from "@/lib/api/errors";
import { useMe } from "@/lib/auth/session";
import { formatTimestamp } from "@/features/audit/format";
import { useDeleteDocument, useDocuments, useUploadDocument, type AttachedDocument } from "./api";
import type { DocumentGroup } from "./groups";

function humanSize(bytes: number, language: string): string {
  const units = ["o", "Ko", "Mo", "Go"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${new Intl.NumberFormat(language, { maximumFractionDigits: 1 }).format(value)} ${units[unit]}`;
}

type Props = { target: string; canEdit: boolean; groups?: DocumentGroup[] };

/** Pièces jointes d'un objet : liste, téléchargement, ajout et suppression. Avec `groups`, les
 *  documents sont rangés par groupe et l'ajout se fait par un bouton visible (fenêtre). */
export function DocumentsPanel({ target, canEdit, groups }: Props) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const { data, isPending } = useDocuments(target);
  const remove = useDeleteDocument(target);
  const [toDelete, setToDelete] = useState<AttachedDocument | null>(null);
  const [adding, setAdding] = useState<string | null>(null);
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";

  function reportError(error: unknown) {
    toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
  }

  const columns: ColumnDef<AttachedDocument>[] = [
    {
      accessorKey: "kind",
      header: t("documents.kind"),
      cell: (info) => t(`documents.kinds.${info.getValue<string>()}`),
    },
    { accessorKey: "title", header: t("documents.title") },
    { accessorKey: "original_name", header: t("documents.file") },
    {
      accessorKey: "size_bytes",
      header: t("documents.size"),
      cell: (info) => humanSize(info.getValue<number>(), language),
    },
    {
      accessorKey: "created_at",
      header: t("documents.added_at"),
      cell: ({ row }) =>
        `${formatTimestamp(row.original.created_at, language, timeZone)} · ${row.original.created_by?.full_name ?? t("audit.system")}`,
    },
    {
      id: "actions",
      header: "",
      cell: ({ row }) => (
        <div className="flex justify-end gap-1">
          <Button
            size="icon"
            variant="ghost"
            aria-label={t("documents.download", { title: row.original.title })}
            onClick={() =>
              void downloadFile(
                `/api/v1/documents/${row.original.id}/download/`,
                row.original.original_name,
              ).catch(reportError)
            }
          >
            <Download className="size-4" aria-hidden />
          </Button>
          {canEdit && (
            <Button
              size="icon"
              variant="ghost"
              aria-label={t("documents.delete", { title: row.original.title })}
              onClick={() => setToDelete(row.original)}
            >
              <Trash2 className="size-4" aria-hidden />
            </Button>
          )}
        </div>
      ),
    },
  ];

  const classified = new Set(groups?.flatMap((group) => group.kinds) ?? []);
  const kindsOf = (group: DocumentGroup) =>
    group.kinds.length > 0
      ? group.kinds
      : documentKindEnumValues.filter((kind) => !classified.has(kind));
  const rows = data ?? [];

  return (
    <div className="grid gap-4">
      {groups ? (
        <>
          {canEdit && (
            <div className="flex justify-end">
              <Button onClick={() => setAdding(kindsOf(groups[0]!)[0] ?? "OTHER")}>
                <Plus className="size-4" aria-hidden />
                {t("documents.addDocument")}
              </Button>
            </div>
          )}
          {isPending ? (
            <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
          ) : rows.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("documents.empty")}</p>
          ) : (
            groups.map((group) => {
              const kinds = kindsOf(group);
              const own = rows.filter((row) => kinds.includes(row.kind));
              if (own.length === 0) return null;
              const label = t(`documents.groups.${group.key}`);
              return (
                <section
                  key={group.key}
                  aria-labelledby={`documents-${group.key}`}
                  className="grid gap-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <h3 id={`documents-${group.key}`} className="font-medium">
                      {label}
                    </h3>
                    {canEdit && (
                      <Button
                        size="sm"
                        variant="ghost"
                        aria-label={t("documents.addTo", { group: label })}
                        onClick={() => setAdding(kinds[0] ?? "OTHER")}
                      >
                        <Plus className="size-4" aria-hidden />
                      </Button>
                    )}
                  </div>
                  <DataTable
                    columns={columns}
                    data={own}
                    isPending={false}
                    emptyLabel={t("documents.empty")}
                  />
                </section>
              );
            })
          )}
        </>
      ) : (
        <>
          <DataTable
            columns={columns}
            data={data}
            isPending={isPending}
            emptyLabel={t("documents.empty")}
          />
          {canEdit && (
            <UploadForm
              target={target}
              defaultKind="OTHER"
              className="grid items-end gap-3 rounded-md border p-3 sm:grid-cols-[1fr_1fr_1fr_auto]"
            />
          )}
        </>
      )}
      {adding !== null && (
        <Dialog open onOpenChange={(open) => !open && setAdding(null)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>{t("documents.addDocument")}</DialogTitle>
            </DialogHeader>
            <UploadForm
              target={target}
              defaultKind={adding}
              className="grid gap-3"
              onDone={() => setAdding(null)}
            />
          </DialogContent>
        </Dialog>
      )}
      <ConfirmDialog
        open={toDelete !== null}
        onOpenChange={(open) => !open && setToDelete(null)}
        title={t("documents.deleteTitle", { title: toDelete?.title ?? "" })}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={() =>
          toDelete
            ? remove
                .mutateAsync(toDelete.id)
                .then(() => void toast.success(t("documents.deleted")), reportError)
            : undefined
        }
      />
    </div>
  );
}

function UploadForm({
  target,
  defaultKind,
  className,
  onDone,
}: {
  target: string;
  defaultKind: string;
  className: string;
  onDone?: () => void;
}) {
  const { t } = useTranslation();
  const upload = useUploadDocument(target);
  const [kind, setKind] = useState(defaultKind);
  const [title, setTitle] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});

  async function handleUpload() {
    const missing: Record<string, string> = {};
    if (!title.trim()) missing.title = t("validation.required");
    if (!file) missing.file = t("validation.required");
    setErrors(missing);
    if (!file || Object.keys(missing).length) return;
    try {
      await upload.mutateAsync({ kind, title: title.trim(), file });
      toast.success(t("documents.added"));
      setTitle("");
      setFile(null);
      onDone?.();
    } catch (error) {
      const fieldErrors: Record<string, string> = {};
      const message = applyFieldErrors(error, (field, { message: text }) => {
        fieldErrors[String(field)] = text ?? "";
      });
      setErrors(fieldErrors);
      if (message) toast.error(message);
    }
  }

  return (
    <div className={className}>
      <Field id="document-kind" label={t("documents.kind")}>
        <NativeSelect
          id="document-kind"
          className="w-full"
          value={kind}
          onChange={(event) => setKind(event.target.value)}
        >
          {documentKindEnumValues.map((value) => (
            <NativeSelectOption key={value} value={value}>
              {t(`documents.kinds.${value}`)}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </Field>
      <Field id="document-title" label={t("documents.title")} error={errors.title}>
        <Input
          id="document-title"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
        />
      </Field>
      <Field id="document-file" label={t("documents.file")} error={errors.file}>
        <Input
          id="document-file"
          type="file"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
      </Field>
      <Button disabled={upload.isPending} onClick={() => void handleUpload()}>
        {t("documents.add")}
      </Button>
    </div>
  );
}
