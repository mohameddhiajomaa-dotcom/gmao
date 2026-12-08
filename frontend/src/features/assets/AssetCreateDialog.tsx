import { zodResolver } from "@hookform/resolvers/zod";
import { useNavigate } from "@tanstack/react-router";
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
import { useAssetClass, useAssetClasses } from "@/features/asset-classes/api";
import { useCompanyOptions } from "@/features/companies/api";
import { useSiteLocations } from "@/features/locations/api";
import { applyFieldErrors } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCreateAsset } from "./api";
import {
  attributeErrors,
  effectiveAttributes,
  toAttributePayload,
  type AttributeFormValues,
} from "./attribute-values";
import { AttributeFields } from "./AttributeFields";
import { FromTemplateForm } from "./FromTemplateForm";

function makeSchema(t: TFunction) {
  const required = t("validation.required");
  return z.object({
    site: z.string().min(1, required),
    location: z.string(),
    asset_class: z.string().min(1, required),
    code: z
      .string()
      .trim()
      .min(1, required)
      .max(40, t("validation.maxLength", { max: 40 })),
    name: z
      .string()
      .trim()
      .min(1, required)
      .max(200, t("validation.maxLength", { max: 200 })),
    manufacturer: z.string(),
    model: z.string(),
    serial_number: z.string(),
    // Contrôlés à part (obligatoires, nombres) : les champs dépendent de la famille choisie.
    attributes: z.record(z.string(), z.unknown()),
  });
}

type FormValues = z.infer<ReturnType<typeof makeSchema>>;

type Props = {
  onOpenChange: (open: boolean) => void;
  /** Site et emplacement préremplis (« Installer une machine ici » de l'explorateur). */
  siteId?: string;
  locationId?: string;
  /** Ouvre directement en mode « Depuis un modèle » (bouton de l'éditeur de modèle). */
  templateId?: string;
};

/** Nouvelle machine : vierge, ou depuis un modèle actif (arbre copié). */
export function AssetCreateDialog({ onOpenChange, siteId, locationId, templateId }: Props) {
  const { t } = useTranslation();
  const [mode, setMode] = useState<"blank" | "template">(templateId ? "template" : "blank");
  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t("assets.createTitle")}</DialogTitle>
        </DialogHeader>
        <div className="flex gap-2" role="group" aria-label={t("assets.creationMode")}>
          {(["blank", "template"] as const).map((value) => (
            <Button
              key={value}
              type="button"
              size="sm"
              variant={mode === value ? "default" : "outline"}
              aria-pressed={mode === value}
              onClick={() => setMode(value)}
            >
              {t(value === "blank" ? "assets.blankMachine" : "assets.fromTemplate")}
            </Button>
          ))}
        </div>
        {mode === "blank" ? (
          <BlankMachineForm onOpenChange={onOpenChange} siteId={siteId} locationId={locationId} />
        ) : (
          <FromTemplateForm
            onOpenChange={onOpenChange}
            siteId={siteId}
            locationId={locationId}
            templateId={templateId}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}

/** Machine vierge : site, emplacement, famille et ses attributs. */
function BlankMachineForm({ onOpenChange, siteId, locationId }: Omit<Props, "templateId">) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const sites = (me?.sites ?? []).filter((site) => hasPerm(me, "assets.add_asset", site.id));
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t)),
    defaultValues: {
      site: siteId ?? (sites.length === 1 ? sites[0].id : ""),
      location: locationId ?? "",
      asset_class: "",
      code: "",
      name: "",
      manufacturer: "",
      model: "",
      serial_number: "",
      attributes: {},
    },
  });
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;
  const site = useWatch({ control, name: "site" });
  const familyId = useWatch({ control, name: "asset_class" });
  const { data: families = [] } = useAssetClasses("MACHINE_FAMILY");
  const { data: family } = useAssetClass(familyId || undefined);
  const { data: locations = [] } = useSiteLocations(site || undefined);
  const { data: builders = [] } = useCompanyOptions("MACHINE_BUILDER");
  const create = useCreateAsset();
  const [formError, setFormError] = useState<string | null>(null);
  const attributes = familyId && family?.id === familyId ? effectiveAttributes(family) : [];

  async function onSubmit(values: FormValues) {
    setFormError(null);
    const invalid = attributeErrors(attributes, values.attributes as AttributeFormValues, t);
    if (invalid.length > 0) {
      for (const [code, message] of invalid) {
        form.setError(`attributes.${code}`, { type: "manual", message });
      }
      return;
    }
    try {
      const created = await create.mutateAsync({
        site: values.site,
        node_type: "MACHINE",
        location: values.location || null,
        asset_class: values.asset_class,
        code: values.code,
        name: values.name,
        manufacturer: values.manufacturer || null,
        model: values.model,
        serial_number: values.serial_number,
        attributes: toAttributePayload(attributes, values.attributes as AttributeFormValues),
      });
      toast.success(t("assets.created"));
      onOpenChange(false);
      await navigate({ to: "/assets/$assetId", params: { assetId: created.id } });
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="asset-site" label={t("assets.site")} error={errors.site?.message}>
          <NativeSelect id="asset-site" className="w-full" {...register("site")}>
            <NativeSelectOption value="">—</NativeSelectOption>
            {sites.map((option) => (
              <NativeSelectOption key={option.id} value={option.id}>
                {option.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field id="asset-location" label={t("assets.location")} error={errors.location?.message}>
          <NativeSelect
            id="asset-location"
            className="w-full"
            disabled={!site}
            {...register("location")}
          >
            <NativeSelectOption value="">{t("assets.notInstalled")}</NativeSelectOption>
            {locations.map((row) => (
              <NativeSelectOption key={row.id} value={row.id}>
                {`${row.code} · ${row.name}`}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
      </div>
      <div className="grid gap-4 sm:grid-cols-[1fr_1fr_2fr]">
        <Field id="asset-family" label={t("assets.family")} error={errors.asset_class?.message}>
          <NativeSelect id="asset-family" className="w-full" {...register("asset_class")}>
            <NativeSelectOption value="">—</NativeSelectOption>
            {families.map((option) => (
              <NativeSelectOption key={option.id} value={option.id}>
                {option.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field id="asset-code" label={t("assets.code")} error={errors.code?.message}>
          <Input id="asset-code" {...register("code")} />
        </Field>
        <Field id="asset-name" label={t("assets.name")} error={errors.name?.message}>
          <Input id="asset-name" {...register("name")} />
        </Field>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field
          id="asset-manufacturer"
          label={t("assets.manufacturer")}
          error={errors.manufacturer?.message}
        >
          <NativeSelect id="asset-manufacturer" className="w-full" {...register("manufacturer")}>
            <NativeSelectOption value="">—</NativeSelectOption>
            {builders.map((company) => (
              <NativeSelectOption key={company.id} value={company.id}>
                {company.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field id="asset-model" label={t("assets.model")} error={errors.model?.message}>
          <Input id="asset-model" {...register("model")} />
        </Field>
        <Field
          id="asset-serial"
          label={t("assets.serialNumber")}
          error={errors.serial_number?.message}
        >
          <Input id="asset-serial" {...register("serial_number")} />
        </Field>
      </div>
      <AttributeFields
        attributes={attributes}
        control={control}
        errors={errors.attributes as Partial<Record<string, { message?: string }>>}
        idPrefix="asset-create-attribute"
      />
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
          {t("common.create")}
        </Button>
      </DialogFooter>
    </form>
  );
}
