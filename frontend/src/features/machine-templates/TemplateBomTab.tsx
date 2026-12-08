import { zodResolver } from "@hookform/resolvers/zod";
import type { TFunction } from "i18next";
import { Pencil, Trash2 } from "lucide-react";
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { z } from "zod";
import { ConfirmDialog } from "@/components/ConfirmDialog";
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ItemPicker, type ItemOption } from "@/features/items/ItemPicker";
import { applyFieldErrors, isApiError } from "@/lib/api/errors";
import {
  useDeleteTemplateBomLine,
  useSaveTemplateBomLine,
  useTemplateBom,
  useTemplateNodes,
  type MachineTemplate,
  type TemplateBomLine,
  type TemplateNode,
} from "./api";

/** Nomenclature d'un modèle (SPEC § 4), copiée sur chaque machine créée depuis lui. */
export function TemplateBomTab({
  template,
  canEdit,
}: {
  template: MachineTemplate;
  canEdit: boolean;
}) {
  const { t, i18n } = useTranslation();
  const { data: lines = [], isPending } = useTemplateBom(template.id);
  const { data: nodes = [] } = useTemplateNodes(template.id);
  const remove = useDeleteTemplateBomLine(template.id);
  const [editing, setEditing] = useState<TemplateBomLine | "new" | null>(null);
  const [deleting, setDeleting] = useState<TemplateBomLine | null>(null);
  const format = (value: string) =>
    new Intl.NumberFormat(i18n.resolvedLanguage ?? "fr", { maximumFractionDigits: 3 }).format(
      Number(value),
    );

  async function handleDelete() {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success(t("bom.deleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <section className="grid gap-3" aria-labelledby="template-bom">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="template-bom" className="font-medium">
          {t("templates.bom.title")}
        </h2>
        {canEdit && <Button onClick={() => setEditing("new")}>{t("bom.add")}</Button>}
      </div>
      {!canEdit && template.status !== "DRAFT" && (
        <p className="text-sm text-muted-foreground">{t("templates.bom.readOnly")}</p>
      )}
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : lines.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("bom.empty")}</p>
      ) : (
        <div className="rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{t("bom.node")}</TableHead>
                <TableHead>{t("bom.item")}</TableHead>
                <TableHead>{t("bom.designation")}</TableHead>
                <TableHead>{t("bom.quantity")}</TableHead>
                <TableHead>{t("bom.position")}</TableHead>
                {canEdit && <TableHead className="w-24" />}
              </TableRow>
            </TableHeader>
            <TableBody>
              {lines.map((line) => (
                <TableRow key={line.id}>
                  <TableCell className="font-mono">
                    {line.node_suffix ?? t("templates.bom.machineLevel")}
                  </TableCell>
                  <TableCell className="font-mono">{line.item_code}</TableCell>
                  <TableCell>{line.item_name}</TableCell>
                  <TableCell>{format(line.installed_quantity)}</TableCell>
                  <TableCell className="font-mono">{line.position_ref}</TableCell>
                  {canEdit && (
                    <TableCell className="flex gap-1">
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={t("bom.edit", { code: line.item_code })}
                        onClick={() => setEditing(line)}
                      >
                        <Pencil className="size-4" aria-hidden />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={t("bom.delete", { code: line.item_code })}
                        onClick={() => setDeleting(line)}
                      >
                        <Trash2 className="size-4" aria-hidden />
                      </Button>
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      {editing && (
        <TemplateBomLineDialog
          templateId={template.id}
          nodes={nodes}
          line={editing === "new" ? undefined : editing}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t("bom.deleteTitle", { code: deleting?.item_code ?? "" })}
        description={t("bom.deleteDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </section>
  );
}

const QUANTITY = /^\d+([.,]\d{1,3})?$/;

function makeSchema(t: TFunction) {
  return z
    .object({
      node: z.string(),
      item: z.custom<ItemOption | null>(),
      installed_quantity: z
        .string()
        .trim()
        .refine(
          (value) => QUANTITY.test(value) && Number(value.replace(",", ".")) > 0,
          t("bom.quantityFormat"),
        ),
      position_ref: z
        .string()
        .trim()
        .max(30, t("validation.maxLength", { max: 30 })),
    })
    .superRefine((values, context) => {
      if (!values.item) {
        context.addIssue({ code: "custom", path: ["item"], message: t("validation.required") });
      }
    });
}

type FormValues = z.infer<ReturnType<typeof makeSchema>>;

function TemplateBomLineDialog({
  templateId,
  nodes,
  line,
  onOpenChange,
}: {
  templateId: string;
  nodes: TemplateNode[];
  line?: TemplateBomLine;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const save = useSaveTemplateBomLine(templateId);
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t)),
    defaultValues: {
      node: line?.node ?? "",
      item: line ? { id: line.item, code: line.item_code, name: line.item_name } : null,
      installed_quantity: line ? String(Number(line.installed_quantity)) : "",
      position_ref: line?.position_ref ?? "",
    },
  });
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: FormValues) {
    setFormError(null);
    const body = {
      node: values.node || null,
      item: values.item?.id ?? "",
      installed_quantity: values.installed_quantity.replace(",", "."),
      position_ref: values.position_ref,
    };
    try {
      await save.mutateAsync({ id: line?.id, body });
      toast.success(t("bom.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{line ? t("bom.editTitle") : t("bom.add")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <Field id="template-bom-node" label={t("bom.node")} error={errors.node?.message}>
            <NativeSelect id="template-bom-node" className="w-full" {...register("node")}>
              <NativeSelectOption value="">{t("templates.bom.machineLevel")}</NativeSelectOption>
              {nodes.map((node) => (
                <NativeSelectOption key={node.id} value={node.id}>
                  {`${node.code_suffix} · ${node.name}`}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <div className="grid gap-1">
            <Controller
              control={control}
              name="item"
              render={({ field }) => (
                <ItemPicker
                  id="template-bom-item"
                  label={t("bom.item")}
                  value={field.value ?? null}
                  onChange={field.onChange}
                  disabled={Boolean(line)}
                />
              )}
            />
            {errors.item?.message && (
              <p className="text-sm text-destructive">{errors.item.message}</p>
            )}
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              id="template-bom-quantity"
              label={t("bom.quantity")}
              error={errors.installed_quantity?.message}
            >
              <Input
                id="template-bom-quantity"
                inputMode="decimal"
                {...register("installed_quantity")}
              />
            </Field>
            <Field
              id="template-bom-position"
              label={t("bom.position")}
              error={errors.position_ref?.message}
            >
              <Input id="template-bom-position" {...register("position_ref")} />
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
