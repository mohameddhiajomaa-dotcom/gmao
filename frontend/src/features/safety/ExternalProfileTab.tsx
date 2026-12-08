import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorMessage } from "@/features/purchasing/messages";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useExternalProfile, useSaveExternalProfile, type ExternalProfile } from "./api";

type Person = { id: string; site: string; employer_company_name?: string | null };

const FIELDS = [
  ["prevention_plan_ref", "text"],
  ["prevention_plan_valid_until", "date"],
  ["intervention_start", "date"],
  ["intervention_end", "date"],
  ["access_badge", "text"],
] as const;

/** Fiche personnel › « Externe » (lot 23.1) : plan de prévention, période, badge. */
export function ExternalProfileTab({ employee }: { employee: Person }) {
  const { t } = useTranslation();
  const { data: profile } = useExternalProfile(employee.id);
  if (!profile) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  return <ProfileForm key={JSON.stringify(profile)} employee={employee} profile={profile} />;
}

function ProfileForm({ employee, profile }: { employee: Person; profile: ExternalProfile }) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const canEdit = hasPerm(me, "people.change_externalworkerprofile", employee.site);
  const save = useSaveExternalProfile(employee.id);
  const [form, setForm] = useState<Record<string, string>>(() =>
    Object.fromEntries(FIELDS.map(([name]) => [name, (profile[name] as string | null) ?? ""])),
  );

  async function submit() {
    try {
      await save.mutateAsync(
        Object.fromEntries(
          FIELDS.map(([name, kind]) => [name, kind === "date" ? form[name] || null : form[name]]),
        ) as ExternalProfile,
      );
      toast.success(t("safety.profileSaved"));
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <section className="grid max-w-2xl gap-3">
      <p className="text-sm">
        {t("safety.company")} : <strong>{employee.employer_company_name ?? "—"}</strong>
      </p>
      <p className="text-sm text-muted-foreground">{t("safety.rule14")}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {FIELDS.map(([name, kind]) => (
          <Field key={name} id={`external-${name}`} label={t(`safety.fields.${name}`)}>
            <Input
              id={`external-${name}`}
              type={kind}
              value={form[name]}
              disabled={!canEdit}
              onChange={(event) =>
                setForm((current) => ({ ...current, [name]: event.target.value }))
              }
            />
          </Field>
        ))}
      </div>
      {canEdit && (
        <div>
          <Button disabled={save.isPending} onClick={() => void submit()}>
            {t("common.save")}
          </Button>
        </div>
      )}
    </section>
  );
}
