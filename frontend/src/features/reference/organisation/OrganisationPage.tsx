import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { z } from "zod";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { applyFieldErrors } from "@/lib/api/errors";
import { useOrgPermission } from "@/lib/auth/permissions";
import { meQuery } from "@/lib/auth/session";
import { countryName } from "@/lib/geo";
import { ShiftsSection } from "./ShiftsSection";

type Organisation = components["schemas"]["OrganisationSettings"];
type OrganisationInput = components["schemas"]["PatchedOrganisationSettingsRequest"];

function useOrganisation() {
  return useQuery({
    queryKey: ["organisation"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/organisation/");
      if (error || !data) throw error ?? new Error("Organisation indisponible");
      return data;
    },
  });
}

function useSaveOrganisation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: OrganisationInput) => {
      const { data, error } = await api.PATCH("/api/v1/organisation/", { body });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["organisation"] });
      // Le profil porte la devise et le fuseau de l'organisation.
      await queryClient.invalidateQueries({ queryKey: meQuery.queryKey });
    },
  });
}

export function OrganisationPage() {
  const { t } = useTranslation();
  const { data: organisation } = useOrganisation();
  if (!organisation) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  return <OrganisationForm key={organisation.id} organisation={organisation} />;
}

function OrganisationForm({ organisation }: { organisation: Organisation }) {
  const { t, i18n } = useTranslation();
  const canEdit = useOrgPermission("core.change_organisation");
  const save = useSaveOrganisation();
  const schema = useMemo(
    () =>
      z.object({
        name: z.string().trim().min(1, t("validation.required")).max(200),
        currency: z
          .string()
          .trim()
          .regex(/^[A-Za-z]{3}$/, t("validation.currency")),
        timezone: z.string().trim().min(1, t("validation.required")),
        default_language: z.enum(["fr", "en"]),
      }),
    [t],
  );
  type Values = z.infer<typeof schema>;
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: organisation.name,
      currency: organisation.currency,
      timezone: organisation.timezone,
      default_language: organisation.default_language,
    },
  });
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: Values) {
    setFormError(null);
    try {
      await save.mutateAsync({ ...values, currency: values.currency.toUpperCase() });
      toast.success(t("organisation.saved"));
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <div className="grid max-w-2xl gap-4">
      <h1 className="text-2xl font-semibold">{t("organisation.title")}</h1>
      <Card>
        <CardContent className="pt-6">
          <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
            <dl className="grid grid-cols-2 gap-4 text-sm">
              <div>
                <dt className="text-muted-foreground">{t("organisation.code")}</dt>
                <dd className="font-mono">{organisation.code}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">{t("organisation.country")}</dt>
                <dd>{countryName(organisation.country, i18n.resolvedLanguage ?? "fr")}</dd>
              </div>
            </dl>
            <fieldset disabled={!canEdit} className="grid gap-4">
              <Field
                id="organisation-name"
                label={t("organisation.name")}
                error={errors.name?.message}
              >
                <Input id="organisation-name" {...register("name")} />
              </Field>
              <div className="grid grid-cols-2 gap-4">
                <Field
                  id="organisation-currency"
                  label={t("organisation.currency")}
                  error={errors.currency?.message}
                >
                  <Input id="organisation-currency" maxLength={3} {...register("currency")} />
                </Field>
                <Field
                  id="organisation-language"
                  label={t("organisation.defaultLanguage")}
                  error={errors.default_language?.message}
                >
                  <NativeSelect
                    id="organisation-language"
                    className="w-full"
                    {...register("default_language")}
                  >
                    <NativeSelectOption value="fr">Français</NativeSelectOption>
                    <NativeSelectOption value="en">English</NativeSelectOption>
                  </NativeSelect>
                </Field>
              </div>
              <Field
                id="organisation-timezone"
                label={t("organisation.timezone")}
                error={errors.timezone?.message}
              >
                <Input id="organisation-timezone" {...register("timezone")} />
              </Field>
            </fieldset>
            {formError && (
              <p role="alert" className="text-sm text-destructive">
                {formError}
              </p>
            )}
            {canEdit && (
              <div>
                <Button type="submit" disabled={isSubmitting}>
                  {t("common.save")}
                </Button>
              </div>
            )}
          </form>
        </CardContent>
      </Card>
      <ShiftsSection />
    </div>
  );
}
