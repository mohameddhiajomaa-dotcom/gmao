import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { useCustomWidgets } from "@/features/custom-widgets/api";
import { CustomWidgetCard } from "@/features/custom-widgets/CustomWidgetCard";
import { WidgetEditor } from "@/features/custom-widgets/WidgetEditor";

/** « Mes indicateurs » (bloc 4.1, E67) : widgets sur mesure cochés « dans les indicateurs ». Ils
 * ont leur propre filtre ; les filtres de la page ne s'y appliquent pas. */
export function MyIndicators() {
  const { t } = useTranslation();
  const { data = [] } = useCustomWidgets();
  const [creating, setCreating] = useState(false);
  const rows = data.filter((row) => row.on_indicators);
  return (
    <section className="grid gap-3" aria-labelledby="my-indicators">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="grid gap-0.5">
          <h2 id="my-indicators" className="text-lg font-semibold">
            {t("customWidgets.myIndicators")}
          </h2>
          <p className="text-sm text-muted-foreground">{t("customWidgets.myIndicatorsHint")}</p>
        </div>
        <Button variant="outline" onClick={() => setCreating(true)}>
          {t("customWidgets.newIndicator")}
        </Button>
      </div>
      {rows.length === 0 ? (
        <p className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
          {t("customWidgets.noIndicator")}
        </p>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {rows.map((row) => (
            <CustomWidgetCard key={row.id} id={row.id} title={row.name} />
          ))}
        </div>
      )}
      {creating && (
        <WidgetEditor
          defaults={{ on_indicators: true, on_home: false }}
          onClose={() => setCreating(false)}
        />
      )}
    </section>
  );
}
