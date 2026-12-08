import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type SensitiveData = components["schemas"]["SensitiveData"];
export type EmergencyContact = NonNullable<SensitiveData["emergency_contact"]>;
export type EmployeeRate = components["schemas"]["EmployeeRate"];
export type EmployeeRateInput = components["schemas"]["EmployeeRateRequest"];
export type EmployeeRateUpdate = components["schemas"]["PatchedEmployeeRateRequest"];
export type AccessLogRow = components["schemas"]["AccessLog"];

// Hors de la clé « employees » : enregistrer une fiche ne doit pas relire ces données (chaque
// lecture est une consultation journalisée).
const keys = {
  sensitive: (id: string) => ["people-sensitive", id] as const,
  rates: (id: string) => ["people-rates", id] as const,
  accessLog: (id: string) => ["people-access-log", id] as const,
};

/** Une lecture = une ligne du journal : jamais relue d'elle-même, oubliée à la fermeture. */
const ONE_READ = {
  staleTime: Infinity,
  gcTime: 0,
  refetchOnWindowFocus: false,
  refetchOnReconnect: false,
  retry: false,
} as const;

export function useSensitive(id: string) {
  return useQuery({
    queryKey: keys.sensitive(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/employees/{id}/sensitive/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Données indisponibles");
      return data;
    },
    ...ONE_READ,
  });
}

export function useSaveEmergencyContact(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (contact: EmergencyContact) => {
      const { data, error } = await api.PATCH("/api/v1/employees/{id}/sensitive/", {
        params: { path: { id } },
        body: { emergency_contact: contact },
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: (data) => {
      queryClient.setQueryData(keys.sensitive(id), data);
      void queryClient.invalidateQueries({ queryKey: keys.accessLog(id) });
    },
  });
}

export function useEmployeeRates(id: string) {
  return useQuery({
    queryKey: keys.rates(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/employees/{employee_pk}/rates/", {
        params: { path: { employee_pk: id } },
      });
      if (error || !data) throw error ?? new Error("Taux indisponibles");
      return data;
    },
    ...ONE_READ,
  });
}

function useRatesChanged(id: string) {
  const queryClient = useQueryClient();
  return () => {
    // La période précédente a pu changer : relecture (journalisée) de la liste.
    void queryClient.invalidateQueries({ queryKey: keys.rates(id) });
    void queryClient.invalidateQueries({ queryKey: keys.accessLog(id) });
  };
}

export function useSaveEmployeeRate(id: string) {
  const changed = useRatesChanged(id);
  return useMutation({
    mutationFn: async ({
      rateId,
      body,
    }: {
      rateId?: string;
      body: EmployeeRateInput | EmployeeRateUpdate;
    }) => {
      const { data, error } = rateId
        ? await api.PATCH("/api/v1/employees/{employee_pk}/rates/{id}/", {
            params: { path: { employee_pk: id, id: rateId } },
            body: body as EmployeeRateUpdate,
          })
        : await api.POST("/api/v1/employees/{employee_pk}/rates/", {
            params: { path: { employee_pk: id } },
            body: body as EmployeeRateInput,
          });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: changed,
  });
}

export function useDeleteEmployeeRate(id: string) {
  const changed = useRatesChanged(id);
  return useMutation({
    mutationFn: async (rateId: string) => {
      const { error } = await api.DELETE("/api/v1/employees/{employee_pk}/rates/{id}/", {
        params: { path: { employee_pk: id, id: rateId } },
      });
      if (error) throw error;
    },
    onSuccess: changed,
  });
}

export function useAccessLog(id: string, page: number) {
  return useQuery({
    queryKey: [...keys.accessLog(id), page],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/employees/{id}/access-log/", {
        params: { path: { id }, query: { page } },
      });
      if (error || !data) throw error ?? new Error("Journal indisponible");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}
