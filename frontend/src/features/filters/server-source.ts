import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { api } from "@/lib/api/client";
import type { FieldDef, FieldSource, FieldType, Option, Suggestion } from "./types";

/** Listes filtrables côté serveur (bloc 6.3). */
export type ServerResource =
  "work_orders" | "work_requests" | "assets" | "items" | "employees" | "stock" | "pm_plans";

export function useFilterSchema(resource: ServerResource) {
  return useQuery({
    queryKey: ["filters", resource, "schema"],
    staleTime: 10 * 60_000,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/filters/{resource}/schema/", {
        params: { path: { resource } },
      });
      if (error || !data) throw error ?? new Error("Champs indisponibles");
      return data;
    },
  });
}

async function options(
  resource: ServerResource,
  field: string,
  query: { search?: string; ids?: string; site?: string },
): Promise<Option[]> {
  const { data, error } = await api.GET("/api/v1/filters/{resource}/options/{field}/", {
    params: { path: { resource, field }, query },
  });
  if (error || !data) return [];
  return data;
}

/** Source de champs d'une liste : schéma, options et suggestions de l'API. */
export function useServerSource(
  resource: ServerResource,
  site?: string | null,
): FieldSource | null {
  const { data } = useFilterSchema(resource);
  return useMemo(() => {
    if (!data) return null;
    const fields: FieldDef[] = data.fields.map((row) => ({
      key: row.key,
      label: row.label,
      group: row.group,
      type: row.type as FieldType,
      operators: row.operators,
      choices: row.choices,
      hasOptions: row.has_options,
    }));
    const scope = site ? { site } : {};
    return {
      fields,
      loadOptions: (field, search) => options(resource, field, { ...scope, search }),
      resolveLabels: (field, ids) => options(resource, field, { ids: ids.join(",") }),
      suggest: async (text): Promise<Suggestion[]> => {
        const { data: rows } = await api.GET("/api/v1/filters/{resource}/suggest/", {
          params: { path: { resource }, query: { ...scope, q: text } },
        });
        return rows ?? [];
      },
    };
  }, [data, resource, site]);
}
