import { useTranslation } from "react-i18next";
import { cn } from "@/lib/utils";
import { BAND_TONE, type HealthBand } from "./api";

/** Score de santé coloré par sa bande (donnée par le serveur, pas recalculée ici). */
export function HealthBadge({
  score,
  band,
  withLabel = false,
  className,
  testId,
}: {
  score: number;
  band: HealthBand;
  withLabel?: boolean;
  className?: string;
  testId?: string;
}) {
  const { t } = useTranslation();
  const label = t(`health.bands.${band}`);
  return (
    <span
      data-band={band}
      data-testid={testId}
      title={label}
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums",
        BAND_TONE[band],
        className,
      )}
    >
      {score}
      {withLabel ? (
        <span className="font-medium">· {label}</span>
      ) : (
        <span className="sr-only"> · {label}</span>
      )}
    </span>
  );
}
