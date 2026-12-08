import { Controller, type Control, type FieldValues, type Path } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Field } from "@/components/form/Field";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { CHARACTERISTIC_FIELDS, MANAGEMENT_DEFAULT_FIELDS } from "./characteristics";

type Props<T extends FieldValues> = {
  control: Control<T>;
  /** Préfixe des noms de champs : "" pour la machine, "machine_defaults." pour un modèle. */
  prefix: string;
  idPrefix: string;
  errors?: Partial<Record<string, { message?: string }>>;
  /** Ajoute le coût horaire d'arrêt et la valeur de remplacement (valeurs par défaut d'un modèle). */
  withManagement?: boolean;
};

/**
 * Caractéristiques d'une machine (SPEC 2.1) : alimentation, dimensions et poids, cadence,
 * régime d'exploitation. Partagées par la fiche machine et l'éditeur de modèle ; l'appelant
 * fournit la grille.
 */
export function CharacteristicsFields<T extends FieldValues>({
  control,
  prefix,
  idPrefix,
  errors,
  withManagement = false,
}: Props<T>) {
  const { t } = useTranslation();
  const names = withManagement
    ? [...CHARACTERISTIC_FIELDS, ...MANAGEMENT_DEFAULT_FIELDS]
    : CHARACTERISTIC_FIELDS;

  return (
    <>
      {names.map((name) => {
        const id = `${idPrefix}-${name}`;
        if (name === "water_required") {
          return (
            <div key={name} className="flex items-center gap-2 self-end pb-2">
              <Controller
                control={control}
                name={`${prefix}${name}` as Path<T>}
                render={({ field }) => (
                  <Checkbox
                    id={id}
                    checked={field.value === true}
                    onCheckedChange={(checked) => field.onChange(checked === true)}
                  />
                )}
              />
              <Label htmlFor={id}>{t(`assets.fields.${name}`)}</Label>
            </div>
          );
        }
        return (
          <Field
            key={name}
            id={id}
            label={t(`assets.fields.${name}`)}
            error={errors?.[name]?.message}
          >
            <Controller
              control={control}
              name={`${prefix}${name}` as Path<T>}
              render={({ field }) => (
                <Input
                  id={id}
                  inputMode="decimal"
                  value={String(field.value ?? "")}
                  onChange={field.onChange}
                  onBlur={field.onBlur}
                />
              )}
            />
          </Field>
        );
      })}
    </>
  );
}
