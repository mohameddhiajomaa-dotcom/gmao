import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type ItemCategory = components["schemas"]["ItemCategory"];
export type ItemCategoryInput = components["schemas"]["ItemCategoryRequest"];
export type ItemCategoryAttribute = components["schemas"]["ItemCategoryAttribute"];
export type ItemCategoryAttributeInput = components["schemas"]["ItemCategoryAttributeRequest"];
export type TechnicalFamily = components["schemas"]["TechnicalFamilyEnum"];

export const itemCategoriesKeys = {
  all: ["item-categories"] as const,
  list: () => ["item-categories", "list"] as const,
  detail: (id: string) => ["item-categories", "detail", id] as const,
};

/** Familles et sous-familles, dans l'ordre de l'arbre : petite table, chargée en entier. */
export function useItemCategories() {
  return useQuery({
    queryKey: itemCategoriesKeys.list(),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/item-categories/", {
        params: { query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Familles indisponibles");
      return data.results;
    },
  });
}

export function useItemCategory(id: string | null | undefined) {
  return useQuery({
    queryKey: itemCategoriesKeys.detail(id ?? ""),
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/item-categories/{id}/", {
        params: { path: { id: id as string } },
      });
      if (error || !data) throw error ?? new Error("Famille indisponible");
      return data;
    },
  });
}

function useInvalidate() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: itemCategoriesKeys.all });
}

export function useSaveItemCategory() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: ItemCategoryInput }) => {
      if (id) {
        const { data, error } = await api.PATCH("/api/v1/item-categories/{id}/", {
          params: { path: { id } },
          body,
        });
        if (error || !data) throw error ?? new Error("Enregistrement impossible");
        return data;
      }
      const { data, error } = await api.POST("/api/v1/item-categories/", { body });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteItemCategory() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/item-categories/{id}/", {
        params: { path: { id } },
      });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

/** Actions de l'éditeur d'attributs partagé pour une famille d'articles. */
export function useCategoryAttributeActions(categoryId: string) {
  const invalidate = useInvalidate();
  const save = useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: ItemCategoryAttributeInput }) => {
      const path = { category_pk: categoryId };
      if (id) {
        const { data, error } = await api.PATCH(
          "/api/v1/item-categories/{category_pk}/attributes/{id}/",
          { params: { path: { ...path, id } }, body },
        );
        if (error || !data) throw error ?? new Error("Enregistrement impossible");
        return data;
      }
      const { data, error } = await api.POST("/api/v1/item-categories/{category_pk}/attributes/", {
        params: { path },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
  const remove = useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/item-categories/{category_pk}/attributes/{id}/", {
        params: { path: { category_pk: categoryId, id } },
      });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
  return {
    save: (id: string | undefined, body: ItemCategoryAttributeInput) =>
      save.mutateAsync({ id, body }),
    remove: (id: string) => remove.mutateAsync(id),
  };
}

/** Désignation normalisée proposée pour des valeurs d'attributs (rien n'est enregistré). */
export async function previewDesignation(
  categoryId: string,
  attributes: Record<string, unknown>,
): Promise<string> {
  const { data, error } = await api.POST("/api/v1/item-categories/{id}/designation-preview/", {
    params: { path: { id: categoryId } },
    body: { attributes },
  });
  if (error || !data) throw error ?? new Error("Aperçu indisponible");
  return data.designation;
}
