import { Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { isApiError } from "@/lib/api/errors";
import {
  useCreateView,
  useDeleteView,
  useSavedViews,
  type SavedView,
  type SavedViewResource,
} from "./api";

type Filters = Record<string, unknown>;
type Props = {
  resource: SavedViewResource;
  current: Filters;
  onApply: (filters: Filters) => void;
};

/** Vues enregistrées d'une liste : choisir, enregistrer la vue courante, supprimer. */
export function SavedViewMenu({ resource, current, onApply }: Props) {
  const { t } = useTranslation();
  const { data: views = [] } = useSavedViews(resource);
  const remove = useDeleteView(resource);
  // `null` : rien choisi encore, la vue par défaut de l'utilisateur s'affiche.
  const [selected, setSelected] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const appliedDefault = useRef(false);
  const defaultView = views.find((view) => view.is_default && view.is_owner);
  const effective = selected ?? defaultView?.id ?? "";
  const selectedView = views.find((view) => view.id === effective);

  useEffect(() => {
    // La vue par défaut s'applique une fois, au premier chargement de la liste.
    if (appliedDefault.current || !defaultView) return;
    appliedDefault.current = true;
    onApply(defaultView.filters as Filters);
  }, [defaultView, onApply]);

  function choose(id: string) {
    setSelected(id);
    const view = views.find((candidate) => candidate.id === id);
    onApply(view ? (view.filters as Filters) : {});
  }

  async function handleDelete(view: SavedView) {
    try {
      await remove.mutateAsync(view.id);
      setSelected("");
      toast.success(t("savedViews.deleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <div className="flex flex-wrap items-end gap-2">
      <div className="w-64">
        <Field id={`saved-view-${resource}`} label={t("savedViews.view")}>
          <NativeSelect
            id={`saved-view-${resource}`}
            className="w-full"
            value={effective}
            onChange={(event) => choose(event.target.value)}
          >
            <NativeSelectOption value="">{t("savedViews.none")}</NativeSelectOption>
            {views.map((view) => (
              <NativeSelectOption key={view.id} value={view.id}>
                {view.name}
                {view.is_owner ? "" : ` (${view.owner.full_name})`}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
      </div>
      {selectedView?.is_owner && (
        <Button
          size="icon"
          variant="ghost"
          aria-label={t("savedViews.delete")}
          onClick={() => void handleDelete(selectedView)}
        >
          <Trash2 className="size-4" aria-hidden />
        </Button>
      )}
      <Button variant="outline" onClick={() => setSaving(true)}>
        {t("savedViews.save")}
      </Button>
      {saving && (
        <SaveViewDialog
          resource={resource}
          filters={current}
          onOpenChange={setSaving}
          onSaved={(view) => setSelected(view.id)}
        />
      )}
    </div>
  );
}

type DialogProps = {
  resource: SavedViewResource;
  filters: Filters;
  onOpenChange: (open: boolean) => void;
  onSaved: (view: SavedView) => void;
};

function SaveViewDialog({ resource, filters, onOpenChange, onSaved }: DialogProps) {
  const { t } = useTranslation();
  const create = useCreateView(resource);
  const [name, setName] = useState("");
  const [isShared, setIsShared] = useState(false);
  const [isDefault, setIsDefault] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!name.trim()) {
      setError(t("validation.required"));
      return;
    }
    try {
      const view = await create.mutateAsync({
        name: name.trim(),
        filters,
        is_shared: isShared,
        is_default: isDefault,
      });
      toast.success(t("savedViews.saved"));
      onSaved(view);
      onOpenChange(false);
    } catch (failure) {
      const fieldError = isApiError(failure)
        ? Object.values(failure.errors ?? {}).flat()[0]
        : undefined;
      setError(fieldError ? String(fieldError) : t("common.unexpectedError"));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("savedViews.saveTitle")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={(event) => void submit(event)} noValidate className="grid gap-4">
          <Field id="saved-view-name" label={t("savedViews.name")} error={error ?? undefined}>
            <Input id="saved-view-name" value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <div className="flex items-center gap-2">
            <Checkbox
              id="saved-view-shared"
              checked={isShared}
              onCheckedChange={(checked) => setIsShared(checked === true)}
            />
            <Label htmlFor="saved-view-shared">{t("savedViews.shared")}</Label>
          </div>
          <div className="flex items-center gap-2">
            <Checkbox
              id="saved-view-default"
              checked={isDefault}
              onCheckedChange={(checked) => setIsDefault(checked === true)}
            />
            <Label htmlFor="saved-view-default">{t("savedViews.default")}</Label>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={create.isPending}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
