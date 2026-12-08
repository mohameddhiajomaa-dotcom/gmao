import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components, paths } from "@/lib/api/schema";

export type Warehouse = components["schemas"]["Warehouse"];
export type WarehouseInput = components["schemas"]["WarehouseRequest"];
export type Bin = components["schemas"]["Bin"];
export type ItemStock = components["schemas"]["ItemStock"];
export type StockMovement = components["schemas"]["StockMovement"];
export type MovementType = components["schemas"]["MovementTypeEnum"];
export type Lot = components["schemas"]["Lot"];
export type ScanResult = components["schemas"]["ScanResult"];
export type IssueResult = components["schemas"]["IssueResult"];
export type ReceiveInput = components["schemas"]["ReceiveRequest"];
export type IssueInput = components["schemas"]["IssueRequest"];
export type TransferInput = components["schemas"]["TransferRequest"];
export type AdjustInput = components["schemas"]["AdjustRequest"];
export type ScrapInput = components["schemas"]["ScrapRequest"];

export const stockKeys = {
  all: ["stock"] as const,
  warehouses: (site?: string | null) => ["stock", "warehouses", site ?? "all"] as const,
  bins: (warehouse: string, page: number) => ["stock", "bins", warehouse, page] as const,
  lines: (params: StockParams) => ["stock", "lines", params] as const,
  movements: (params: MovementParams) => ["stock", "movements", params] as const,
  lots: (params: Record<string, unknown>) => ["stock", "lots", params] as const,
};

export function useWarehouses(site?: string | null) {
  return useQuery({
    queryKey: stockKeys.warehouses(site),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/warehouses/", {
        params: { query: { site: site ?? undefined, page_size: 100 } },
      });
      if (error || !data) throw error ?? new Error("Magasins indisponibles");
      return data.results;
    },
  });
}

export function useSaveWarehouse() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: WarehouseInput }) => {
      const { data, error } = id
        ? await api.PATCH("/api/v1/warehouses/{id}/", { params: { path: { id } }, body })
        : await api.POST("/api/v1/warehouses/", { body });
      if (error || !data) throw error ?? new Error("Magasin non enregistré");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: stockKeys.all }),
  });
}

export function useBins(warehouse: string | null, page = 1) {
  return useQuery({
    queryKey: stockKeys.bins(warehouse ?? "", page),
    enabled: Boolean(warehouse),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/warehouses/{warehouse_pk}/bins/", {
        params: { path: { warehouse_pk: warehouse as string }, query: { page, page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Emplacements indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

/** Contenu d'un emplacement (bloc 5.2) : articles rangés, quantités, lots. */
export function useBinContents(warehouse: string, bin: string) {
  return useQuery({
    queryKey: [...stockKeys.all, "bin-contents", warehouse, bin],
    queryFn: async () => {
      const { data, error } = await api.GET(
        "/api/v1/warehouses/{warehouse_pk}/bins/{id}/contents/",
        {
          params: { path: { warehouse_pk: warehouse, id: bin } },
        },
      );
      if (error || !data) throw error ?? new Error("Contenu indisponible");
      return data;
    },
  });
}

export function useGenerateBins(warehouse: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: components["schemas"]["GenerateBinsRequest"]) => {
      const { data, error } = await api.POST("/api/v1/warehouses/{warehouse_pk}/bins/generate/", {
        params: { path: { warehouse_pk: warehouse } },
        body,
      });
      if (error || !data) throw error ?? new Error("Emplacements non créés");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: stockKeys.all }),
  });
}

type SupplyPolicyFilter = NonNullable<
  NonNullable<paths["/api/v1/stock/"]["get"]["parameters"]["query"]>["supply_policy"]
>;

export type StockParams = {
  page?: number;
  /** Filtre sur mesure (bloc 5.1) : arbre JSON. */
  where?: string;
  warehouse?: string;
  item?: string;
  search?: string;
  inStock?: boolean;
  /** Politique d'approvisionnement de l'article (lot 11.3). */
  policy?: string;
  /** Lignes sous un seuil appliqué (lot 11.3). */
  alert?: "" | "below_reorder_point" | "below_safety_stock";
};

export function useStock(params: StockParams, enabled = true) {
  return useQuery({
    queryKey: stockKeys.lines(params),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/stock/", {
        params: {
          query: {
            page: params.page,
            where: params.where,
            warehouse: params.warehouse || undefined,
            item: params.item,
            search: params.search || undefined,
            in_stock: params.inStock || undefined,
            supply_policy: (params.policy || undefined) as SupplyPolicyFilter | undefined,
            below_reorder_point: params.alert === "below_reorder_point" || undefined,
            below_safety_stock: params.alert === "below_safety_stock" || undefined,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Stock indisponible");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

/** Tuiles de la liste du stock (bloc 5.1) : mêmes filtres que la liste. */
export function useStockSummary(params: { where?: string; inStock?: boolean; search?: string }) {
  return useQuery({
    queryKey: [...stockKeys.all, "summary", params],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/stock/summary/", {
        params: {
          query: {
            where: params.where,
            in_stock: params.inStock || undefined,
            search: params.search || undefined,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Synthèse indisponible");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export type MovementParams = {
  page?: number;
  pageSize?: number;
  item?: string;
  warehouse?: string;
  movementType?: MovementType | "";
  workOrder?: string;
  search?: string;
  /** Période (bloc 5.2) : AAAA-MM-JJ. */
  dateFrom?: string;
};

export function useMovements(params: MovementParams, enabled = true) {
  return useQuery({
    queryKey: stockKeys.movements(params),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/stock-movements/", {
        params: {
          query: {
            page: params.page,
            page_size: params.pageSize,
            item: params.item,
            warehouse: params.warehouse || undefined,
            movement_type: params.movementType || undefined,
            work_order: params.workOrder,
            search: params.search || undefined,
            date_from: params.dateFrom,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Mouvements indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

/** Onglet « Mouvements » d'une pièce (bloc 5.2) : totaux et solde par magasin. */
export function useItemMovementSummary(item: string, dateFrom?: string) {
  return useQuery({
    queryKey: [...stockKeys.all, "item-summary", item, dateFrom ?? "all"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/stock-movements/item-summary/", {
        params: { query: { item, date_from: dateFrom } },
      });
      if (error || !data) throw error ?? new Error("Mouvements indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

function useStockMutation<Input, Output>(send: (body: Input) => Promise<Output>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: send,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: stockKeys.all }),
  });
}

export function useReceive() {
  return useStockMutation(async (body: ReceiveInput) => {
    const { data, error } = await api.POST("/api/v1/stock-movements/receive/", { body });
    if (error || !data) throw error ?? new Error("Entrée refusée");
    return data;
  });
}

export function useIssue() {
  return useStockMutation(async (body: IssueInput) => {
    const { data, error } = await api.POST("/api/v1/stock-movements/issue/", { body });
    if (error || !data) throw error ?? new Error("Sortie refusée");
    return data;
  });
}

export function useTransfer() {
  return useStockMutation(async (body: TransferInput) => {
    const { data, error } = await api.POST("/api/v1/stock-movements/transfer/", { body });
    if (error || !data) throw error ?? new Error("Transfert refusé");
    return data;
  });
}

export function useAdjust() {
  return useStockMutation(async (body: AdjustInput) => {
    const { data, error } = await api.POST("/api/v1/stock-movements/adjust/", { body });
    if (error || !data) throw error ?? new Error("Ajustement refusé");
    return data;
  });
}

export function useScrap() {
  return useStockMutation(async (body: ScrapInput) => {
    const { data, error } = await api.POST("/api/v1/stock-movements/scrap/", { body });
    if (error || !data) throw error ?? new Error("Rebut refusé");
    return data;
  });
}

export function useLots(params: { item?: string; warehouse?: string; expiringWithin?: number }) {
  return useQuery({
    queryKey: stockKeys.lots(params),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/lots/", {
        params: {
          query: {
            item: params.item,
            warehouse: params.warehouse,
            expiring_within: params.expiringWithin,
            page_size: 100,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Lots indisponibles");
      return data.results;
    },
  });
}

/** Résout un code scanné ou saisi (étiquette, QR de machine, code, référence, lot). */
export async function scanCode(code: string): Promise<ScanResult | null> {
  const { data, response } = await api.GET("/api/v1/scan/", { params: { query: { code } } });
  if (response.status === 404 || !data) return null;
  return data;
}

async function openPdf(promise: Promise<{ data?: unknown; error?: unknown }>) {
  const { data, error } = await promise;
  if (error || !data) throw error ?? new Error("PDF indisponible");
  const url = URL.createObjectURL(data as Blob);
  window.open(url, "_blank", "noopener");
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export function printBinLabels(bins: string[]) {
  return openPdf(api.POST("/api/v1/bins/labels/", { body: { bins }, parseAs: "blob" }));
}

export function printItemLabels(items: string[], warehouse?: string) {
  return openPdf(
    api.POST("/api/v1/items/labels/", { body: { items, warehouse }, parseAs: "blob" }),
  );
}
