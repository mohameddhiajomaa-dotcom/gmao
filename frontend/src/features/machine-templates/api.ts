import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type MachineTemplate = components["schemas"]["MachineTemplate"];
export type MachineTemplateInput = components["schemas"]["MachineTemplateRequest"];
export type MachineTemplateUpdate = components["schemas"]["PatchedMachineTemplateRequest"];
export type TemplateStatus = components["schemas"]["MachineTemplateStatusEnum"];
export type TemplateNode = components["schemas"]["TemplateNode"];
export type TemplateNodeInput = components["schemas"]["PatchedTemplateNodeRequest"];
export type InstantiateInput = components["schemas"]["InstantiateRequest"];

export const templatesKeys = {
  all: ["machine-templates"] as const,
  list: (status?: TemplateStatus) => ["machine-templates", "list", status ?? "all"] as const,
  detail: (id: string) => ["machine-templates", "detail", id] as const,
  versions: (id: string) => ["machine-templates", "versions", id] as const,
  nodes: (id: string) => ["machine-templates", "nodes", id] as const,
};

export function useTemplates(status?: TemplateStatus) {
  return useQuery({
    queryKey: templatesKeys.list(status),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/machine-templates/", {
        params: { query: { status, page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Modèles indisponibles");
      return data.results;
    },
    placeholderData: keepPreviousData,
  });
}

export function useTemplate(id: string | null | undefined) {
  return useQuery({
    queryKey: templatesKeys.detail(id ?? ""),
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/machine-templates/{id}/", {
        params: { path: { id: id as string } },
      });
      if (error || !data) throw error ?? new Error("Modèle indisponible");
      return data;
    },
  });
}

export function useTemplateVersions(id: string) {
  return useQuery({
    queryKey: templatesKeys.versions(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/machine-templates/{id}/versions/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Versions indisponibles");
      return data;
    },
  });
}

/** Nœuds du modèle, à plat, dans l'ordre de l'arbre (parent avant ses enfants). */
export function useTemplateNodes(id: string | null | undefined) {
  return useQuery({
    queryKey: templatesKeys.nodes(id ?? ""),
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/machine-templates/{template_pk}/nodes/", {
        params: { path: { template_pk: id as string } },
      });
      if (error || !data) throw error ?? new Error("Arbre indisponible");
      return data;
    },
  });
}

function useInvalidate() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: templatesKeys.all });
}

export function useCreateTemplate() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (body: MachineTemplateInput) => {
      const { data, error } = await api.POST("/api/v1/machine-templates/", { body });
      if (error || !data) throw error ?? new Error("Création impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useUpdateTemplate(id: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (body: MachineTemplateUpdate) => {
      const { data, error } = await api.PATCH("/api/v1/machine-templates/{id}/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Modification impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteTemplate() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/machine-templates/{id}/", {
        params: { path: { id } },
      });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

export function useActivateTemplate(id: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/machine-templates/{id}/activate/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Activation impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useNewVersion(id: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/machine-templates/{id}/new-version/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Nouvelle version impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useSaveNode(templateId: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: TemplateNodeInput }) => {
      if (id) {
        const { data, error } = await api.PATCH(
          "/api/v1/machine-templates/{template_pk}/nodes/{id}/",
          { params: { path: { template_pk: templateId, id } }, body },
        );
        if (error || !data) throw error ?? new Error("Enregistrement impossible");
        return data;
      }
      const { data, error } = await api.POST("/api/v1/machine-templates/{template_pk}/nodes/", {
        params: { path: { template_pk: templateId } },
        body: body as components["schemas"]["TemplateNodeRequest"],
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteNode(templateId: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/machine-templates/{template_pk}/nodes/{id}/", {
        params: { path: { template_pk: templateId, id } },
      });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

/** Crée une machine complète depuis un modèle actif (arbre compris). */
export function useInstantiate(templateId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: InstantiateInput) => {
      const { data, error } = await api.POST("/api/v1/machine-templates/{id}/instantiate/", {
        params: { path: { id: templateId } },
        body,
      });
      if (error || !data) throw error ?? new Error("Création impossible");
      return data;
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["assets"] });
      await queryClient.invalidateQueries({ queryKey: templatesKeys.all });
    },
  });
}

/** Enregistre une machine comme modèle (brouillon). */
export function useSaveAsTemplate(assetId: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (body: { code: string; name: string }) => {
      const { data, error } = await api.POST("/api/v1/assets/{id}/save-as-template/", {
        params: { path: { id: assetId } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export type TemplateBomLine = components["schemas"]["TemplateBomLine"];
export type TemplateBomLineInput = components["schemas"]["TemplateBomLineRequest"];

const bomKey = (id: string) => ["machine-templates", "bom", id] as const;

/** Nomenclature d'un modèle : niveau machine d'abord, puis nœud par nœud. */
export function useTemplateBom(templateId: string) {
  return useQuery({
    queryKey: bomKey(templateId),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/machine-templates/{template_pk}/bom/", {
        params: { path: { template_pk: templateId } },
      });
      if (error || !data) throw error ?? new Error("Nomenclature indisponible");
      return data;
    },
  });
}

export function useSaveTemplateBomLine(templateId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: TemplateBomLineInput }) => {
      const path = { template_pk: templateId };
      if (id) {
        const { data, error } = await api.PATCH(
          "/api/v1/machine-templates/{template_pk}/bom/{id}/",
          { params: { path: { ...path, id } }, body },
        );
        if (error || !data) throw error ?? new Error("Enregistrement impossible");
        return data;
      }
      const { data, error } = await api.POST("/api/v1/machine-templates/{template_pk}/bom/", {
        params: { path },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: bomKey(templateId) }),
  });
}

export function useDeleteTemplateBomLine(templateId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/machine-templates/{template_pk}/bom/{id}/", {
        params: { path: { template_pk: templateId, id } },
      });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: bomKey(templateId) }),
  });
}
