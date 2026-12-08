import { useSearch } from "@tanstack/react-router";
import { FloorPlansPage, type FloorPlanSearch } from "./FloorPlansPage";

/** Page chargée à la demande (Leaflet hors du paquet principal) ; lit la recherche validée. */
export function FloorPlansRoute() {
  const search = useSearch({ strict: false }) as FloorPlanSearch;
  return <FloorPlansPage search={{ site: search.site, plan: search.plan, asset: search.asset }} />;
}
