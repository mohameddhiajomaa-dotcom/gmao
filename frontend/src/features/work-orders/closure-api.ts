import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { useWorkOrderChanged } from "./sheet-api";

export type ClosureCheck = components["schemas"]["ClosureCheck"];
export type ClosureInput = components["schemas"]["PatchedClosureRequest"];
export type FailureNode = {
  id: string;
  code: string;
  label: string;
  level: string;
  /** Autres noms du mode (bloc 1) : la recherche les retrouve. */
  synonyms?: string[];
  children: FailureNode[];
};

const keys = {
  check: (id: string) => ["work-orders", "closure-check", id] as const,
  tree: (asset: string) => ["failure-codes", "tree", asset] as const,
};

export function useClosureCheck(id: string) {
  return useQuery({
    queryKey: keys.check(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-orders/{id}/closure-check/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Conditions indisponibles");
      return data;
    },
  });
}

export function useFailureTree(assetId: string | null | undefined) {
  return useQuery({
    queryKey: keys.tree(assetId ?? "all"),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/failure-codes/tree/", {
        params: { query: { asset: assetId ?? undefined } },
      });
      if (error || !data) throw error ?? new Error("Codes indisponibles");
      return data as unknown as FailureNode[];
    },
    staleTime: 5 * 60_000,
  });
}

function useClosureChanged(id: string) {
  const queryClient = useQueryClient();
  const changed = useWorkOrderChanged(id);
  return () => {
    void queryClient.invalidateQueries({ queryKey: keys.check(id) });
    changed();
  };
}

export function useSaveClosure(id: string) {
  const changed = useClosureChanged(id);
  return useMutation({
    mutationFn: async (body: ClosureInput) => {
      const { data, error, response } = await api.PATCH("/api/v1/work-orders/{id}/closure/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return {
        workOrder: data,
        signatureCleared: response.headers.get("X-Signature-Cleared") === "1",
      };
    },
    onSuccess: changed,
  });
}

export function useSign(id: string) {
  const changed = useClosureChanged(id);
  return useMutation({
    mutationFn: async (body: { name: string; image: string }) => {
      const { data, error } = await api.POST("/api/v1/work-orders/{id}/sign/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Signature impossible");
      return data;
    },
    onSuccess: changed,
  });
}

/** Bon de travail : téléchargé avec le jeton, puis ouvert dans un nouvel onglet. */
export async function openWorkOrderPdf(id: string): Promise<void> {
  const { data, error } = await api.GET("/api/v1/work-orders/{id}/pdf/", {
    params: { path: { id } },
    parseAs: "blob",
  });
  if (error || !data) throw error ?? new Error("PDF indisponible");
  const url = URL.createObjectURL(data as Blob);
  window.open(url, "_blank", "noopener");
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

/** Image de la signature (document protégé : téléchargée avec le jeton). */
export function useSignatureImage(documentPath: string | null | undefined) {
  const [loaded, setLoaded] = useState<{ path: string; url: string } | null>(null);
  useEffect(() => {
    const match = documentPath ? /documents\/([^/]+)\/download/.exec(documentPath) : null;
    if (!documentPath || !match) return;
    let objectUrl: string | null = null;
    let cancelled = false;
    void api
      .GET("/api/v1/documents/{id}/download/", {
        params: { path: { id: match[1] } },
        parseAs: "blob",
      })
      .then(({ data }) => {
        if (cancelled || !data) return;
        objectUrl = URL.createObjectURL(data as Blob);
        setLoaded({ path: documentPath, url: objectUrl });
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [documentPath]);
  return loaded && loaded.path === documentPath ? loaded.url : null;
}
