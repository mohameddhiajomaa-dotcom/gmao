import type { FieldErrors, UseFormRegister } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Field } from "@/components/form/Field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { rateSourceEnumValues } from "@/lib/api/schema";
import type { RateFieldValues } from "./rate-form";

type Props = {
  idPrefix: string;
  // Formulaires qui étendent ces champs (métier et catégorie en plus) : on reste générique.
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  register: UseFormRegister<any>;
  errors: FieldErrors<RateFieldValues>;
  /** Modification : la date d'effet d'une période ne change plus. */
  dateLocked?: boolean;
};

export function RateFields({ idPrefix, register, errors, dateLocked = false }: Props) {
  const { t } = useTranslation();
  const id = (name: string) => `${idPrefix}-${name}`;
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id={id("cost")} label={t("laborRates.cost")} error={errors.hourly_cost?.message}>
          <Input id={id("cost")} inputMode="decimal" {...register("hourly_cost")} />
        </Field>
        <Field
          id={id("from")}
          label={t("laborRates.validFrom")}
          error={errors.valid_from?.message}
          hint={dateLocked ? undefined : t("laborRates.closesPrevious")}
        >
          <Input id={id("from")} type="date" disabled={dateLocked} {...register("valid_from")} />
        </Field>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id={id("source")} label={t("laborRates.source")} error={errors.source?.message}>
          <NativeSelect id={id("source")} className="w-full" {...register("source")}>
            {rateSourceEnumValues.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`laborRates.sources.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field
          id={id("ref")}
          label={t("laborRates.externalRef")}
          error={errors.external_ref?.message}
        >
          <Input id={id("ref")} {...register("external_ref")} />
        </Field>
      </div>
    </>
  );
}
