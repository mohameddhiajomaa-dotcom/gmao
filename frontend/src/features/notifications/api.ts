import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type AppNotification = components["schemas"]["Notification"];
export type Preference = components["schemas"]["Preference"];

const keys = { all: ["notifications"] as const };

/** Nombre de notifications non lues, interrogé toutes les 30 s (04-ecrans § 2.1). */
export function useUnreadCount() {
  return useQuery({
    queryKey: ["notifications", "unread-count"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/notifications/unread-count/");
      if (error || !data) throw error ?? new Error("Notifications indisponibles");
      return data.count;
    },
    refetchInterval: 30_000,
  });
}

export function useRecentNotifications(enabled: boolean) {
  return useQuery({
    queryKey: ["notifications", "recent"],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/notifications/", {
        params: { query: { page_size: 10 } },
      });
      if (error || !data) throw error ?? new Error("Notifications indisponibles");
      return data.results;
    },
  });
}

export function useMarkRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.POST("/api/v1/notifications/{id}/read/", {
        params: { path: { id } },
      });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}

export function useMarkAllRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const { error } = await api.POST("/api/v1/notifications/read-all/");
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}

export function usePreferences() {
  return useQuery({
    queryKey: ["notifications", "preferences"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/me/notification-preferences/");
      if (error || !data) throw error ?? new Error("Préférences indisponibles");
      return data;
    },
  });
}

export function useSavePreferences() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (rows: Pick<Preference, "event_type" | "in_app" | "email">[]) => {
      const { data, error } = await api.PUT("/api/v1/me/notification-preferences/", {
        body: rows as components["schemas"]["PreferenceRequest"][],
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications", "preferences"] }),
  });
}
