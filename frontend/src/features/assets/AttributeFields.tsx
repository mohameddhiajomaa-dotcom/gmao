import { Controller, type Control, type FieldValues, type Path } from "react-hook-form";
import { Field } from "@/components/form/Field";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useAllUnits, type AssetClassAttribute } from "@/features/asset-classes/api";

type Props<T extends FieldValues> = {
  attributes: AssetClassAttribute[];
  control: Control<T>;
  /** Erreurs de `attributes`, par code d'attribut. */
  errors?: Partial<Record<string, { message?: string }>>;
  disabled?: boolean;
  idPrefix: string;
};

/** Un champ par attribut de la famille (texte, nombre, oui / non, date, liste de choix). */
export function AttributeFields<T extends FieldValues>({
  attributes,
  control,
  errors,
  disabled = false,
  idPrefix,
}: Props<T>) {
  const { data: units = [] } = useAllUnits();
  if (attributes.length === 0) return null;

  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {attributes.map((attribute) => {
        const id = `${idPrefix}-${attribute.code}`;
        const unit = units.find((candidate) => candidate.id === attribute.unit)?.code;
        const label = unit ? `${attribute.label} (${unit})` : attribute.label;
        const name = `attributes.${attribute.code}` as Path<T>;
        if (attribute.data_type === "BOOL") {
          return (
            <div key={attribute.code} className="flex items-center gap-2 self-end pb-2">
              <Controller
                control={control}
                name={name}
                render={({ field }) => (
                  <Checkbox
                    id={id}
                    disabled={disabled}
                    checked={field.value === true}
                    onCheckedChange={(checked) => field.onChange(checked === true)}
                  />
                )}
              />
              <Label htmlFor={id}>{label}</Label>
            </div>
          );
        }
        return (
          <Field
            key={attribute.code}
            id={id}
            label={label}
            error={errors?.[attribute.code]?.message}
          >
            <Controller
              control={control}
              name={name}
              render={({ field }) =>
                attribute.data_type === "CHOICE" ? (
                  <NativeSelect
                    id={id}
                    className="w-full"
                    disabled={disabled}
                    value={String(field.value ?? "")}
                    onChange={field.onChange}
                  >
                    <NativeSelectOption value="">—</NativeSelectOption>
                    {(attribute.choices ?? []).map((choice) => (
                      <NativeSelectOption key={choice} value={choice}>
                        {choice}
                      </NativeSelectOption>
                    ))}
                  </NativeSelect>
                ) : (
                  <Input
                    id={id}
                    disabled={disabled}
                    type={attribute.data_type === "DATE" ? "date" : "text"}
                    inputMode={attribute.data_type === "NUMBER" ? "decimal" : undefined}
                    aria-required={attribute.required || undefined}
                    value={String(field.value ?? "")}
                    onChange={field.onChange}
                  />
                )
              }
            />
          </Field>
        );
      })}
    </div>
  );
}
