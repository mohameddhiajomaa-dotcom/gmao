import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type Company = components["schemas"]["Company"];
export type CompanyInput = components["schemas"]["CompanyRequest"];
export type CompanyType = components["schemas"]["CompanyTypeEnum"];
export type CompanyStatus = components["schemas"]["CompanyStatusEnum"];
export type Contact = components["schemas"]["CompanyContact"];
export type ContactInput = components["schemas"]["CompanyContactRequest"];
export type CompanyListParams = {
  page: number;
  search: string;
  status?: CompanyStatus;
  type?: CompanyType;
};
export type StatusAction = "approve" | "start-evaluation" | "block";

export const companiesKeys = {
  all: ["companies"] as const,
  list: (params: CompanyListParams) => ["companies", "list", params] as const,
  detail: (id: string) => ["companies", "detail", id] as const,
  contacts: (id: string) => ["companies", "contacts", id] as const,
};

export function useCompanies(params: CompanyListParams) {
  return useQuery({
    queryKey: companiesKeys.list(params),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/companies/", {
        params: {
          query: {
            page: params.page,
            search: params.search || undefined,
            status: params.status,
            // Paramètre documenté comme une liste (champ tableau) ; une seule valeur suffit ici.
            types: params.type ? [params.type] : undefined,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Tiers indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

/** Tiers d'un type (200 au plus), pour les listes de choix (constructeur, SAV…). */
export function useCompanyOptions(type?: CompanyType) {
  return useQuery({
    queryKey: ["companies", "options", type ?? "all"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/companies/", {
        params: { query: { page_size: 200, types: type ? [type] : undefined } },
      });
      if (error || !data) throw error ?? new Error("Tiers indisponibles");
      return data.results;
    },
  });
}

export function useCompany(id: string) {
  return useQuery({
    queryKey: companiesKeys.detail(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/companies/{id}/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Tiers indisponible");
      return data;
    },
  });
}

export function useCreateCompany() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: CompanyInput) => {
      const { data, error } = await api.POST("/api/v1/companies/", { body });
      if (error || !data) throw error ?? new Error("Création impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: companiesKeys.all }),
  });
}

export function useUpdateCompany(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: Partial<CompanyInput>) => {
      const { data, error } = await api.PATCH("/api/v1/companies/{id}/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: companiesKeys.all }),
  });
}

export function useCompanyStatus(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ action, reason }: { action: StatusAction; reason?: string }) => {
      const path = { params: { path: { id } } };
      const { data, error } =
        action === "block"
          ? await api.POST("/api/v1/companies/{id}/block/", {
              ...path,
              body: { reason: reason ?? "" },
            })
          : action === "approve"
            ? await api.POST("/api/v1/companies/{id}/approve/", path)
            : await api.POST("/api/v1/companies/{id}/start-evaluation/", path);
      if (error || !data) throw error ?? new Error("Changement de statut impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: companiesKeys.all }),
  });
}

export function useDeleteCompany() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/companies/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: companiesKeys.all }),
  });
}

export function useContacts(companyId: string) {
  return useQuery({
    queryKey: companiesKeys.contacts(companyId),
    enabled: Boolean(companyId),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/companies/{company_pk}/contacts/", {
        params: { path: { company_pk: companyId }, query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Contacts indisponibles");
      return data.results;
    },
  });
}

export function useSaveContact(companyId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, values }: { id?: string; values: ContactInput }) => {
      const { data, error } = id
        ? await api.PATCH("/api/v1/companies/{company_pk}/contacts/{id}/", {
            params: { path: { company_pk: companyId, id } },
            body: values,
          })
        : await api.POST("/api/v1/companies/{company_pk}/contacts/", {
            params: { path: { company_pk: companyId } },
            body: values,
          });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: companiesKeys.contacts(companyId) }),
  });
}

export function useDeleteContact(companyId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/companies/{company_pk}/contacts/{id}/", {
        params: { path: { company_pk: companyId, id } },
      });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: companiesKeys.contacts(companyId) }),
  });
}
