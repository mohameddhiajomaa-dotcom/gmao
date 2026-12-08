import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { useMe } from "@/lib/auth/session";
import { errorMessage } from "@/features/purchasing/messages";
import {
  normalizeFilters,
  useActivateView,
  useCreateView,
  useDashboard,
  useDeleteView,
  useResetLayout,
  useRoleView,
  useSaveLayout,
  useUpdateView,
  type DashboardWidget,
  type WidgetFilters,
} from "./dashboard-api";
import { CustomWidgetCard } from "@/features/custom-widgets/CustomWidgetCard";
import { customId, CUSTOM_PREFIX } from "@/features/custom-widgets/api";
import { WidgetEditor } from "@/features/custom-widgets/WidgetEditor";
import { ViewsBar } from "./ViewsBar";
import { WidgetCard } from "./WidgetCard";

/** Accueil par rôle (SPEC 14, E35) : widgets du modèle des rôles, masquables et réordonnables. */
/** Égalité de filtres, sans tenir compte de l'ordre des cases cochées. */
function sameFilters(left: WidgetFilters | null | undefined, right: WidgetFilters): boolean {
  const normal = (value: WidgetFilters | null | undefined) =>
    JSON.stringify(
      Object.entries(value ?? {})
        .map(([key, item]) => [key, Array.isArray(item) ? [...item].sort() : item])
        .filter(
          ([, item]) =>
            item !== undefined &&
            item !== null &&
            item !== "" &&
            !(Array.isArray(item) && item.length === 0),
        )
        .sort(([a], [b]) => String(a).localeCompare(String(b))),
    );
  return normal(left) === normal(right);
}

export function HomePage() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const hasSites = (me?.sites.length ?? 0) > 0;
  const { data: dashboard, isPending, isError } = useDashboard(hasSites);
  const save = useSaveLayout();
  const reset = useResetLayout();
  const createView = useCreateView();
  const updateView = useUpdateView();
  const deleteView = useDeleteView();
  const activate = useActivateView();
  const roleView = useRoleView();
  const [editing, setEditing] = useState(false);
  const [creating, setCreating] = useState(false);
  // État de travail : cartes, ordre et filtres modifiés depuis la vue enregistrée (null : aucun).
  const [working, setWorking] = useState<DashboardWidget[] | null>(null);
  if (!me) return null;

  const activeView = dashboard?.active_view ?? null;
  const views = dashboard?.views ?? [];
  const widgets = working ?? dashboard?.widgets ?? [];
  const dirty = working !== null;
  const busy =
    createView.isPending || updateView.isPending || deleteView.isPending || activate.isPending;
  const failed = (failure: unknown) =>
    toast.error(errorMessage(failure, t("common.unexpectedError")));

  const siteCode = (siteId: string | null) =>
    siteId ? (me.sites.find((site) => site.id === siteId)?.code ?? "?") : t("home.allSitesScope");
  const visible = widgets.filter((row) => row.visible);
  const hidden = widgets.filter((row) => !row.visible);
  // « Vue par défaut » : ordre et masquage s'enregistrent aussitôt (lot 7.2) ; vue nommée :
  // ils modifient la vue, qu'on enregistre ensuite.
  const store = (rows: DashboardWidget[]) => {
    if (activeView === null) {
      save.mutate(rows, { onError: failed }); // refus signalé (audit, défaut 63)
      if (working) setWorking(rows);
    } else {
      setWorking(rows);
    }
  };
  const setFilters = (code: string, next: WidgetFilters) => {
    const current = widgets.find((row) => row.code === code)?.filters;
    // Un filtre identique ne marque pas la vue modifiée (audit, défaut 67).
    if (sameFilters(current, next)) return;
    setWorking(widgets.map((row) => (row.code === code ? { ...row, filters: next } : row)));
  };
  const select = (view: string | null) => {
    if (dirty && !window.confirm(t("home.views.discard"))) return;
    activate.mutate(view, { onSuccess: () => setWorking(null), onError: failed });
  };
  const saveView = async () => {
    if (!activeView) return;
    try {
      await updateView.mutateAsync({ id: activeView, widgets });
      setWorking(null);
      toast.success(t("home.views.saved"));
    } catch (failure) {
      failed(failure);
    }
  };
  const saveAs = async (name: string) => {
    try {
      await createView.mutateAsync({ name, widgets });
      setWorking(null);
      toast.success(t("home.views.saved"));
    } catch (failure) {
      failed(failure);
      throw failure;
    }
  };
  const rename = async (name: string) => {
    if (!activeView) return;
    try {
      await updateView.mutateAsync({ id: activeView, name });
    } catch (failure) {
      failed(failure);
      throw failure;
    }
  };
  // Bloc 4.2 : la suppression se rattrape 10 secondes (« Annuler » recrée la vue).
  const remove = () => {
    const name = views.find((view) => view.id === activeView)?.name ?? "";
    if (!activeView) return;
    const kept = dashboard?.widgets ?? [];
    deleteView.mutate(activeView, {
      onSuccess: () => {
        setWorking(null);
        toast.success(t("home.views.deletedNamed", { name }), {
          duration: 10_000,
          action: {
            label: t("home.views.undo"),
            onClick: () =>
              createView.mutate(
                { name, widgets: kept },
                {
                  onSuccess: () => toast.success(t("home.views.restored", { name })),
                  onError: failed,
                },
              ),
          },
        });
      },
      onError: failed,
    });
  };
  const setHome = (home: boolean) => {
    if (!activeView) return;
    updateView.mutate({ id: activeView, isHome: home }, { onError: failed });
  };
  const move = (index: number, delta: number) => {
    const order = [...visible];
    const [row] = order.splice(index, 1);
    order.splice(index + delta, 0, row);
    store([...order, ...hidden]);
  };
  const setVisible = (code: string, value: boolean) => {
    const row = widgets.find((widget) => widget.code === code)!;
    const others = widgets.filter((widget) => widget.code !== code);
    const shown = others.filter((widget) => widget.visible);
    const masked = others.filter((widget) => !widget.visible);
    store(
      value
        ? [...shown, { ...row, visible: true }, ...masked]
        : [...shown, { ...row, visible: false }, ...masked],
    );
  };

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-1">
          <h1 className="text-2xl font-semibold">
            {t("home.greeting", { name: me.first_name || me.full_name })}
          </h1>
          {hasSites && (
            <p className="flex flex-wrap gap-x-3 text-sm text-muted-foreground">
              {me.roles.map((role) => (
                <span key={`${role.code}-${role.site_id ?? "all"}`}>
                  {role.name} — {siteCode(role.site_id)}
                </span>
              ))}
            </p>
          )}
        </div>
        {hasSites && widgets.length > 0 && (
          <div className="flex gap-2">
            {editing && (
              <Button variant="outline" onClick={() => setCreating(true)}>
                {t("customWidgets.create")}
              </Button>
            )}
            {editing && activeView === null && (
              <Button variant="outline" onClick={() => reset.mutate()}>
                {t("home.reset")}
              </Button>
            )}
            <Button variant={editing ? "default" : "outline"} onClick={() => setEditing(!editing)}>
              {editing ? t("home.done") : t("home.customize")}
            </Button>
          </div>
        )}
      </div>

      {hasSites && !isPending && (
        <ViewsBar
          views={views}
          activeView={activeView}
          dirty={dirty}
          busy={busy}
          onSelect={select}
          onSave={() => void saveView()}
          onSaveAs={saveAs}
          onRename={rename}
          onDelete={remove}
          onCancel={() => setWorking(null)}
          roleViewHidden={dashboard?.role_view_hidden ?? false}
          onRoleView={(hidden) => roleView.mutate(hidden, { onError: failed })}
          onHome={setHome}
        />
      )}

      {!hasSites ? (
        <p className="text-muted-foreground">{t("home.noSite")}</p>
      ) : isPending ? (
        <p className="text-muted-foreground">{t("common.loading")}</p>
      ) : isError ? (
        <p role="alert" className="text-destructive">
          {t("home.dashboardUnavailable")}
        </p>
      ) : (
        <>
          {visible.length === 0 && <p className="text-muted-foreground">{t("home.noWidget")}</p>}
          <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">
            {visible.map((widget, index) => {
              const controls = {
                editing,
                first: index === 0,
                last: index === visible.length - 1,
                onUp: () => move(index, -1),
                onDown: () => move(index, 1),
                onHide: () => setVisible(widget.code, false),
              };
              const custom = customId(widget.code);
              return custom ? (
                <CustomWidgetCard
                  key={widget.code}
                  id={custom}
                  title={widget.title}
                  controls={controls}
                />
              ) : (
                <WidgetCard
                  key={widget.code}
                  widget={widget}
                  controls={controls}
                  filters={normalizeFilters(widget.filters)}
                  onFilters={(next) => setFilters(widget.code, next)}
                />
              );
            })}
          </div>
          {editing && hidden.length > 0 && (
            <section className="grid gap-2">
              <h2 className="text-lg font-semibold">{t("home.hiddenWidgets")}</h2>
              <ul className="flex flex-wrap gap-2">
                {hidden.map((widget) => (
                  <li key={widget.code}>
                    <Button
                      variant="outline"
                      size="sm"
                      aria-label={t("home.show", { title: widget.title })}
                      onClick={() => setVisible(widget.code, true)}
                    >
                      + {widget.title}
                    </Button>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
      {creating && (
        <WidgetEditor
          defaults={{ on_home: true }}
          onClose={() => setCreating(false)}
          onSaved={(saved) => {
            if (!saved.on_home) return;
            const code = `${CUSTOM_PREFIX}${saved.id}`;
            const others = widgets.filter((row) => row.code !== code);
            store([
              { code, title: saved.name, visible: true, fields: [], filters: normalizeFilters({}) },
              ...others,
            ]);
          }}
        />
      )}
    </div>
  );
}
