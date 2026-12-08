import { Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useForm, type Resolver } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { useAssetClass, useAssetClasses } from "@/features/asset-classes/api";
import {
  attributeErrors,
  effectiveAttributes,
  toAttributeFormValues,
  toAttributePayload,
  type AttributeFormValues,
} from "@/features/assets/attribute-values";
import { AttributeFields } from "@/features/assets/AttributeFields";
import { TEMPLATE_DEFAULT_FIELDS } from "@/features/assets/characteristics";
import { CharacteristicsFields } from "@/features/assets/CharacteristicsFields";
import { HistoryList } from "@/features/audit/HistoryList";
import { useCompanyOptions } from "@/features/companies/api";
import { applyFieldErrors, isApiError } from "@/lib/api/errors";
import { useOrgPermission, usePermission } from "@/lib/auth/permissions";
import { AssetCreateDialog } from "@/features/assets/AssetCreateDialog";
import {
  useActivateTemplate,
  useDeleteTemplate,
  useNewVersion,
  useTemplate,
  useTemplateVersions,
  useUpdateTemplate,
  type MachineTemplate,
} from "./api";
import { Composition, TemplateStatusBadge } from "./labels";
import { TemplateBomTab } from "./TemplateBomTab";
import { TemplateMeasurementPointsTab } from "./TemplateMeasurementPointsTab";
import { TemplatePmPlansTab } from "./TemplatePmPlansTab";
import { TemplateTreeTab } from "./TemplateTreeTab";

/** Éditeur d'un modèle de machine (une version). */
export function TemplatePage({ templateId }: { templateId: string }) {
  const { t } = useTranslation();
  const { data: template } = useTemplate(templateId);
  if (!template) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  return <TemplateSheet template={template} />;
}

function TemplateSheet({ template }: { template: MachineTemplate }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const canChange = useOrgPermission("assets.change_machinetemplate");
  const canAdd = useOrgPermission("assets.add_machinetemplate");
  const canDelete = useOrgPermission("assets.delete_machinetemplate");
  const activate = useActivateTemplate(template.id);
  const newVersion = useNewVersion(template.id);
  const remove = useDeleteTemplate();
  const [deleting, setDeleting] = useState(false);
  const [creatingMachine, setCreatingMachine] = useState(false);
  const canCreateMachine = usePermission("assets.add_asset");
  const isDraft = template.status === "DRAFT";
  const canEdit = canChange && isDraft;

  function report(error: unknown) {
    toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
  }

  async function handleActivate() {
    try {
      await activate.mutateAsync();
      toast.success(t("templates.activated"));
    } catch (error) {
      report(error);
    }
  }

  async function handleNewVersion() {
    try {
      const created = await newVersion.mutateAsync();
      toast.success(t("templates.versionCreated", { version: created.version }));
      await navigate({ to: "/machine-templates/$templateId", params: { templateId: created.id } });
    } catch (error) {
      report(error);
    }
  }

  async function handleDelete() {
    try {
      await remove.mutateAsync(template.id);
      toast.success(t("templates.deleted"));
      await navigate({ to: "/machine-templates" });
    } catch (error) {
      report(error);
    }
  }

  return (
    <div className="grid gap-4">
      <Link to="/machine-templates" className="text-sm text-muted-foreground hover:underline">
        ‹ {t("templates.title")}
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-1">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold">
              <span className="font-mono">{`${template.code} v${template.version}`}</span> ·{" "}
              {template.name}
            </h1>
            <TemplateStatusBadge status={template.status} />
          </div>
          <p className="flex flex-wrap gap-x-4 text-sm text-muted-foreground">
            <span>{template.asset_class_name}</span>
            {template.manufacturer_name && <span>{template.manufacturer_name}</span>}
            <Composition template={template} />
            <span>{t("templates.machinesCreated", { count: template.machine_count })}</span>
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {canChange && isDraft && (
            <Button onClick={() => void handleActivate()}>{t("templates.activate")}</Button>
          )}
          {canCreateMachine && template.status === "ACTIVE" && (
            <Button onClick={() => setCreatingMachine(true)}>{t("templates.createMachine")}</Button>
          )}
          {canAdd && (
            <Button variant="outline" onClick={() => void handleNewVersion()}>
              {t("templates.newVersion")}
            </Button>
          )}
          {canDelete && template.machine_count === 0 && (
            <Button variant="ghost" onClick={() => setDeleting(true)}>
              {t("common.delete")}
            </Button>
          )}
        </div>
      </div>
      {!isDraft && (
        <p className="rounded-md border bg-muted/40 p-3 text-sm">
          {t(`templates.banner.${template.status}`)}
        </p>
      )}
      <Tabs defaultValue="general">
        <TabsList>
          <TabsTrigger value="general">{t("templates.tabs.general")}</TabsTrigger>
          <TabsTrigger value="attributes">{t("templates.tabs.attributes")}</TabsTrigger>
          <TabsTrigger value="tree">{t("templates.tabs.tree")}</TabsTrigger>
          <TabsTrigger value="bom">{t("templates.tabs.bom")}</TabsTrigger>
          <TabsTrigger value="preventive">{t("templates.tabs.preventive")}</TabsTrigger>
          <TabsTrigger value="points">{t("templates.tabs.points")}</TabsTrigger>
          <TabsTrigger value="versions">{t("templates.tabs.versions")}</TabsTrigger>
          <TabsTrigger value="history">{t("templates.tabs.history")}</TabsTrigger>
        </TabsList>
        <TabsContent value="general" className="pt-4">
          <GeneralForm key={template.updated_at} template={template} canEdit={canEdit} />
        </TabsContent>
        <TabsContent value="attributes" className="pt-4">
          <AttributesForm key={template.updated_at} template={template} canEdit={canEdit} />
        </TabsContent>
        <TabsContent value="tree" className="pt-4">
          <TemplateTreeTab template={template} canEdit={canEdit} />
        </TabsContent>
        <TabsContent value="bom" className="pt-4">
          <TemplateBomTab template={template} canEdit={canEdit} />
        </TabsContent>
        <TabsContent value="preventive" className="pt-4">
          <TemplatePmPlansTab template={template} canEdit={canEdit} />
        </TabsContent>
        <TabsContent value="points" className="pt-4">
          <TemplateMeasurementPointsTab template={template} canEdit={canEdit} />
        </TabsContent>
        <TabsContent value="versions" className="pt-4">
          <VersionsTab template={template} />
        </TabsContent>
        <TabsContent value="history" className="pt-4">
          <HistoryList resource="machine-templates" id={template.id} />
        </TabsContent>
      </Tabs>
      {creatingMachine && (
        <AssetCreateDialog templateId={template.id} onOpenChange={setCreatingMachine} />
      )}
      <ConfirmDialog
        open={deleting}
        onOpenChange={setDeleting}
        title={t("templates.deleteTitle", { code: template.code, version: template.version })}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </div>
  );
}

type GeneralValues = {
  name: string;
  asset_class: string;
  manufacturer: string;
  model: string;
  description: string;
  machine_defaults: Record<string, string | boolean>;
};

function GeneralForm({ template, canEdit }: { template: MachineTemplate; canEdit: boolean }) {
  const { t } = useTranslation();
  const update = useUpdateTemplate(template.id);
  const { data: families = [] } = useAssetClasses("MACHINE_FAMILY");
  const { data: builders = [] } = useCompanyOptions("MACHINE_BUILDER");
  const [formError, setFormError] = useState<string | null>(null);
  const defaults = template.machine_defaults as Record<string, unknown>;
  const form = useForm<GeneralValues>({
    // Validation de forme par l'API (erreurs `machine_defaults.<champ>` rattachées aux champs).
    resolver: (async (values: GeneralValues) => ({
      values,
      errors: {},
    })) as Resolver<GeneralValues>,
    defaultValues: {
      name: template.name,
      asset_class: template.asset_class,
      manufacturer: template.manufacturer ?? "",
      model: template.model ?? "",
      description: template.description ?? "",
      machine_defaults: Object.fromEntries(
        TEMPLATE_DEFAULT_FIELDS.map((name) => [
          name,
          name === "water_required" ? defaults[name] === true : String(defaults[name] ?? ""),
        ]),
      ),
    },
  });
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: GeneralValues) {
    setFormError(null);
    const machineDefaults: Record<string, unknown> = {};
    for (const name of TEMPLATE_DEFAULT_FIELDS) {
      const value = values.machine_defaults[name];
      if (typeof value === "boolean") machineDefaults[name] = value;
      else if (value && value.trim()) machineDefaults[name] = value.trim().replace(",", ".");
    }
    try {
      await update.mutateAsync({
        name: values.name,
        asset_class: values.asset_class,
        manufacturer: values.manufacturer || null,
        model: values.model,
        description: values.description,
        machine_defaults: machineDefaults,
      });
      toast.success(t("templates.saved"));
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid max-w-4xl gap-4">
      <fieldset disabled={!canEdit} className="grid gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="template-edit-name" label={t("templates.name")} error={errors.name?.message}>
            <Input id="template-edit-name" {...register("name")} />
          </Field>
          <Field
            id="template-edit-family"
            label={t("templates.family")}
            error={errors.asset_class?.message}
          >
            <NativeSelect id="template-edit-family" className="w-full" {...register("asset_class")}>
              {families.map((family) => (
                <NativeSelectOption key={family.id} value={family.id}>
                  {family.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="template-edit-manufacturer" label={t("templates.manufacturer")}>
            <NativeSelect
              id="template-edit-manufacturer"
              className="w-full"
              {...register("manufacturer")}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {builders.map((company) => (
                <NativeSelectOption key={company.id} value={company.id}>
                  {company.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="template-edit-model" label={t("templates.model")}>
            <Input id="template-edit-model" {...register("model")} />
          </Field>
        </div>
        <Field id="template-edit-description" label={t("templates.description")}>
          <Textarea id="template-edit-description" rows={2} {...register("description")} />
        </Field>
        <fieldset className="grid gap-4 rounded-md border p-4">
          <legend className="px-1 text-sm font-semibold">{t("templates.defaults")}</legend>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <CharacteristicsFields
              control={control}
              prefix="machine_defaults."
              idPrefix="template-default"
              withManagement
              errors={Object.fromEntries(
                Object.entries(errors)
                  .filter(([key]) => key.startsWith("machine_defaults."))
                  .map(([key, value]) => [key.split(".")[1], value as { message?: string }]),
              )}
            />
          </div>
        </fieldset>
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
  );
}

function AttributesForm({ template, canEdit }: { template: MachineTemplate; canEdit: boolean }) {
  const { t } = useTranslation();
  const { data: family } = useAssetClass(template.asset_class);
  if (!family) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  return (
    <AttributesFormBody
      template={template}
      canEdit={canEdit}
      attributes={effectiveAttributes(family)}
    />
  );
}

function AttributesFormBody({
  template,
  canEdit,
  attributes,
}: {
  template: MachineTemplate;
  canEdit: boolean;
  attributes: ReturnType<typeof effectiveAttributes>;
}) {
  const { t } = useTranslation();
  const update = useUpdateTemplate(template.id);
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<{ attributes: AttributeFormValues }>({
    defaultValues: { attributes: toAttributeFormValues(attributes, template.attributes) },
  });

  async function onSubmit(values: { attributes: AttributeFormValues }) {
    setFormError(null);
    // Dans un modèle, un attribut obligatoire peut rester vide (exigé à la création de la machine).
    const optional = attributes.map((attribute) => ({ ...attribute, required: false }));
    const invalid = attributeErrors(optional, values.attributes, t);
    if (invalid.length > 0) {
      for (const [code, message] of invalid) {
        form.setError(`attributes.${code}`, { type: "manual", message });
      }
      return;
    }
    try {
      await update.mutateAsync({ attributes: toAttributePayload(attributes, values.attributes) });
      toast.success(t("templates.saved"));
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  if (attributes.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("templates.noAttributes")}</p>;
  }
  return (
    <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid max-w-4xl gap-4">
      <p className="text-sm text-muted-foreground">{t("templates.attributesHint")}</p>
      <AttributeFields
        attributes={attributes}
        control={form.control}
        errors={form.formState.errors.attributes as Partial<Record<string, { message?: string }>>}
        disabled={!canEdit}
        idPrefix="template-attribute"
      />
      {formError && (
        <p role="alert" className="text-sm text-destructive">
          {formError}
        </p>
      )}
      {canEdit && (
        <div>
          <Button type="submit" disabled={form.formState.isSubmitting}>
            {t("common.save")}
          </Button>
        </div>
      )}
    </form>
  );
}

function VersionsTab({ template }: { template: MachineTemplate }) {
  const { t } = useTranslation();
  const { data: versions = [] } = useTemplateVersions(template.id);
  return (
    <ul className="grid gap-2 text-sm">
      {versions.map((version) => (
        <li key={version.id} className="flex flex-wrap items-center gap-3">
          <Link
            to="/machine-templates/$templateId"
            params={{ templateId: version.id }}
            className="font-mono font-medium hover:underline"
          >
            {`v${version.version}`}
          </Link>
          <TemplateStatusBadge status={version.status} />
          <Composition template={version} />
          <span className="text-muted-foreground">
            {t("templates.machinesCreated", { count: version.machine_count })}
          </span>
        </li>
      ))}
    </ul>
  );
}
