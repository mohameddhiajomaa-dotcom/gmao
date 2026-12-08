import { useState } from "react";
import { useTranslation } from "react-i18next";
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
import type { DashboardViewRef } from "./dashboard-api";

type NameDialog = { mode: "saveAs" | "rename"; name: string } | null;

/** Barre des vues de l'accueil : « Vue : … », enregistrer, enregistrer sous, renommer,
 * supprimer, et le repère « Vue modifiée — non enregistrée ». */
export function ViewsBar({
  views,
  activeView,
  dirty,
  busy,
  onSelect,
  onSave,
  onSaveAs,
  onRename,
  onDelete,
  onCancel,
  roleViewHidden = false,
  onRoleView,
  onHome,
}: {
  views: DashboardViewRef[];
  activeView: string | null;
  dirty: boolean;
  busy: boolean;
  onSelect: (view: string | null) => void;
  onSave: () => void;
  onSaveAs: (name: string) => Promise<unknown>;
  onRename: (name: string) => Promise<unknown>;
  onDelete: () => void;
  onCancel: () => void;
  /** Bloc 4.2 : vue de mon rôle retirée de la liste, la masquer ou la rétablir. */
  roleViewHidden?: boolean;
  onRoleView?: (hidden: boolean) => void;
  /** Bloc 4.2 : « Ouvrir à l'arrivée » pour la vue active. */
  onHome?: (home: boolean) => void;
}) {
  const { t } = useTranslation();
  const [dialog, setDialog] = useState<NameDialog>(null);
  const active = views.find((view) => view.id === activeView) ?? null;

  async function submit() {
    if (!dialog || !dialog.name.trim()) return;
    try {
      await (dialog.mode === "saveAs" ? onSaveAs : onRename)(dialog.name.trim());
      setDialog(null);
    } catch {
      // le message d'erreur est affiché par l'appelant ; la fenêtre reste ouverte
    }
  }

  return (
    <div className="grid gap-2">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <label htmlFor="dashboard-view" className="font-medium">
          {t("home.views.label")} :
        </label>
        <NativeSelect
          id="dashboard-view"
          aria-label={t("home.views.label")}
          value={activeView ?? ""}
          onChange={(event) => onSelect(event.target.value || null)}
        >
          {!roleViewHidden && (
            <NativeSelectOption value="">{t("home.views.default")}</NativeSelectOption>
          )}
          {views.map((view) => (
            <NativeSelectOption key={view.id} value={view.id}>
              {view.is_home ? `★ ${view.name}` : view.name}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        {active && (
          <Button size="sm" disabled={busy || !dirty} onClick={onSave}>
            {t("home.views.save")}
          </Button>
        )}
        <Button
          size="sm"
          variant="outline"
          disabled={busy}
          onClick={() => setDialog({ mode: "saveAs", name: "" })}
        >
          {t("home.views.saveAs")}
        </Button>
        {active && (
          <>
            <Button
              size="sm"
              variant="ghost"
              disabled={busy}
              onClick={() => setDialog({ mode: "rename", name: active.name })}
            >
              {t("home.views.rename")}
            </Button>
            <Button size="sm" variant="ghost" disabled={busy} onClick={onDelete}>
              {t("home.views.delete")}
            </Button>
            {onHome && (
              <Button
                size="sm"
                variant="ghost"
                aria-pressed={Boolean(active.is_home)}
                disabled={busy}
                onClick={() => onHome(!active.is_home)}
              >
                {active.is_home ? `★ ${t("home.views.isHome")}` : `☆ ${t("home.views.makeHome")}`}
              </Button>
            )}
          </>
        )}
        {onRoleView && !active && !roleViewHidden && views.length > 0 && (
          <Button size="sm" variant="ghost" disabled={busy} onClick={() => onRoleView(true)}>
            {t("home.views.hideRoleView")}
          </Button>
        )}
        {onRoleView && roleViewHidden && (
          <Button size="sm" variant="ghost" disabled={busy} onClick={() => onRoleView(false)}>
            {t("home.views.restoreRoleView")}
          </Button>
        )}
      </div>
      {dirty && (
        <p
          role="status"
          className="flex flex-wrap items-center gap-3 rounded-md border border-amber-300 bg-amber-50 px-3 py-1.5 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
        >
          {t("home.views.dirty")}
          <Button size="sm" variant="outline" className="h-7" onClick={onCancel}>
            {t("home.views.cancel")}
          </Button>
        </p>
      )}
      <Dialog open={dialog !== null} onOpenChange={(open) => !open && setDialog(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {dialog?.mode === "rename"
                ? t("home.views.renameTitle")
                : t("home.views.saveAsTitle")}
            </DialogTitle>
          </DialogHeader>
          <form
            className="grid gap-3"
            onSubmit={(event) => {
              event.preventDefault();
              void submit();
            }}
          >
            <label className="grid gap-1 text-sm">
              {t("home.views.name")}
              <Input
                autoFocus
                maxLength={80}
                value={dialog?.name ?? ""}
                onChange={(event) => dialog && setDialog({ ...dialog, name: event.target.value })}
              />
            </label>
            <DialogFooter>
              <Button type="submit" disabled={busy || !dialog?.name.trim()}>
                {t("home.views.submit")}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
