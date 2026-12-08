import { ArrowDown, ArrowUp, EyeOff } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { RowActions } from "@/components/page/RowActions";
import { Button } from "@/components/ui/button";
import type { Controls } from "@/features/home/WidgetCard";
import {
  useCustomWidget,
  useCustomWidgetData,
  useDeleteCustomWidget,
  type CustomWidget,
} from "./api";
import { CustomWidgetBody } from "./CustomWidgetBody";
import { WidgetEditor } from "./WidgetEditor";

/** Carte d'un widget sur mesure, sur l'accueil ou dans les indicateurs (bloc 4.1, E67). */
export function CustomWidgetCard({
  id,
  title,
  controls,
}: {
  id: string;
  title: string;
  controls?: Controls;
}) {
  const { t } = useTranslation();
  const { data: widget } = useCustomWidget(id);
  const { data, isPending, isError } = useCustomWidgetData(id);
  const remove = useDeleteCustomWidget();
  const [editing, setEditing] = useState<CustomWidget | null>(null);
  const name = widget?.name ?? title;
  const titleId = `custom-widget-${id}`;
  return (
    <section
      aria-labelledby={titleId}
      className="grid content-start gap-3 rounded-xl border bg-card p-4 shadow-xs"
    >
      <header className="flex flex-wrap items-center justify-between gap-2">
        <h2 id={titleId} className="font-semibold">
          {name}
          <span className="ml-2 rounded bg-primary/10 px-1.5 py-0.5 text-[10px] font-medium text-primary uppercase">
            {t("customWidgets.badge")}
          </span>
        </h2>
        {controls?.editing ? (
          <span className="flex gap-1">
            <Button
              size="icon"
              variant="ghost"
              aria-label={t("home.moveUp", { title: name })}
              disabled={controls.first}
              onClick={controls.onUp}
            >
              <ArrowUp className="size-4" />
            </Button>
            <Button
              size="icon"
              variant="ghost"
              aria-label={t("home.moveDown", { title: name })}
              disabled={controls.last}
              onClick={controls.onDown}
            >
              <ArrowDown className="size-4" />
            </Button>
            <Button
              size="icon"
              variant="ghost"
              aria-label={t("home.hide", { title: name })}
              onClick={controls.onHide}
            >
              <EyeOff className="size-4" />
            </Button>
          </span>
        ) : (
          widget?.is_owner && (
            <RowActions
              label={t("customWidgets.actionsOf", { name })}
              items={[
                { label: t("common.edit"), onSelect: () => setEditing(widget) },
                {
                  label: t("common.delete"),
                  destructive: true,
                  onSelect: () => {
                    if (!window.confirm(t("customWidgets.deleteConfirm", { name }))) return;
                    remove.mutate(id, {
                      onSuccess: () => toast.success(t("customWidgets.deleted")),
                    });
                  },
                },
              ]}
            />
          )
        )}
      </header>
      {isPending || !widget ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : isError || !data ? (
        <p className="text-sm text-destructive">{t("customWidgets.unavailable")}</p>
      ) : (
        <CustomWidgetBody widget={widget} data={data} />
      )}
      {editing && <WidgetEditor widget={editing} onClose={() => setEditing(null)} />}
    </section>
  );
}
