import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

/** Mon espace (lot 24.3, E79). */
export type MySpace = components["schemas"]["MySpace"];

export function useMySpace() {
  return useQuery({
    queryKey: ["me", "space"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/me/space/");
      if (error || !data) throw error ?? new Error("Espace indisponible");
      return data;
    },
  });
}
