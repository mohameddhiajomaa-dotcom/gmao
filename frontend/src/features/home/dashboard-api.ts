import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type DashboardWidget = components["schemas"]["DashboardWidget"];
export type DashboardViewRef = components["schemas"]["DashboardViewRef"];
/** Accueil : cartes de la vue active, vues de l'utilisateur, vue active (null : par défaut). */
export type Dashboard = {
  widgets: DashboardWidget[];
  views: DashboardViewRef[];
  active_view: string | null;
  /** Vue de mon rôle retirée de la liste (bloc 4.2). */
  role_view_hidden: boolean;
};
export type WidgetData = components["schemas"]["WidgetData"];
export type WidgetItem = components["schemas"]["WidgetItem"];
export type WidgetState = { code: string; visible: boolean };
export type WidgetFilters = components["schemas"]["DashboardWidgetFilters"];
export type WidgetFilterOptions = components["schemas"]["WidgetFilterOptions"];
export type FilterField = "site" | "family" | "machine" | "period";
export const PERIODS = [
  "this_month",
  "last_month",
  "last_3_months",
  "last_12_months",
  "this_year",
  "custom",
] as const;
export type Period = (typeof PERIODS)[number];

export const EMPTY_FILTERS: WidgetFilters = {
  sites: [],
  families: [],
  machines: [],
  period: "",
  from: null,
  to: null,
};

/** Filtre complet (une vue ancienne ou un widget sans filtre donne le filtre vide). */
export function normalizeFilters(filters?: Partial<WidgetFilters> | null): WidgetFilters {
  return { ...EMPTY_FILTERS, ...(filters ?? {}) };
}

/** Nombre de champs filtrés : le « (n) » du bouton « Filtre ». */
export function filterCount(filters: WidgetFilters): number {
  return (
    [filters.sites.length, filters.families.length, filters.machines.length].filter(Boolean)
      .length + (filters.period ? 1 : 0)
  );
}

const keys = {
  layout: ["dashboard", "layout"] as const,
  widget: (code: string, filters?: WidgetFilters) =>
    ["dashboard", "widget", code, filters ?? EMPTY_FILTERS] as const,
  options: (code: string) => ["dashboard", "filter-options", code] as const,
};

function asDashboard(data: Partial<Dashboard>): Dashboard {
  return {
    widgets: data.widgets ?? [],
    views: data.views ?? [],
    active_view: data.active_view ?? null,
    role_view_hidden: data.role_view_hidden ?? false,
  };
}

const ARRIVED = "gmao.dashboard.arrived";

/** Première ouverture de l'accueil dans la session : la vue d'arrivée s'applique (bloc 4.2). */
function firstVisit(): boolean {
  try {
    if (window.sessionStorage.getItem(ARRIVED)) return false;
    window.sessionStorage.setItem(ARRIVED, "1");
    return true;
  } catch {
    return false;
  }
}

/** Accueil : cartes de la vue active (sinon modèle des rôles et disposition personnelle). */
export function useDashboard(enabled = true) {
  return useQuery({
    queryKey: keys.layout,
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/dashboard/", {
        params: { query: firstVisit() ? { arrive: true } : {} },
      });
      if (error || !data) throw error ?? new Error("Accueil indisponible");
      return asDashboard(data);
    },
  });
}

/** Enregistre la disposition de la « Vue par défaut » ; l'écran suit aussitôt. */
export function useSaveLayout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (widgets: DashboardWidget[]) => {
      const { data, error } = await api.PUT("/api/v1/dashboard/layout/", {
        body: { widgets: widgets.map(({ code, visible }) => ({ code, visible })) },
      });
      if (error || !data) throw error ?? new Error("Disposition non enregistrée");
      return asDashboard(data);
    },
    onMutate: (widgets) => {
      const previous = queryClient.getQueryData<Dashboard>(keys.layout);
      if (previous) queryClient.setQueryData(keys.layout, { ...previous, widgets });
      return { previous };
    },
    onError: (_error, _widgets, context) => {
      if (context?.previous) queryClient.setQueryData(keys.layout, context.previous);
    },
    onSuccess: (dashboard) => queryClient.setQueryData(keys.layout, dashboard),
  });
}

/** Cartes d'une vue telles qu'enregistrées : ordre, visibilité, filtre de chacune. */
export function viewWidgets(widgets: DashboardWidget[]) {
  return widgets.map(({ code, visible, filters }) => ({ code, visible, filters }));
}

/** « Enregistrer sous… » : nouvelle vue, aussitôt choisie par le serveur. */
export function useCreateView() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { name: string; widgets: DashboardWidget[] }) => {
      const { data, error } = await api.POST("/api/v1/dashboard/views/", {
        body: { name: body.name, widgets: viewWidgets(body.widgets) },
      });
      if (error || !data) throw error ?? new Error("Vue non enregistrée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.layout }),
  });
}

/** « Enregistrer la vue » (cartes) ou « Renommer » (nom). */
export function useUpdateView() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      id: string;
      name?: string;
      widgets?: DashboardWidget[];
      isHome?: boolean;
    }) => {
      const { data, error } = await api.PUT("/api/v1/dashboard/views/{id}/", {
        params: { path: { id: body.id } },
        body: {
          ...(body.name !== undefined ? { name: body.name } : {}),
          ...(body.isHome !== undefined ? { is_home: body.isHome } : {}),
          ...(body.widgets ? { widgets: viewWidgets(body.widgets) } : {}),
        },
      });
      if (error || !data) throw error ?? new Error("Vue non enregistrée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.layout }),
  });
}

export function useDeleteView() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/dashboard/views/{id}/", {
        params: { path: { id } },
      });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.layout }),
  });
}

/** Choisit la vue de l'accueil (null : « Vue par défaut »). */
export function useActivateView() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (view: string | null) => {
      const { data, error } = await api.PUT("/api/v1/dashboard/active-view/", {
        body: { view },
      });
      if (error || !data) throw error ?? new Error("Vue indisponible");
      return asDashboard(data);
    },
    onSuccess: (dashboard) => queryClient.setQueryData(keys.layout, dashboard),
  });
}

/** Masque ou rétablit la vue de mon rôle (bloc 4.2, E68). */
export function useRoleView() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (hidden: boolean) => {
      const { data, error } = await api.PUT("/api/v1/dashboard/role-view/", {
        body: { hidden },
      });
      if (error || !data) throw error ?? new Error("Vue indisponible");
      return asDashboard(data);
    },
    onSuccess: (dashboard) => queryClient.setQueryData(keys.layout, dashboard),
  });
}

export function useResetLayout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const { error } = await api.DELETE("/api/v1/dashboard/layout/");
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.layout }),
  });
}

/** Données d'un widget sur son filtre, rafraîchies chaque minute et au retour sur l'onglet. */
export function useWidget(code: string, filters: WidgetFilters = EMPTY_FILTERS) {
  return useQuery({
    queryKey: keys.widget(code, filters),
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
    placeholderData: keepPreviousData,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/dashboard/widgets/{code}/", {
        params: {
          path: { code },
          query: {
            site: filters.sites.length ? filters.sites : undefined,
            family: filters.families.length ? filters.families : undefined,
            machine: filters.machines.length ? filters.machines : undefined,
            period: (filters.period || undefined) as Period | undefined,
            from: filters.period === "custom" ? (filters.from ?? undefined) : undefined,
            to: filters.period === "custom" ? (filters.to ?? undefined) : undefined,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Widget indisponible");
      return data;
    },
  });
}

/** Valeurs proposées dans la fenêtre « Filtre », chargées à son ouverture. */
export function useWidgetOptions(code: string, enabled: boolean) {
  return useQuery({
    queryKey: keys.options(code),
    enabled,
    staleTime: 5 * 60_000,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/dashboard/widgets/{code}/filter-options/", {
        params: { path: { code } },
      });
      if (error || !data) throw error ?? new Error("Filtre indisponible");
      return data;
    },
  });
}
