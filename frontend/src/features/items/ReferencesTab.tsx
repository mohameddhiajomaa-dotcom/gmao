import { zodResolver } from "@hookform/resolvers/zod";
import type { TFunction } from "i18next";
import { Pencil, Trash2 } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { z } from "zod";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Field } from "@/components/form/Field";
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useCompanyOptions } from "@/features/companies/api";
import { applyFieldErrors, isApiError } from "@/lib/api/errors";
import { referenceTypeEnumValues } from "@/lib/api/schema";
import { useOrgPermission } from "@/lib/auth/permissions";
import { useDeleteReference, useItemReferences, useSaveReference, type ItemReference } from "./api";

type ReferenceType = ItemReference["reference_type"];

/** Références d'un article chez un fabricant (OEM), le constructeur ou un fournisseur. */
export function ReferencesTab({ itemId }: { itemId: string }) {
  const { t } = useTranslation();
  const { data: references = [], isPending } = useItemReferences(itemId);
  const canAdd = useOrgPermission("inventory.add_itemreference");
  const canChange = useOrgPermission("inventory.change_itemreference");
  const canDelete = useOrgPermission("inventory.delete_itemreference");
  const remove = useDeleteReference(itemId);
  const [editing, setEditing] = useState<ItemReference | "new" | null>(null);
  const [deleting, setDeleting] = useState<ItemReference | null>(null);

  async function handleDelete() {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success(t("items.references.deleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <section className="grid gap-2" aria-labelledby="item-references">
      <div className="flex items-center justify-between gap-2">
        <h2 id="item-references" className="font-medium">
          {t("items.references.title")}
        </h2>
        {canAdd && (
          <Button size="sm" onClick={() => setEditing("new")}>
            {t("items.references.add")}
          </Button>
        )}
      </div>
      <p className="text-sm text-muted-foreground">{t("items.references.internalHint")}</p>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : references.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("items.references.empty")}</p>
      ) : (
        <div className="rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{t("items.references.type")}</TableHead>
                <TableHead>{t("items.references.company")}</TableHead>
                <TableHead>{t("items.references.reference")}</TableHead>
                {(canChange || canDelete) && <TableHead className="w-24" />}
              </TableRow>
            </TableHeader>
            <TableBody>
              {references.map((ref) => (
                <TableRow key={ref.id}>
                  <TableCell>{t(`items.references.types.${ref.reference_type}`)}</TableCell>
                  <TableCell>{ref.company_name ?? "—"}</TableCell>
                  <TableCell className="font-mono">{ref.reference}</TableCell>
                  {(canChange || canDelete) && (
                    <TableCell className="flex gap-1">
                      {canChange && (
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={t("items.references.edit", { reference: ref.reference })}
                          onClick={() => setEditing(ref)}
                        >
                          <Pencil className="size-4" aria-hidden />
                        </Button>
                      )}
                      {canDelete && (
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={t("items.references.delete", { reference: ref.reference })}
                          onClick={() => setDeleting(ref)}
                        >
                          <Trash2 className="size-4" aria-hidden />
                        </Button>
                      )}
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      {editing && (
        <ReferenceDialog
          itemId={itemId}
          reference={editing === "new" ? undefined : editing}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t("items.references.deleteTitle", { reference: deleting?.reference ?? "" })}
        description={t("items.references.deleteDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </section>
  );
}

function makeSchema(t: TFunction) {
  return z.object({
    reference_type: z.enum(referenceTypeEnumValues as [ReferenceType, ...ReferenceType[]]),
    company: z.string(),
    reference: z
      .string()
      .trim()
      .min(1, t("validation.required"))
      .max(100, t("validation.maxLength", { max: 100 })),
  });
}

type FormValues = z.infer<ReturnType<typeof makeSchema>>;

function ReferenceDialog({
  itemId,
  reference,
  onOpenChange,
}: {
  itemId: string;
  reference?: ItemReference;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const save = useSaveReference(itemId);
  const { data: companies = [] } = useCompanyOptions();
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t)),
    defaultValues: {
      reference_type: reference?.reference_type ?? "OEM",
      company: reference?.company ?? "",
      reference: reference?.reference ?? "",
    },
  });
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: FormValues) {
    setFormError(null);
    const body = {
      reference_type: values.reference_type,
      company: values.company || null,
      reference: values.reference,
    };
    try {
      await save.mutateAsync({ id: reference?.id, body });
      toast.success(t("items.references.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {reference ? t("items.references.editTitle") : t("items.references.add")}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              id="reference-type"
              label={t("items.references.type")}
              error={errors.reference_type?.message}
            >
              <NativeSelect id="reference-type" className="w-full" {...register("reference_type")}>
                {referenceTypeEnumValues.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`items.references.types.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field
              id="reference-company"
              label={t("items.references.company")}
              error={errors.company?.message}
            >
              <NativeSelect id="reference-company" className="w-full" {...register("company")}>
                <NativeSelectOption value="">—</NativeSelectOption>
                {companies.map((company) => (
                  <NativeSelectOption key={company.id} value={company.id}>
                    {company.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
          </div>
          <Field
            id="reference-value"
            label={t("items.references.reference")}
            error={errors.reference?.message}
          >
            <Input id="reference-value" {...register("reference")} />
          </Field>
          {formError && (
            <p role="alert" className="text-sm text-destructive">
              {formError}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={isSubmitting}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
