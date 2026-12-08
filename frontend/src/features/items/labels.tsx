import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { ITEM_FLAGS, type Item, type ItemCriticality } from "./api";

const CRITICALITY_CLASSES: Record<ItemCriticality, string> = {
  VITAL: "bg-red-600 text-white",
  IMPORTANT: "bg-amber-500 text-white",
  STANDARD: "bg-gray-400 text-white",
};

export function ItemCriticalityBadge({ criticality }: { criticality: ItemCriticality }) {
  const { t } = useTranslation();
  return (
    <Badge className={cn("border-transparent", CRITICALITY_CLASSES[criticality])}>
      {t(`items.criticalities.${criticality}`)}
    </Badge>
  );
}

/** Puces du type d'article : stratégique, consommable, réparable. */
export function ItemFlags({ item }: { item: Pick<Item, (typeof ITEM_FLAGS)[number]> }) {
  const { t } = useTranslation();
  const flags = ITEM_FLAGS.filter((flag) => item[flag]);
  if (flags.length === 0) return null;
  return (
    <span className="flex flex-wrap gap-1">
      {flags.map((flag) => (
        <Badge key={flag} variant="outline">
          {t(`items.flags.${flag}`)}
        </Badge>
      ))}
    </span>
  );
}

export function ReviewBadge({ reason }: { reason?: string }) {
  const { t } = useTranslation();
  return (
    <Badge className="border-transparent bg-orange-500 text-white" title={reason || undefined}>
      {t("items.toReview")}
    </Badge>
  );
}
