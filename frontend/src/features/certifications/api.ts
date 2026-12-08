import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type CertificationType = components["schemas"]["CertificationType"];
export type Certification = components["schemas"]["Certification"];
export type CertificationInput = components["schemas"]["CertificationRequest"];
export type Renewal = components["schemas"]["Renewal"];
export type Requirements = components["schemas"]["Requirements"];
export type MedicalFitness = components["schemas"]["MedicalFitness"];

const key = ["people", "certifications"] as const;
const fail = (message: string) => new Error(message);

export function useCertificationTypes() {
  return useQuery({
    queryKey: [...key, "types"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/certification-types/", {
        params: { query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? fail("Types indisponibles");
      return data.results;
    },
  });
}

export function useRenewals(within = 60) {
  return useQuery({
    queryKey: [...key, "renewals", within],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/certifications/renewals/", {
        params: { query: { within } },
      });
      if (error || !data) throw error ?? fail("Liste indisponible");
      return data;
    },
  });
}

export function useEmployeeCertifications(employee: string) {
  return useQuery({
    queryKey: [...key, "employee", employee],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/certifications/", {
        params: { query: { employee, page_size: 200 } },
      });
      if (error || !data) throw error ?? fail("Habilitations indisponibles");
      return data.results;
    },
  });
}

export function useRequirements(workOrder: string) {
  return useQuery({
    queryKey: ["work-orders", workOrder, "requirements"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{id}/requirements/", {
        params: { path: { id: workOrder } },
      });
      if (error || !data) throw error ?? fail("Exigences indisponibles");
      return data;
    },
  });
}

export function useSaveRequirements(workOrder: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: Requirements) => {
      const { data, error } = await api.PATCH("/api/v1/work-orders/{id}/requirements/", {
        params: { path: { id: workOrder } },
        body: body as never,
      });
      if (error || !data) throw error ?? fail("Enregistrement impossible");
      return data;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["work-orders", workOrder, "requirements"] }),
  });
}

function useInvalidating<TInput, TOutput>(run: (input: TInput) => Promise<TOutput>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });
}

export function useSaveCertification() {
  return useInvalidating(async (body: CertificationInput) => {
    const { data, error } = await api.POST("/api/v1/certifications/", { body });
    if (error || !data) throw error ?? fail("Enregistrement impossible");
    return data;
  });
}

export function useDeleteCertification() {
  return useInvalidating(async (id: string) => {
    const { error } = await api.DELETE("/api/v1/certifications/{id}/", {
      params: { path: { id } },
    });
    if (error) throw error;
  });
}

export function useDefaultTypes() {
  return useInvalidating(async () => {
    const { data, error } = await api.POST("/api/v1/certification-types/defaults/");
    if (error || !data) throw error ?? fail("Création impossible");
    return data;
  });
}

export function useControlMode() {
  return useQuery({
    queryKey: [...key, "control"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/certification-types/control/");
      if (error || !data) throw error ?? fail("Mode indisponible");
      return data;
    },
  });
}

export function useSetControlMode() {
  return useInvalidating(async (mode: "BLOCK" | "WARN") => {
    const { data, error } = await api.PUT("/api/v1/certification-types/control/", {
      body: { mode },
    });
    if (error || !data) throw error ?? fail("Enregistrement impossible");
    return data;
  });
}

export function useMedicalFitness(employee: string, enabled: boolean) {
  return useQuery({
    queryKey: [...key, "fitness", employee],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/employees/{id}/medical-fitness/", {
        params: { path: { id: employee } },
      });
      if (error || !data) throw error ?? fail("Aptitude indisponible");
      return data;
    },
  });
}

export function useSetMedicalFitness(employee: string) {
  return useInvalidating(async (body: MedicalFitness) => {
    const { data, error } = await api.PUT("/api/v1/employees/{id}/medical-fitness/", {
      params: { path: { id: employee } },
      body: body as never,
    });
    if (error || !data) throw error ?? fail("Enregistrement impossible");
    return data;
  });
}
