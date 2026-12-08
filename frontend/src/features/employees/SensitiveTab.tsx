import { ShieldAlert } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { applyFieldErrors } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import type { Employee } from "./api";
import { EmployeeRatesSection } from "./EmployeeRatesSection";
import { PrivacySection } from "./PrivacySection";
import { useSaveEmergencyContact, useSensitive, type EmergencyContact } from "./sensitive-api";

/** Données sensibles (SPEC 9.1, 9.12) : rien n'est demandé avant « Afficher » (E31). */
export function SensitiveTab({ employee }: { employee: Employee }) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const [shown, setShown] = useState(false);
  const canContact = hasPerm(me, "people.view_emergencycontact", employee.site);
  const canRates = hasPerm(me, "people.view_employeerate", employee.site);

  return (
    <div className="grid gap-6">
      <div
        role="note"
        className="flex items-start gap-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
      >
        <ShieldAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
        <span>{t("sensitive.notice")}</span>
      </div>
      {!shown ? (
        <div>
          <Button onClick={() => setShown(true)}>{t("sensitive.show")}</Button>
        </div>
      ) : (
        <>
          {canContact && <EmergencyContactSection employee={employee} />}
          {canRates && <EmployeeRatesSection employee={employee} />}
        </>
      )}
      <PrivacySection employee={employee} />
    </div>
  );
}

function EmergencyContactSection({ employee }: { employee: Employee }) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const { data, isPending } = useSensitive(employee.id);
  const canEdit = hasPerm(me, "people.change_emergencycontact", employee.site);

  return (
    <section className="grid gap-3">
      <h2 className="text-lg font-semibold">{t("sensitive.contact")}</h2>
      {isPending || !data ? (
        <p className="text-muted-foreground">{t("common.loading")}</p>
      ) : canEdit ? (
        <ContactForm employee={employee} contact={data.emergency_contact ?? null} />
      ) : data.emergency_contact ? (
        <dl className="grid max-w-xl grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="text-muted-foreground">{t("sensitive.contactName")}</dt>
          <dd>{data.emergency_contact.full_name}</dd>
          <dt className="text-muted-foreground">{t("sensitive.relationship")}</dt>
          <dd>{data.emergency_contact.relationship || "—"}</dd>
          <dt className="text-muted-foreground">{t("sensitive.contactPhone")}</dt>
          <dd>{data.emergency_contact.phone}</dd>
        </dl>
      ) : (
        <p className="text-sm text-muted-foreground">{t("sensitive.noContact")}</p>
      )}
    </section>
  );
}

function ContactForm({
  employee,
  contact,
}: {
  employee: Employee;
  contact: EmergencyContact | null;
}) {
  const { t } = useTranslation();
  const save = useSaveEmergencyContact(employee.id);
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<EmergencyContact>({
    defaultValues: {
      full_name: contact?.full_name ?? "",
      relationship: contact?.relationship ?? "",
      phone: contact?.phone ?? "",
    },
  });
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: EmergencyContact) {
    setFormError(null);
    try {
      await save.mutateAsync(values);
      toast.success(t("sensitive.contactSaved"));
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid max-w-3xl gap-4">
      <div className="grid gap-4 sm:grid-cols-3">
        <Field
          id="contact-name"
          label={t("sensitive.contactName")}
          error={errors.full_name?.message}
        >
          <Input id="contact-name" maxLength={150} {...register("full_name")} />
        </Field>
        <Field
          id="contact-relationship"
          label={t("sensitive.relationship")}
          error={errors.relationship?.message}
        >
          <Input id="contact-relationship" maxLength={50} {...register("relationship")} />
        </Field>
        <Field id="contact-phone" label={t("sensitive.contactPhone")} error={errors.phone?.message}>
          <Input id="contact-phone" maxLength={30} {...register("phone")} />
        </Field>
      </div>
      <p className="text-xs text-muted-foreground">{t("sensitive.clearHint")}</p>
      {formError && (
        <p role="alert" className="text-sm text-destructive">
          {formError}
        </p>
      )}
      <div>
        <Button type="submit" disabled={isSubmitting}>
          {t("sensitive.saveContact")}
        </Button>
      </div>
    </form>
  );
}
