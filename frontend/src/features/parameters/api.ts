import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { uploadForm } from "@/lib/api/files";
import type { components } from "@/lib/api/schema";

export type MachineParameter = components["schemas"]["MachineParameter"];
export type ParameterChange = components["schemas"]["ParameterChange"];
export type ParameterReading = components["schemas"]["ParameterReading"];
export type Recipe = components["schemas"]["Recipe"];
export type Product = components["schemas"]["Product"];
export type ControllerProgram = components["schemas"]["ControllerProgram"];

/** Lot 18 : toutes les requêtes du paramétrage commencent par cette clé. */
const key = ["parameters"] as const;

function fail(message: string): Error {
  return new Error(message);
}

export function useParameters(asset: string) {
  return useQuery({
    queryKey: [...key, "list", asset],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/machine-parameters/", {
        params: { query: { asset, page_size: 200 } },
      });
      if (error || !data) throw error ?? fail("Paramètres indisponibles");
      return data.results;
    },
  });
}

export function useParameterHistory(id: string | null) {
  return useQuery({
    queryKey: [...key, "history", id],
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/machine-parameters/{id}/history/", {
        params: { path: { id: id as string } },
      });
      if (error || !data) throw error ?? fail("Historique indisponible");
      return data;
    },
  });
}

export function useParameterReadings(id: string | null) {
  return useQuery({
    queryKey: [...key, "readings", id],
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/machine-parameters/{id}/readings/", {
        params: { path: { id: id as string } },
      });
      if (error || !data) throw error ?? fail("Relevés indisponibles");
      return data as ParameterReading[];
    },
  });
}

export function usePendingChanges(asset?: string) {
  return useQuery({
    queryKey: [...key, "pending", asset ?? "all"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/parameter-changes/", {
        params: {
          query: { status: "PENDING_APPROVAL", parameter__asset: asset, page_size: 200 },
        },
      });
      if (error || !data) throw error ?? fail("Demandes indisponibles");
      return data.results;
    },
  });
}

export function useRecipes(asset: string) {
  return useQuery({
    queryKey: [...key, "recipes", asset],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/recipes/", {
        params: { query: { asset, page_size: 200 } },
      });
      if (error || !data) throw error ?? fail("Recettes indisponibles");
      return data.results;
    },
  });
}

export function usePrograms(asset: string) {
  return useQuery({
    queryKey: [...key, "programs", asset],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/controller-programs/", {
        params: { query: { asset, page_size: 200 } },
      });
      if (error || !data) throw error ?? fail("Programmes indisponibles");
      return data.results;
    },
  });
}

export function useProducts() {
  return useQuery({
    queryKey: [...key, "products"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/products/", {
        params: { query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? fail("Produits indisponibles");
      return data.results;
    },
  });
}

/** Toute écriture rafraîchit le paramétrage (valeurs, demandes, recettes, relevés). */
function useWrite<Input, Output>(run: (input: Input) => Promise<Output>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });
}

async function unwrap<T>(promise: Promise<{ data?: T; error?: unknown }>): Promise<T> {
  const { data, error } = await promise;
  if (error || data === undefined) throw error ?? fail("Enregistrement impossible");
  return data;
}

export function useCreateParameter() {
  return useWrite((body: components["schemas"]["MachineParameterRequest"]) =>
    unwrap(api.POST("/api/v1/machine-parameters/", { body })),
  );
}

export function useRequestChange() {
  return useWrite(
    ({ id, body }: { id: string; body: components["schemas"]["ChangeRequestRequest"] }) =>
      unwrap(
        api.POST("/api/v1/machine-parameters/{id}/change-request/", {
          params: { path: { id } },
          body,
        }),
      ),
  );
}

export function useDecideChange() {
  return useWrite(({ id, approve, comment }: { id: string; approve: boolean; comment: string }) =>
    unwrap(
      approve
        ? api.POST("/api/v1/parameter-changes/{id}/approve/", {
            params: { path: { id } },
            body: { comment },
          })
        : api.POST("/api/v1/parameter-changes/{id}/reject/", {
            params: { path: { id } },
            body: { comment },
          }),
    ),
  );
}

export function useRecordReading() {
  return useWrite(
    ({ id, value, product }: { id: string; value: string; product: string | null }) =>
      unwrap(
        api.POST("/api/v1/machine-parameters/{id}/readings/", {
          params: { path: { id } },
          body: { value, product } as components["schemas"]["ParameterReadingRequest"],
        }),
      ) as Promise<ParameterReading>,
  );
}

export function useCreateRecipe() {
  return useWrite((body: { asset: string; product: string }) =>
    unwrap(api.POST("/api/v1/recipes/", { body })),
  );
}

export function useSetRecipeValues() {
  return useWrite(
    ({
      id,
      values,
    }: {
      id: string;
      values: {
        parameter: string;
        nominal_value: string;
        min_value: string | null;
        max_value: string | null;
      }[];
    }) =>
      unwrap(
        api.PUT("/api/v1/recipes/{id}/values/", {
          params: { path: { id } },
          body: { values },
        }),
      ),
  );
}

export function useActivateRecipe() {
  return useWrite(({ id, reason }: { id: string; reason: string }) =>
    unwrap(
      api.POST("/api/v1/recipes/{id}/activate/", { params: { path: { id } }, body: { reason } }),
    ),
  );
}

export function useCreateProgram() {
  return useWrite((body: components["schemas"]["ControllerProgramRequest"]) =>
    unwrap(api.POST("/api/v1/controller-programs/", { body })),
  );
}

export function useSaveProduct() {
  return useWrite((body: { code: string; name: string }) =>
    unwrap(api.POST("/api/v1/products/", { body: { ...body, is_active: true } })),
  );
}

export function importReadings(asset: string, file: File) {
  return uploadForm<{ created: number; errors: { line: number; message: string }[] }>(
    "/api/v1/machine-parameters/import-readings/",
    { asset, file },
  );
}
