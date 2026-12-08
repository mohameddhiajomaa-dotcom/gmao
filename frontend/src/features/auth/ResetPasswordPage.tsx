import { zodResolver } from "@hookform/resolvers/zod";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import type { z } from "zod";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/client";
import { applyFieldErrors } from "@/lib/api/errors";
import { makeNewPasswordSchema } from "./password-schema";

export function ResetPasswordPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { uid, token } = useSearch({ from: "/password-reset/confirm" });
  const schema = useMemo(() => makeNewPasswordSchema(t), [t]);
  type Values = z.infer<typeof schema>;
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { new_password: "", confirmation: "" },
  });
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: Values) {
    setFormError(null);
    const { error } = await api.POST("/api/v1/auth/password/reset/confirm/", {
      body: { uid: uid ?? "", token: token ?? "", new_password: values.new_password },
    });
    if (error) {
      setFormError(applyFieldErrors(error, form.setError));
      return;
    }
    toast.success(t("password.resetDone"));
    await navigate({ to: "/login", search: {} });
  }

  return (
    <main className="flex min-h-svh items-center justify-center bg-muted/40 p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle>{t("password.resetTitle")}</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4">
          {!uid || !token ? (
            <p role="alert" className="text-sm text-destructive">
              {t("password.incompleteLink")}
            </p>
          ) : (
            <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
              <Field
                id="new-password"
                label={t("password.new")}
                error={errors.new_password?.message}
              >
                <Input
                  id="new-password"
                  type="password"
                  autoComplete="new-password"
                  {...register("new_password")}
                />
              </Field>
              <Field
                id="new-password-confirmation"
                label={t("password.confirmation")}
                error={errors.confirmation?.message}
              >
                <Input
                  id="new-password-confirmation"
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
              <Button type="submit" disabled={isSubmitting}>
                {t("password.savePassword")}
              </Button>
            </form>
          )}
          <Link to="/password-reset" className="text-sm text-muted-foreground underline">
            {t("password.askNewLink")}
          </Link>
        </CardContent>
      </Card>
    </main>
  );
}
