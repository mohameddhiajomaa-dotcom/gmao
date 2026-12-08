import { zodResolver } from "@hookform/resolvers/zod";
import { Link } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { z } from "zod";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/client";

export function ForgotPasswordPage() {
  const { t } = useTranslation();
  const schema = useMemo(
    () =>
      z.object({
        email: z.string().trim().min(1, t("validation.required")).email(t("validation.email")),
      }),
    [t],
  );
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { email: "" },
  });
  const [sent, setSent] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: z.infer<typeof schema>) {
    setFormError(null);
    const { response } = await api.POST("/api/v1/auth/password/reset/", { body: values });
    if (response.status === 429) setFormError(t("password.throttled"));
    else if (!response.ok) setFormError(t("common.unexpectedError"));
    else setSent(true);
  }

  return (
    <main className="flex min-h-svh items-center justify-center bg-muted/40 p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle>{t("password.forgotTitle")}</CardTitle>
          <CardDescription>{t("password.forgotSubtitle")}</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4">
          {sent ? (
            <p role="status" className="text-sm">
              {t("password.linkSent")}
            </p>
          ) : (
            <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
              <Field id="reset-email" label={t("auth.email")} error={errors.email?.message}>
                <Input
                  id="reset-email"
                  type="email"
                  autoComplete="username"
                  {...register("email")}
                />
              </Field>
              {formError && (
                <p role="alert" className="text-sm text-destructive">
                  {formError}
                </p>
              )}
              <Button type="submit" disabled={isSubmitting}>
                {t("password.sendLink")}
              </Button>
            </form>
          )}
          <Link to="/login" search={{}} className="text-sm text-muted-foreground underline">
            {t("password.backToLogin")}
          </Link>
        </CardContent>
      </Card>
    </main>
  );
}
