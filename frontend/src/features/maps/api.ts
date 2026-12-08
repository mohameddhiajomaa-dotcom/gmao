import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

/** Carte des sites (lot 25.3, E80). */
export type SiteOnMap = components["schemas"]["SiteMap"];

export function useSitesMap() {
  return useQuery({
    queryKey: ["sites", "map"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/sites/map/");
      if (error || !data) throw error ?? new Error("Carte indisponible");
      return data;
    },
  });
}
