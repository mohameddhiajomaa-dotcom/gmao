import { useNavigate } from "@tanstack/react-router";
import { useImperativeHandle, useRef, useState, type RefObject } from "react";
import { useForm, useWatch } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { DialogFooter } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useAssetClass } from "@/features/asset-classes/api";
import { useSiteLocations } from "@/features/locations/api";
import {
  useInstantiate,
  useTemplateNodes,
  useTemplates,
  type MachineTemplate,
} from "@/features/machine-templates/api";
import { applyFieldErrors } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import {
  attributeErrors,
  effectiveAttributes,
  toAttributeFormValues,
  toAttributePayload,
  type AttributeFormValues,
} from "./attribute-values";
import { AttributeFields } from "./AttributeFields";

type Props = {
  onOpenChange: (open: boolean) => void;
  siteId?: string;
  locationId?: string;
  templateId?: string;
};

/** Choix d'un modèle actif, puis le formulaire de la machine à créer depuis ce modèle. */
export function FromTemplateForm({ onOpenChange, siteId, locationId, templateId }: Props) {
  const { t } = useTranslation();
  const { data: templates = [] } = useTemplates("ACTIVE");
  const [selectedId, setSelectedId] = useState(templateId ?? "");
  const template = templates.find((candidate) => candidate.id === selectedId);
  // Saisie gardée d'un modèle à l'autre (le formulaire est remonté : audit, défaut 26).
  const handle = useRef<FormHandle | null>(null);
  const [kept, setKept] = useState<Kept>({});

  return (
    <div className="grid gap-4">
      <Field id="instantiate-template" label={t("assets.template")}>
        <NativeSelect
          id="instantiate-template"
          className="w-full"
          value={selectedId}
          onChange={(event) => {
            const values = handle.current?.values();
            if (values) {
              const { attributes: _attributes, ...rest } = values; // eslint-disable-line @typescript-eslint/no-unused-vars
              setKept(rest);
            }
            setSelectedId(event.target.value);
          }}
        >
          <NativeSelectOption value="">—</NativeSelectOption>
          {templates.map((option) => (
            <NativeSelectOption key={option.id} value={option.id}>
              {`${option.code} v${option.version} — ${option.name}`}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </Field>
      {template && (
        <TemplateMachineForm
          key={template.id}
          template={template}
          siteId={siteId}
          locationId={locationId}
          onOpenChange={onOpenChange}
          kept={kept}
          handle={handle}
        />
      )}
    </div>
  );
}

type Kept = Partial<Omit<FormValues, "attributes">>;
type FormHandle = { values: () => FormValues };

function TemplateMachineForm({
  template,
  ...props
}: Omit<Props, "templateId"> & {
  template: MachineTemplate;
  kept: Kept;
  handle: RefObject<FormHandle | null>;
}) {
  const { t } = useTranslation();
  const { data: family } = useAssetClass(template.asset_class);
  if (!family) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  return (
    <TemplateMachineFormBody
      template={template}
      attributes={effectiveAttributes(family)}
      {...props}
    />
  );
}

type FormValues = {
  site: string;
  location: string;
  code: string;
  name: string;
  serial_number: string;
  manufacture_year: string;
  commissioning_date: string;
  attributes: AttributeFormValues;
};

function TemplateMachineFormBody({
  template,
  attributes,
  siteId,
  locationId,
  onOpenChange,
  kept,
  handle,
}: Omit<Props, "templateId"> & {
  template: MachineTemplate;
  attributes: ReturnType<typeof effectiveAttributes>;
  kept: Kept;
  handle: RefObject<FormHandle | null>;
}) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const sites = (me?.sites ?? []).filter((site) => hasPerm(me, "assets.add_asset", site.id));
  const { data: nodes = [] } = useTemplateNodes(template.id);
  const instantiate = useInstantiate(template.id);
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<FormValues>({
    defaultValues: {
      site: siteId ?? (sites.length === 1 ? sites[0].id : ""),
      location: locationId ?? "",
      code: "",
      name: "",
      serial_number: "",
      manufacture_year: "",
      commissioning_date: "",
      ...kept,
      attributes: toAttributeFormValues(attributes, template.attributes),
    },
  });
  useImperativeHandle(handle, () => ({ values: () => form.getValues() }), [form]);
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;
  const site = useWatch({ control, name: "site" });
  const code = useWatch({ control, name: "code" });
  const { data: locations = [] } = useSiteLocations(site || undefined);
  const preview = nodes
    .slice(0, 3)
    .map((node) => `${code.trim() || "…"}${node.code_suffix}`)
    .join(", ");

  async function onSubmit(values: FormValues) {
    setFormError(null);
    let invalid = false;
    if (!values.site) {
      form.setError("site", { type: "manual", message: t("validation.required") });
      invalid = true;
    }
    if (!values.code.trim()) {
      form.setError("code", { type: "manual", message: t("validation.required") });
      invalid = true;
    }
    if (values.manufacture_year && !/^\d{4}$/.test(values.manufacture_year)) {
      form.setError("manufacture_year", { type: "manual", message: t("validation.integer") });
      invalid = true;
    }
    for (const [attribute, message] of attributeErrors(attributes, values.attributes, t)) {
      form.setError(`attributes.${attribute}`, { type: "manual", message });
      invalid = true;
    }
    if (invalid) return;
    try {
      const created = await instantiate.mutateAsync({
        site: values.site,
        location: values.location || null,
        code: values.code.trim(),
        name: values.name.trim(),
        serial_number: values.serial_number.trim(),
        manufacture_year: values.manufacture_year ? Number(values.manufacture_year) : null,
        commissioning_date: values.commissioning_date || null,
        attributes: toAttributePayload(attributes, values.attributes),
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
      <p className="rounded-md border bg-muted/40 p-3 text-sm">
        {t("assets.willCopy", {
          composition: `${t("templates.subAssemblies", {
            count: template.sub_assembly_count,
          })}, ${t("templates.components", { count: template.component_count })}`,
        })}
        {nodes.length > 0 && (
          <span className="block font-mono text-xs text-muted-foreground">
            {nodes.length > 3 ? `${preview}, …` : preview}
          </span>
        )}
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="instantiate-site" label={t("assets.site")} error={errors.site?.message}>
          <NativeSelect id="instantiate-site" className="w-full" {...register("site")}>
            <NativeSelectOption value="">—</NativeSelectOption>
            {sites.map((option) => (
              <NativeSelectOption key={option.id} value={option.id}>
                {option.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field
          id="instantiate-location"
          label={t("assets.location")}
          error={errors.location?.message}
        >
          <NativeSelect
            id="instantiate-location"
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
        <Field id="instantiate-code" label={t("assets.code")} error={errors.code?.message}>
          <Input id="instantiate-code" {...register("code")} />
        </Field>
        <Field id="instantiate-name" label={t("assets.name")} error={errors.name?.message}>
          <Input id="instantiate-name" placeholder={template.name} {...register("name")} />
        </Field>
        <Field id="instantiate-serial" label={t("assets.serialNumber")}>
          <Input id="instantiate-serial" {...register("serial_number")} />
        </Field>
        <Field
          id="instantiate-year"
          label={t("assets.fields.manufacture_year")}
          error={errors.manufacture_year?.message}
        >
          <Input id="instantiate-year" inputMode="numeric" {...register("manufacture_year")} />
        </Field>
        <Field id="instantiate-commissioning" label={t("assets.fields.commissioning_date")}>
          <Input id="instantiate-commissioning" type="date" {...register("commissioning_date")} />
        </Field>
      </div>
      <AttributeFields
        attributes={attributes}
        control={control}
        errors={errors.attributes as Partial<Record<string, { message?: string }>>}
        idPrefix="instantiate-attribute"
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
