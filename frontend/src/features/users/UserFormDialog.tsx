import { zodResolver } from "@hookform/resolvers/zod";
import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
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
import { applyFieldErrors } from "@/lib/api/errors";
import { useMe } from "@/lib/auth/session";
import { useSaveUser, type User } from "./api";
import { MembershipsEditor } from "./MembershipsEditor";
import { makeUserSchema, toFormValues, toUserInput, type UserFormValues } from "./schema";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  user?: User;
  canEditAccess: boolean;
};

export function UserFormDialog({ open, onOpenChange, user, canEditAccess }: Props) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const schema = useMemo(() => makeUserSchema(t), [t]);
  const defaults = useMemo(() => toFormValues(user), [user]);
  const form = useForm<UserFormValues>({
    resolver: zodResolver(schema),
    values: defaults,
    // La fiche se recharge après chaque changement d'accès : on garde la saisie en cours.
    resetOptions: { keepDirtyValues: true },
  });
  const save = useSaveUser();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: UserFormValues) {
    setFormError(null);
    try {
      await save.mutateAsync({ id: user?.id, values: toUserInput(values) });
      toast.success(user ? t("users.saved") : t("users.invited"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{user ? t("users.editTitle") : t("users.createTitle")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <Field id="user-email" label={t("users.email")} error={errors.email?.message}>
            <Input id="user-email" type="email" {...register("email")} />
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field
              id="user-first-name"
              label={t("users.firstName")}
              error={errors.first_name?.message}
            >
              <Input id="user-first-name" {...register("first_name")} />
            </Field>
            <Field
              id="user-last-name"
              label={t("users.lastName")}
              error={errors.last_name?.message}
            >
              <Input id="user-last-name" {...register("last_name")} />
            </Field>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <Field id="user-language" label={t("users.language")}>
              <NativeSelect id="user-language" className="w-full" {...register("language")}>
                <NativeSelectOption value="fr">Français</NativeSelectOption>
                <NativeSelectOption value="en">English</NativeSelectOption>
              </NativeSelect>
            </Field>
            <Field
              id="user-default-site"
              label={t("users.defaultSite")}
              error={errors.default_site?.message}
            >
              <NativeSelect id="user-default-site" className="w-full" {...register("default_site")}>
                <NativeSelectOption value="">{t("users.noDefaultSite")}</NativeSelectOption>
                {(me?.sites ?? []).map((site) => (
                  <NativeSelectOption key={site.id} value={site.id}>
                    {site.code} — {site.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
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
        {user && (
          <MembershipsEditor
            userId={user.id}
            memberships={user.memberships}
            canEdit={canEditAccess}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
