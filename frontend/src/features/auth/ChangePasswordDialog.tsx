import { zodResolver } from "@hookform/resolvers/zod";
import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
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
import { api } from "@/lib/api/client";
import { applyFieldErrors } from "@/lib/api/errors";
import { makeNewPasswordSchema } from "./password-schema";

type Props = { open: boolean; onOpenChange: (open: boolean) => void };

export function ChangePasswordDialog({ open, onOpenChange }: Props) {
  const { t } = useTranslation();
  const schema = useMemo(
    () =>
      makeNewPasswordSchema(t).and(
        z.object({ current_password: z.string().min(1, t("validation.required")) }),
      ),
    [t],
  );
  type Values = z.infer<typeof schema>;
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { current_password: "", new_password: "", confirmation: "" },
  });
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    reset,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: Values) {
    setFormError(null);
    const { error } = await api.POST("/api/v1/auth/password/change/", {
      body: { current_password: values.current_password, new_password: values.new_password },
    });
    if (error) {
      setFormError(applyFieldErrors(error, form.setError));
      return;
    }
    toast.success(t("password.changed"));
    reset();
    onOpenChange(false);
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("password.changeTitle")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <Field
            id="current-password"
            label={t("password.current")}
            error={errors.current_password?.message}
          >
            <Input
              id="current-password"
              type="password"
              autoComplete="current-password"
              {...register("current_password")}
            />
          </Field>
          <Field
            id="changed-password"
            label={t("password.new")}
            error={errors.new_password?.message}
          >
            <Input
              id="changed-password"
              type="password"
              autoComplete="new-password"
              {...register("new_password")}
            />
          </Field>
          <Field
            id="changed-password-confirmation"
            label={t("password.confirmation")}
            error={errors.confirmation?.message}
          >
            <Input
              id="changed-password-confirmation"
              type="password"
              autoComplete="new-password"
              {...register("confirmation")}
            />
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
