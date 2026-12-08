import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { uploadForm } from "@/lib/api/files";
import type { components } from "@/lib/api/schema";

export type AttachedDocument = components["schemas"]["Document"];
export type ThreadComment = components["schemas"]["Comment"];

export function useDocuments(target: string) {
  return useQuery({
    queryKey: ["documents", target],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/documents/", {
        params: { query: { target, page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Documents indisponibles");
      return data.results;
    },
  });
}

export function useUploadDocument(target: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (fields: { kind: string; title: string; file: File }) =>
      uploadForm<AttachedDocument>("/api/v1/documents/", { target, ...fields }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["documents", target] }),
  });
}

export function useDeleteDocument(target: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/documents/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["documents", target] }),
  });
}

export function useComments(target: string) {
  return useQuery({
    queryKey: ["comments", target],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/comments/", {
        params: { query: { target, page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Commentaires indisponibles");
      return data.results;
    },
  });
}

export function usePostComment(target: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: string) => {
      const { data, error } = await api.POST("/api/v1/comments/", { body: { target, body } });
      if (error || !data) throw error ?? new Error("Publication impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["comments", target] }),
  });
}

export function useDeleteComment(target: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/comments/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["comments", target] }),
  });
}
