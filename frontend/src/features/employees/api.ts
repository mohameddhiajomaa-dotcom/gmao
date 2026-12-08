import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type Employee = components["schemas"]["Employee"];
export type EmployeeInput = components["schemas"]["EmployeeRequest"];
export type EmployeeUpdate = components["schemas"]["PatchedEmployeeRequest"];
export type ContractType = components["schemas"]["ContractTypeEnum"];
export type EmployeeStatus = components["schemas"]["Employee"]["status"];
export type OrgChartNode = components["schemas"]["OrgChartNode"];

export type EmployeeListParams = {
  page: number;
  /** Filtre sur mesure (bloc 6.3) : arbre JSON. */
  where?: string;
  search: string;
  site?: string;
  team?: string;
  department?: string;
  jobTitle?: string;
  trade?: string;
  contractType?: ContractType;
  status?: "ACTIVE" | "INACTIVE";
  external?: boolean;
};

export const employeesKeys = {
  all: ["employees"] as const,
  list: (params: EmployeeListParams) => ["employees", "list", params] as const,
  detail: (id: string) => ["employees", "detail", id] as const,
  me: ["employees", "me"] as const,
  options: (site: string) => ["employees", "options", site] as const,
};

/** Paramètres de la liste, communs à l'affichage et à l'export. */
export function listQuery(params: EmployeeListParams) {
  return {
    page: params.page,
    where: params.where,
    search: params.search || undefined,
    site: params.site,
    team: params.team,
    department: params.department,
    job_title: params.jobTitle,
    trade: params.trade,
    contract_type: params.contractType,
    status: params.status,
    external: params.external,
  };
}

export function useEmployees(params: EmployeeListParams) {
  return useQuery({
    queryKey: employeesKeys.list(params),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/employees/", {
        params: { query: listQuery(params) },
      });
      if (error || !data) throw error ?? new Error("Personnel indisponible");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

/** Personnel actif visible (d'un site si précisé) : listes de choix (chef, responsable…). */
export function useEmployeeOptions(site?: string | null) {
  return useQuery({
    queryKey: employeesKeys.options(site ?? "all"),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/employees/", {
        params: { query: { status: "ACTIVE", site: site ?? undefined, page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Personnel indisponible");
      return data.results;
    },
  });
}

export function useEmployee(id: string) {
  return useQuery({
    queryKey: employeesKeys.detail(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/employees/{id}/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Fiche indisponible");
      return data;
    },
  });
}

/** Fiche liée à l'utilisateur connecté ; `null` sans fiche (404). */
export function useMyEmployee(enabled = true) {
  return useQuery({
    queryKey: employeesKeys.me,
    enabled,
    queryFn: async () => {
      const { data, response } = await api.GET("/api/v1/employees/me/");
      if (response.status === 404) return null;
      return data ?? null;
    },
    retry: false,
  });
}

function useInvalidate() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: employeesKeys.all });
}

export function useCreateEmployee() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (body: EmployeeInput) => {
      const { data, error } = await api.POST("/api/v1/employees/", { body });
      if (error || !data) throw error ?? new Error("Création impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useUpdateEmployee(id: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (body: EmployeeUpdate) => {
      const { data, error } = await api.PATCH("/api/v1/employees/{id}/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useEmployeeStatus(id: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (active: boolean) => {
      const path = active
        ? ("/api/v1/employees/{id}/reactivate/" as const)
        : ("/api/v1/employees/{id}/deactivate/" as const);
      const { data, error } = await api.POST(path, { params: { path: { id } } });
      if (error || !data) throw error ?? new Error("Changement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useLinkUser(id: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (user: string | null) => {
      const { data, error } = await api.POST("/api/v1/employees/{id}/link-user/", {
        params: { path: { id } },
        body: { user },
      });
      if (error || !data) throw error ?? new Error("Lien impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteEmployee() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/employees/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

export function useOrgChart(params: {
  site?: string;
  department?: string;
  includeInactive: boolean;
}) {
  return useQuery({
    queryKey: ["employees", "org-chart", params],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/org-chart/", {
        params: {
          query: {
            site: params.site,
            department: params.department,
            include_inactive: params.includeInactive || undefined,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Organigramme indisponible");
      return data;
    },
  });
}

export type EmployeeOrganisation = components["schemas"]["EmployeeOrganisation"];

/** Bloc 2.2 : place de la personne dans l'organisation (sans donnée sensible). */
export function useEmployeeOrganisation(id: string) {
  return useQuery({
    queryKey: [...employeesKeys.detail(id), "organisation"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/employees/{id}/organisation/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Organisation indisponible");
      return data;
    },
  });
}
