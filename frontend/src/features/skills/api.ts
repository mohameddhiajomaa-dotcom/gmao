import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type Skill = components["schemas"]["Skill"];
export type SkillInput = components["schemas"]["SkillRequest"];
export type SkillMatrix = components["schemas"]["SkillMatrix"];
export type EmployeeSkill = components["schemas"]["EmployeeSkill"];
export type TargetSkillLevel = components["schemas"]["TargetSkillLevel"];
export type MachineQualification = components["schemas"]["MachineQualification"];
export type MachineQualificationInput = components["schemas"]["MachineQualificationRequest"];

const key = ["people", "skills"] as const;
const fail = (message: string) => new Error(message);

export type MatrixFilters = { site?: string | null; team?: string; trade?: string };

function clean(filters: MatrixFilters) {
  return {
    site: filters.site || undefined,
    team: filters.team || undefined,
    trade: filters.trade || undefined,
  };
}

export function useSkillMatrix(filters: MatrixFilters) {
  return useQuery({
    queryKey: [...key, "matrix", clean(filters)],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/skills/matrix/", {
        params: { query: clean(filters) },
      });
      if (error || !data) throw error ?? fail("Matrice indisponible");
      return data;
    },
  });
}

export function useSingleHolders(site?: string | null) {
  return useQuery({
    queryKey: [...key, "single-holder", site ?? "all"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/skills/single-holder/", {
        params: { query: { site: site ?? undefined } },
      });
      if (error || !data) throw error ?? fail("Alertes indisponibles");
      return data;
    },
  });
}

export function useSkills() {
  return useQuery({
    queryKey: [...key, "list"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/skills/", {
        params: { query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? fail("Compétences indisponibles");
      return data.results;
    },
  });
}

export function useEmployeeSkills(employee: string) {
  return useQuery({
    queryKey: [...key, "employee", employee],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/employee-skills/", {
        params: { query: { employee, page_size: 200 } },
      });
      if (error || !data) throw error ?? fail("Compétences indisponibles");
      return data.results;
    },
  });
}

export function useTargets(jobTitle?: string | null) {
  return useQuery({
    queryKey: [...key, "targets", jobTitle ?? "all"],
    enabled: jobTitle !== null,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/target-skill-levels/", {
        params: { query: { job_title: jobTitle ?? undefined, page_size: 500 } },
      });
      if (error || !data) throw error ?? fail("Cibles indisponibles");
      return data.results;
    },
  });
}

export function useQualifications(employee: string) {
  return useQuery({
    queryKey: [...key, "qualifications", employee],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/machine-qualifications/", {
        params: { query: { employee, page_size: 200 } },
      });
      if (error || !data) throw error ?? fail("Formations indisponibles");
      return data.results;
    },
  });
}

export function useAssetQualifications(asset: string) {
  return useQuery({
    queryKey: [...key, "asset", asset],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/{id}/qualifications/", {
        params: { path: { id: asset } },
      });
      if (error || !data) throw error ?? fail("Intervenants indisponibles");
      return data;
    },
  });
}

function useInvalidating<TInput, TOutput>(run: (input: TInput) => Promise<TOutput>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });
}

export function useSetLevel() {
  return useInvalidating(
    async (body: { employee: string; skill: string; level: number | null }) => {
      const { error } = await api.PUT("/api/v1/employee-skills/set/", { body });
      if (error) throw error;
    },
  );
}

export function useSaveSkill() {
  return useInvalidating(async ({ id, body }: { id?: string; body: SkillInput }) => {
    const { data, error } = id
      ? await api.PATCH("/api/v1/skills/{id}/", { params: { path: { id } }, body })
      : await api.POST("/api/v1/skills/", { body });
    if (error || !data) throw error ?? fail("Enregistrement impossible");
    return data;
  });
}

export function useSaveTarget() {
  return useInvalidating(
    async ({
      id,
      jobTitle,
      skill,
      level,
    }: {
      id?: string;
      jobTitle: string;
      skill: string;
      level: number | null;
    }) => {
      if (level === null) {
        if (id) {
          const { error } = await api.DELETE("/api/v1/target-skill-levels/{id}/", {
            params: { path: { id } },
          });
          if (error) throw error;
        }
        return;
      }
      const body = { job_title: jobTitle, skill, target_level: level as 1 | 2 | 3 | 4 };
      const { error } = id
        ? await api.PATCH("/api/v1/target-skill-levels/{id}/", { params: { path: { id } }, body })
        : await api.POST("/api/v1/target-skill-levels/", { body });
      if (error) throw error;
    },
  );
}

export function useSaveQualification() {
  return useInvalidating(async (body: MachineQualificationInput) => {
    const { data, error } = await api.POST("/api/v1/machine-qualifications/", { body });
    if (error || !data) throw error ?? fail("Enregistrement impossible");
    return data;
  });
}

export function useDeleteQualification() {
  return useInvalidating(async (id: string) => {
    const { error } = await api.DELETE("/api/v1/machine-qualifications/{id}/", {
      params: { path: { id } },
    });
    if (error) throw error;
  });
}

export const LEVEL_CLASSES: Record<number, string> = {
  1: "bg-red-100 text-red-900 dark:bg-red-950 dark:text-red-100",
  2: "bg-orange-100 text-orange-900 dark:bg-orange-950 dark:text-orange-100",
  3: "bg-green-100 text-green-900 dark:bg-green-950 dark:text-green-100",
  4: "bg-green-600 text-white",
};
