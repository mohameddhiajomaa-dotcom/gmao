import { useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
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
import { useSaveAsTemplate } from "@/features/machine-templates/api";
import { isApiError } from "@/lib/api/errors";
import type { Asset } from "./api";

/** Crée un modèle (brouillon) à partir de la machine : famille, caractéristiques, arbre. */
export function SaveAsTemplateDialog({
  asset,
  onOpenChange,
}: {
  asset: Asset;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const save = useSaveAsTemplate(asset.id);
  const [code, setCode] = useState("");
  const [name, setName] = useState(asset.name);
  const [errors, setErrors] = useState<Record<string, string>>({});

  async function submit() {
    const missing: Record<string, string> = {};
    if (!code.trim()) missing.code = t("validation.required");
    if (!name.trim()) missing.name = t("validation.required");
    setErrors(missing);
    if (Object.keys(missing).length > 0) return;
    try {
      const template = await save.mutateAsync({ code: code.trim(), name: name.trim() });
      toast.success(t("assets.savedAsTemplate"));
      onOpenChange(false);
      await navigate({ to: "/machine-templates/$templateId", params: { templateId: template.id } });
    } catch (error) {
      if (isApiError(error)) {
        const fields = Object.fromEntries(
          Object.entries(error.errors ?? {}).map(([key, value]) => [
            key,
            String(Array.isArray(value) ? value[0] : value),
          ]),
        );
        setErrors(Object.keys(fields).length > 0 ? fields : { form: error.detail });
      } else {
        setErrors({ form: t("common.unexpectedError") });
      }
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("assets.saveAsTemplateTitle", { code: asset.code })}</DialogTitle>
        </DialogHeader>
        <p className="text-sm text-muted-foreground">{t("assets.saveAsTemplateHint")}</p>
        <div className="grid gap-4">
          <Field id="save-template-code" label={t("assets.templateCode")} error={errors.code}>
            <Input
              id="save-template-code"
              value={code}
              onChange={(event) => setCode(event.target.value)}
            />
          </Field>
          <Field id="save-template-name" label={t("templates.name")} error={errors.name}>
            <Input
              id="save-template-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </Field>
          {errors.form && (
            <p role="alert" className="text-sm text-destructive">
              {errors.form}
            </p>
          )}
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            {t("common.cancel")}
          </Button>
          <Button type="button" disabled={save.isPending} onClick={() => void submit()}>
            {t("common.save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
