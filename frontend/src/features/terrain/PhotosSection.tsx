import { Camera } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useTerrain } from "./offline/context";
import type { ViewWorkOrder } from "./offline/overlay";

/** Photos avant et après (appareil photo du téléphone) : gardées sur le téléphone, envoyées
 * après les saisies de l'OT. */
export function PhotosSection({ wo }: { wo: ViewWorkOrder }) {
  const { t } = useTranslation();
  const { addPhoto } = useTerrain();
  const pending = wo.photos.filter((photo) => photo.status === "pending");
  const rejected = wo.photos.filter((photo) => photo.status === "rejected");
  return (
    <section aria-label={t("terrain.photos.title")} className="grid gap-2">
      <h2 className="font-semibold">{t("terrain.photos.title")}</h2>
      <div className="grid grid-cols-2 gap-2">
        {(["BEFORE", "AFTER"] as const).map((phase) => {
          const label = t(phase === "BEFORE" ? "terrain.photos.before" : "terrain.photos.after");
          return (
            <label
              key={phase}
              className="flex min-h-11 cursor-pointer items-center justify-center gap-2 rounded-md border text-sm font-medium"
            >
              <Camera className="size-4" aria-hidden />
              {label}
              <input
                type="file"
                accept="image/*"
                capture="environment"
                className="sr-only"
                aria-label={label}
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) void addPhoto({ target: "work_order", targetId: wo.id, phase, file });
                  event.target.value = "";
                }}
              />
            </label>
          );
        })}
      </div>
      {pending.length > 0 && (
        <p className="text-xs text-muted-foreground">
          {t("terrain.photos.count", { count: pending.length })}
        </p>
      )}
      {rejected.map((photo) => (
        <p key={photo.key} className="text-xs text-destructive">
          {t("terrain.photos.rejected", { message: photo.error ?? "" })}
        </p>
      ))}
    </section>
  );
}
