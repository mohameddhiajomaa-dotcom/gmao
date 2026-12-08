import { zodResolver } from "@hookform/resolvers/zod";
import type { ColumnDef } from "@tanstack/react-table";
import { Star } from "lucide-react";
import { useMemo, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { z } from "zod";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { DataTable } from "@/components/data-table/DataTable";
import { Field } from "@/components/form/Field";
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
import { contactRoleEnumValues } from "@/lib/api/schema";
import { applyFieldErrors, isApiError } from "@/lib/api/errors";
import { useContacts, useDeleteContact, useSaveContact, type Contact } from "./api";

type Props = { companyId: string; canEdit: boolean };

export function ContactsTab({ companyId, canEdit }: Props) {
  const { t } = useTranslation();
  const { data, isPending } = useContacts(companyId);
  const remove = useDeleteContact(companyId);
  const [dialog, setDialog] = useState<{ open: boolean; contact?: Contact }>({ open: false });
  const [toDelete, setToDelete] = useState<Contact | null>(null);

  async function handleDelete(contact: Contact) {
    try {
      await remove.mutateAsync(contact.id);
      toast.success(t("contacts.deleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  const columns: ColumnDef<Contact>[] = [
    {
      accessorKey: "full_name",
      header: t("contacts.fullName"),
      cell: ({ row }) => (
        <span className="flex items-center gap-1">
          {row.original.is_primary && (
            <Star
              className="size-4 fill-amber-400 text-amber-500"
              aria-label={t("contacts.primary")}
            />
          )}
          {row.original.full_name}
        </span>
      ),
    },
    {
      accessorKey: "role",
      header: t("contacts.role"),
      cell: (info) => t(`contacts.roles.${info.getValue<string>()}`),
    },
    { accessorKey: "phone", header: t("contacts.phone") },
    { accessorKey: "mobile", header: t("contacts.mobile") },
    { accessorKey: "email", header: t("contacts.email") },
    {
      id: "actions",
      header: "",
      cell: ({ row }) =>
        canEdit && (
          <div className="flex justify-end gap-2">
            <Button
              size="sm"
              variant="outline"
              onClick={() => setDialog({ open: true, contact: row.original })}
            >
              {t("common.edit")}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setToDelete(row.original)}>
              {t("common.delete")}
            </Button>
          </div>
        ),
    },
  ];

  return (
    <div className="grid gap-4">
      {canEdit && (
        <div>
          <Button onClick={() => setDialog({ open: true })}>{t("contacts.new")}</Button>
        </div>
      )}
      <DataTable
        columns={columns}
        data={data}
        isPending={isPending}
        emptyLabel={t("contacts.empty")}
      />
      {dialog.open && (
        <ContactFormDialog
          companyId={companyId}
          contact={dialog.contact}
          onOpenChange={(open) => !open && setDialog({ open: false })}
        />
      )}
      <ConfirmDialog
        open={toDelete !== null}
        onOpenChange={(open) => !open && setToDelete(null)}
        title={t("contacts.deleteTitle", { name: toDelete?.full_name ?? "" })}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={() => (toDelete ? handleDelete(toDelete) : undefined)}
      />
    </div>
  );
}

type DialogProps = {
  companyId: string;
  contact?: Contact;
  onOpenChange: (open: boolean) => void;
};

function ContactFormDialog({ companyId, contact, onOpenChange }: DialogProps) {
  const { t } = useTranslation();
  const save = useSaveContact(companyId);
  const schema = useMemo(
    () =>
      z.object({
        full_name: z.string().trim().min(1, t("validation.required")).max(150),
        role: z.enum(contactRoleEnumValues),
        phone: z.string().trim().max(30),
        mobile: z.string().trim().max(30),
        email: z.union([z.literal(""), z.string().trim().email(t("validation.email"))]),
        is_primary: z.boolean(),
      }),
    [t],
  );
  type Values = z.infer<typeof schema>;
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      full_name: contact?.full_name ?? "",
      role: contact?.role ?? "COMMERCIAL",
      phone: contact?.phone ?? "",
      mobile: contact?.mobile ?? "",
      email: contact?.email ?? "",
      is_primary: contact?.is_primary ?? false,
    },
  });
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: Values) {
    setFormError(null);
    try {
      await save.mutateAsync({ id: contact?.id, values });
      toast.success(t("contacts.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{contact ? t("contacts.editTitle") : t("contacts.createTitle")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <Field id="contact-name" label={t("contacts.fullName")} error={errors.full_name?.message}>
            <Input id="contact-name" {...register("full_name")} />
          </Field>
          <Field id="contact-role" label={t("contacts.role")}>
            <NativeSelect id="contact-role" className="w-full" {...register("role")}>
              {contactRoleEnumValues.map((role) => (
                <NativeSelectOption key={role} value={role}>
                  {t(`contacts.roles.${role}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field id="contact-phone" label={t("contacts.phone")} error={errors.phone?.message}>
              <Input id="contact-phone" {...register("phone")} />
            </Field>
            <Field id="contact-mobile" label={t("contacts.mobile")} error={errors.mobile?.message}>
              <Input id="contact-mobile" {...register("mobile")} />
            </Field>
          </div>
          <Field id="contact-email" label={t("contacts.email")} error={errors.email?.message}>
            <Input id="contact-email" type="email" {...register("email")} />
          </Field>
          <div className="flex items-center gap-2">
            <Controller
              control={control}
              name="is_primary"
              render={({ field }) => (
                <Checkbox
                  id="contact-primary"
                  checked={field.value}
                  onCheckedChange={(checked) => field.onChange(checked === true)}
                />
              )}
            />
            <Label htmlFor="contact-primary">{t("contacts.primary")}</Label>
          </div>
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
