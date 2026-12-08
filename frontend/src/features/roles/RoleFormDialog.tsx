import { zodResolver } from "@hookform/resolvers/zod";
import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { z } from "zod";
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
import { applyFieldErrors } from "@/lib/api/errors";

export type RoleIdentity = { code: string; name: string };

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  submitLabel: string;
  onSubmit: (values: RoleIdentity) => Promise<void>;
};

/** Code et nom d'un rôle, pour une création ou une duplication. */
export function RoleFormDialog({ open, onOpenChange, title, submitLabel, onSubmit }: Props) {
  const { t } = useTranslation();
  const schema = useMemo(
    () =>
      z.object({
        code: z
          .string()
          .trim()
          .regex(/^[a-z][a-z0-9_]{1,49}$/, t("validation.roleCode")),
        name: z
          .string()
          .trim()
          .min(1, t("validation.required"))
          .max(100, t("validation.maxLength", { max: 100 })),
      }),
    [t],
  );
  const form = useForm<RoleIdentity>({
    resolver: zodResolver(schema),
    defaultValues: { code: "", name: "" },
  });
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;

  async function submit(values: RoleIdentity) {
    setFormError(null);
    try {
      await onSubmit(values);
      form.reset();
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(submit)} noValidate className="grid gap-4">
          <Field id="role-code" label={t("roles.code")} error={errors.code?.message}>
            <Input id="role-code" {...register("code")} />
          </Field>
          <Field id="role-name" label={t("roles.name")} error={errors.name?.message}>
            <Input id="role-name" {...register("name")} />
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
              {submitLabel}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
