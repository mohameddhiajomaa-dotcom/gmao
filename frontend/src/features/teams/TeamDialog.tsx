import { zodResolver } from "@hookform/resolvers/zod";
import type { TFunction } from "i18next";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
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
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useEmployeeOptions } from "@/features/employees/api";
import { useTrades } from "@/features/people-settings/api";
import { applyFieldErrors } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useSaveTeam, type Team } from "./api";

function makeSchema(t: TFunction) {
  const required = t("validation.required");
  return z.object({
    site: z.string().min(1, required),
    code: z
      .string()
      .trim()
      .min(1, required)
      .max(20, t("validation.maxLength", { max: 20 })),
    name: z
      .string()
      .trim()
      .min(1, required)
      .max(150, t("validation.maxLength", { max: 150 })),
    specialty: z.string(),
    leader: z.string(),
  });
}

type FormValues = z.infer<ReturnType<typeof makeSchema>>;

/** Équipe d'un site : spécialité et chef, choisi parmi le personnel actif du site. */
export function TeamDialog({
  team,
  defaultSite,
  onOpenChange,
}: {
  team?: Team;
  defaultSite?: string | null;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const sites = (me?.sites ?? []).filter((site) =>
    hasPerm(me, team ? "people.change_team" : "people.add_team", site.id),
  );
  const { data: trades = [] } = useTrades();
  const save = useSaveTeam();
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t)),
    defaultValues: {
      site: team?.site ?? defaultSite ?? (sites.length === 1 ? sites[0].id : ""),
      code: team?.code ?? "",
      name: team?.name ?? "",
      specialty: team?.specialty ?? "",
      leader: team?.leader ?? "",
    },
  });
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;
  const site = useWatch({ control, name: "site" });
  const { data: people = [] } = useEmployeeOptions(site || null);

  async function onSubmit(values: FormValues) {
    setFormError(null);
    try {
      await save.mutateAsync({
        id: team?.id,
        body: {
          site: values.site,
          code: values.code,
          name: values.name,
          specialty: values.specialty || null,
          leader: values.leader || null,
        },
      });
      toast.success(t("teams.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{team ? t("teams.editTitle") : t("teams.new")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <Field id="team-site" label={t("teams.site")} error={errors.site?.message}>
            <NativeSelect
              id="team-site"
              className="w-full"
              disabled={Boolean(team)}
              {...register("site")}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {sites.map((option) => (
                <NativeSelectOption key={option.id} value={option.id}>
                  {option.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <div className="grid grid-cols-[1fr_2fr] gap-4">
            <Field id="team-code" label={t("teams.code")} error={errors.code?.message}>
              <Input id="team-code" {...register("code")} />
            </Field>
            <Field id="team-name" label={t("teams.name")} error={errors.name?.message}>
              <Input id="team-name" {...register("name")} />
            </Field>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              id="team-specialty"
              label={t("teams.specialty")}
              error={errors.specialty?.message}
            >
              <NativeSelect id="team-specialty" className="w-full" {...register("specialty")}>
                <NativeSelectOption value="">—</NativeSelectOption>
                {trades.map((trade) => (
                  <NativeSelectOption key={trade.id} value={trade.id}>
                    {trade.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="team-leader" label={t("teams.leader")} error={errors.leader?.message}>
              <NativeSelect id="team-leader" className="w-full" {...register("leader")}>
                <NativeSelectOption value="">—</NativeSelectOption>
                {people.map((person) => (
                  <NativeSelectOption key={person.id} value={person.id}>
                    {person.full_name}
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
      </DialogContent>
    </Dialog>
  );
}
