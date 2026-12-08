import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type ToClassifyRow = components["schemas"]["ToClassifyRow"];
export type ClassifyInput = components["schemas"]["ClassifyRequest"];

const key = ["failures", "to-classify"] as const;

export function useToClassify(page: number) {
  return useQuery({
    queryKey: [...key, page],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/failures/to-classify/", {
        params: { query: { page } },
      });
      if (error || !data) throw error ?? new Error("File indisponible");
      return data;
    },
  });
}

export function useClassify() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id: string; body: ClassifyInput }) => {
      const { data, error } = await api.POST("/api/v1/work-orders/{id}/classify-failure/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Classement impossible");
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: key });
      void queryClient.invalidateQueries({ queryKey: ["work-orders"] });
    },
  });
}
