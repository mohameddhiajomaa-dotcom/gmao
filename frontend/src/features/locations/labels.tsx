import {
  Box,
  Building2,
  Factory,
  Layers,
  LayoutGrid,
  MapPin,
  Rows3,
  type LucideIcon,
} from "lucide-react";
import { locationTypeEnumValues } from "@/lib/api/schema";
import type { LocationType } from "./api";

const ICONS: Record<LocationType, LucideIcon> = {
  BUILDING: Building2,
  FLOOR: Layers,
  ZONE: LayoutGrid,
  LINE: Rows3,
  POSITION: MapPin,
  OTHER: Box,
};

export const SiteIcon = Factory;

export function LocationTypeIcon({ type }: { type: LocationType }) {
  const Icon = ICONS[type];
  return <Icon className="size-4 shrink-0 text-muted-foreground" aria-hidden />;
}

// Ordre imposé (SPEC 4.1) : bâtiment → niveau → zone ou atelier → ligne → poste ;
// « Autre » se place partout. Même règle que l'API, pour ne proposer que les types permis.
const RANKS: Partial<Record<LocationType, number>> = {
  BUILDING: 1,
  FLOOR: 2,
  ZONE: 3,
  LINE: 4,
  POSITION: 5,
};

/** Types permis sous une chaîne d'ancêtres (racine d'abord ; vide = directement sous le site). */
// eslint-disable-next-line react-refresh/only-export-components -- règle partagée avec les dialogues
export function allowedTypes(ancestorTypes: LocationType[]): LocationType[] {
  const nearest = [...ancestorTypes].reverse().find((type) => RANKS[type] !== undefined);
  const floor = nearest ? (RANKS[nearest] ?? 0) : 0;
  return locationTypeEnumValues.filter((type) => {
    const rank = RANKS[type];
    return rank === undefined || rank > floor;
  });
}
