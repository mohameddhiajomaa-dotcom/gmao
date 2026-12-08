import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type Item = components["schemas"]["Item"];
export type ItemInput = components["schemas"]["ItemRequest"];
export type ItemUpdate = components["schemas"]["PatchedItemRequest"];
export type ItemCriticality = components["schemas"]["ItemCriticalityEnum"];
export type StockPolicy = components["schemas"]["StockPolicyEnum"];
export type Tracking = components["schemas"]["TrackingEnum"];
export type ItemReference = components["schemas"]["ItemReference"];
export type ItemReferenceInput = components["schemas"]["ItemReferenceRequest"];
export type ItemEquivalence = components["schemas"]["ItemEquivalence"];
export type ItemEquivalenceInput = components["schemas"]["ItemEquivalenceRequest"];
export type ReferenceSearchResult = components["schemas"]["ReferenceSearchResult"];

/** Type d'article (SPEC 10.1) : trois indicateurs indépendants (E18). */
export const ITEM_FLAGS = ["is_strategic", "is_consumable", "is_repairable"] as const;
export type ItemFlag = (typeof ITEM_FLAGS)[number];

export type ItemListParams = {
  page: number;
  /** Filtre sur mesure (bloc 6.3) : arbre JSON. */
  where?: string;
  search: string;
  category?: string;
  criticality?: ItemCriticality;
  flag?: ItemFlag;
  stockPolicy?: Item["stock_policy"];
  toReview?: boolean;
};

export const itemsKeys = {
  all: ["items"] as const,
  list: (params: ItemListParams) => ["items", "list", params] as const,
  detail: (id: string) => ["items", "detail", id] as const,
  references: (id: string) => ["items", "references", id] as const,
  equivalences: (id: string) => ["items", "equivalences", id] as const,
  byReference: (ref: string) => ["items", "by-reference", ref] as const,
  search: (text: string) => ["items", "search", text] as const,
};

/** Paramètres de la liste, communs à l'affichage et à l'export. */
export function listQuery(params: ItemListParams) {
  return {
    page: params.page,
    where: params.where,
    search: params.search || undefined,
    category: params.category,
    criticality: params.criticality,
    is_strategic: params.flag === "is_strategic" ? true : undefined,
    is_consumable: params.flag === "is_consumable" ? true : undefined,
    is_repairable: params.flag === "is_repairable" ? true : undefined,
    stock_policy: params.stockPolicy,
    review_status: params.toReview ? ("TO_REVIEW" as const) : undefined,
  };
}

export function useItems(params: ItemListParams) {
  return useQuery({
    queryKey: itemsKeys.list(params),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/items/", {
        params: { query: listQuery(params) },
      });
      if (error || !data) throw error ?? new Error("Articles indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function useItem(id: string) {
  return useQuery({
    queryKey: itemsKeys.detail(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/items/{id}/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Article indisponible");
      return data;
    },
  });
}

export function useCreateItem() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: ItemInput) => {
      const { data, error } = await api.POST("/api/v1/items/", { body });
      if (error || !data) throw error ?? new Error("Création impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: itemsKeys.all }),
  });
}

export function useUpdateItem(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: ItemUpdate) => {
      const { data, error } = await api.PATCH("/api/v1/items/{id}/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: (item) => {
      queryClient.setQueryData(itemsKeys.detail(id), item);
      return queryClient.invalidateQueries({ queryKey: ["items", "list"] });
    },
  });
}

/** Recherche par n'importe quelle référence (code interne, OEM, constructeur, fournisseur). */
export function useReferenceSearch(ref: string) {
  return useQuery({
    queryKey: itemsKeys.byReference(ref),
    enabled: ref.trim().length > 0,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/items/by-reference/", {
        params: { query: { ref } },
      });
      if (error || !data) throw error ?? new Error("Recherche indisponible");
      return data;
    },
  });
}

function useInvalidateItem(itemId: string) {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: itemsKeys.references(itemId) }),
      queryClient.invalidateQueries({ queryKey: itemsKeys.equivalences(itemId) }),
      queryClient.invalidateQueries({ queryKey: itemsKeys.detail(itemId) }),
    ]);
}

export function useItemReferences(itemId: string) {
  return useQuery({
    queryKey: itemsKeys.references(itemId),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/items/{item_pk}/references/", {
        params: { path: { item_pk: itemId } },
      });
      if (error || !data) throw error ?? new Error("Références indisponibles");
      return data;
    },
  });
}

export function useSaveReference(itemId: string) {
  const invalidate = useInvalidateItem(itemId);
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: ItemReferenceInput }) => {
      const path = { item_pk: itemId };
      if (id) {
        const { data, error } = await api.PATCH("/api/v1/items/{item_pk}/references/{id}/", {
          params: { path: { ...path, id } },
          body,
        });
        if (error || !data) throw error ?? new Error("Enregistrement impossible");
        return data;
      }
      const { data, error } = await api.POST("/api/v1/items/{item_pk}/references/", {
        params: { path },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteReference(itemId: string) {
  const invalidate = useInvalidateItem(itemId);
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/items/{item_pk}/references/{id}/", {
        params: { path: { item_pk: itemId, id } },
      });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

export function useItemEquivalences(itemId: string) {
  return useQuery({
    queryKey: itemsKeys.equivalences(itemId),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/items/{item_pk}/equivalences/", {
        params: { path: { item_pk: itemId } },
      });
      if (error || !data) throw error ?? new Error("Équivalences indisponibles");
      return data;
    },
  });
}

export function useSaveEquivalence(itemId: string) {
  const invalidate = useInvalidateItem(itemId);
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: ItemEquivalenceInput }) => {
      const path = { item_pk: itemId };
      if (id) {
        const { data, error } = await api.PATCH("/api/v1/items/{item_pk}/equivalences/{id}/", {
          params: { path: { ...path, id } },
          body,
        });
        if (error || !data) throw error ?? new Error("Enregistrement impossible");
        return data;
      }
      const { data, error } = await api.POST("/api/v1/items/{item_pk}/equivalences/", {
        params: { path },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteEquivalence(itemId: string) {
  const invalidate = useInvalidateItem(itemId);
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/items/{item_pk}/equivalences/{id}/", {
        params: { path: { item_pk: itemId, id } },
      });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

export type WhereUsed = components["schemas"]["WhereUsed"];

/** Machines et composants qui utilisent l'article (sur les sites de l'utilisateur). */
export function useWhereUsed(itemId: string) {
  return useQuery({
    queryKey: ["items", "where-used", itemId],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/items/{item_pk}/where-used/", {
        params: { path: { item_pk: itemId } },
      });
      if (error || !data) throw error ?? new Error("Usages indisponibles");
      return data;
    },
  });
}

/** Nombre d'articles signalés par la règle 12 (raccourci de la liste). */
export function useToReviewCount() {
  return useQuery({
    queryKey: ["items", "to-review", "count"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/items/to-review/", {
        params: { query: { page_size: 1 } },
      });
      if (error || !data) throw error ?? new Error("Articles indisponibles");
      return data.count;
    },
  });
}

export function useMarkReviewed(itemId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (note: string) => {
      const { data, error } = await api.POST("/api/v1/items/{id}/mark-reviewed/", {
        params: { path: { id: itemId } },
        body: { note },
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: (item) => {
      queryClient.setQueryData(itemsKeys.detail(itemId), item);
      return queryClient.invalidateQueries({ queryKey: ["items", "list"] });
    },
  });
}
