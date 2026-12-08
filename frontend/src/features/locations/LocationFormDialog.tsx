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
import { Textarea } from "@/components/ui/textarea";
import { applyFieldErrors } from "@/lib/api/errors";
import { locationTypeEnumValues } from "@/lib/api/schema";
import { useCreateLocation, useUpdateLocation, type Location, type LocationType } from "./api";
import { allowedTypes } from "./labels";

function makeSchema(t: TFunction) {
  const required = t("validation.required");
  return z.object({
    code: z
      .string()
      .trim()
      .min(1, required)
      .max(30, t("validation.maxLength", { max: 30 })),
    name: z
      .string()
      .trim()
      .min(1, required)
      .max(150, t("validation.maxLength", { max: 150 })),
    location_type: z.enum(locationTypeEnumValues as [LocationType, ...LocationType[]]),
    floor_number: z
      .string()
      .trim()
      .regex(/^(-?\d+)?$/, t("validation.integer")),
    description: z.string(),
  });
}

type FormValues = z.infer<ReturnType<typeof makeSchema>>;

type Props = {
  onOpenChange: (open: boolean) => void;
  siteId: string;
  /** Parent du nouvel emplacement (vide = racine du site) ; ignoré en modification. */
  parent?: Location | null;
  location?: Location;
  onSaved?: (location: Location) => void;
};

/** Création ou modification d'un emplacement ; seuls les types permis par l'ordre sont proposés. */
export function LocationFormDialog({ onOpenChange, siteId, parent, location, onSaved }: Props) {
  const { t } = useTranslation();
  const chain: LocationType[] = location
    ? location.ancestors.map((ancestor) => ancestor.location_type)
    : parent
      ? [...parent.ancestors.map((ancestor) => ancestor.location_type), parent.location_type]
      : [];
  const types = allowedTypes(chain);
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t)),
    defaultValues: {
      code: location?.code ?? "",
      name: location?.name ?? "",
      location_type: location?.location_type ?? types[0],
      floor_number: location?.floor_number != null ? String(location.floor_number) : "",
      description: location?.description ?? "",
    },
  });
  const create = useCreateLocation();
  const update = useUpdateLocation(location?.id ?? "");
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;
  const type = useWatch({ control, name: "location_type" });

  async function onSubmit(values: FormValues) {
    setFormError(null);
    const body = {
      code: values.code,
      name: values.name,
      location_type: values.location_type,
      floor_number:
        values.location_type === "FLOOR" && values.floor_number !== ""
          ? Number(values.floor_number)
          : null,
      description: values.description,
    };
    try {
      const saved = location
        ? await update.mutateAsync(body)
        : await create.mutateAsync({ site: siteId, parent: parent?.id ?? null, ...body });
      toast.success(t("locations.saved"));
      onOpenChange(false);
      onSaved?.(saved);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {location ? t("locations.editTitle") : t("locations.createTitle")}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <div className="grid grid-cols-2 gap-4">
            <Field
              id="location-type"
              label={t("locations.type")}
              error={errors.location_type?.message}
            >
              <NativeSelect id="location-type" className="w-full" {...register("location_type")}>
                {types.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`locations.types.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="location-code" label={t("locations.code")} error={errors.code?.message}>
              <Input id="location-code" {...register("code")} />
            </Field>
          </div>
          <Field id="location-name" label={t("locations.name")} error={errors.name?.message}>
            <Input id="location-name" {...register("name")} />
          </Field>
          {type === "FLOOR" && (
            <Field
              id="location-floor"
              label={t("locations.floorNumber")}
              hint={t("locations.floorHint")}
              error={errors.floor_number?.message}
            >
              <Input id="location-floor" inputMode="numeric" {...register("floor_number")} />
            </Field>
          )}
          <Field
            id="location-description"
            label={t("locations.description")}
            error={errors.description?.message}
          >
            <Textarea id="location-description" rows={3} {...register("description")} />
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
