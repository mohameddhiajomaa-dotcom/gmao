import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

/** Feuilles de temps et indicateurs d'équipe (lot 24.2, E79). */
export type Timesheet = components["schemas"]["Timesheet"];
export type WeekView = components["schemas"]["WeekView"];
export type LineInput = components["schemas"]["LineRequest"];
export type TeamMeasures = components["schemas"]["TeamMeasures"];
export type Measures = components["schemas"]["Measures"];

const KEY = ["timesheets"] as const;

export function useTimesheetWeek(params: { employee?: string; week?: string }, enabled = true) {
  return useQuery({
    queryKey: [...KEY, "week", params],
    enabled,
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/timesheets/week/", {
        params: { query: { employee: params.employee, week: params.week } },
      });
      if (error || !data) throw error ?? new Error("Semaine indisponible");
      return data;
    },
  });
}

export function useTimesheetsToValidate(enabled = true) {
  return useQuery({
    queryKey: [...KEY, "to-validate"],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/timesheets/", {
        params: { query: { to_validate: true, page_size: 100 } },
      });
      if (error || !data) throw error ?? new Error("Feuilles indisponibles");
      return data.results;
    },
  });
}

function useTimesheetMutation<TInput, TResult>(run: (input: TInput) => Promise<TResult>) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: run, onSuccess: () => queryClient.invalidateQueries() });
}

export function useOpenTimesheet() {
  return useTimesheetMutation(async (week: string) => {
    const { data, error } = await api.POST("/api/v1/timesheets/open/", { body: { week } });
    if (error || !data) throw error ?? new Error("Feuille indisponible");
    return data;
  });
}

export function useTimesheetActions() {
  return {
    submit: useTimesheetMutation(async (id: string) => {
      const { data, error } = await api.POST("/api/v1/timesheets/{id}/submit/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Soumission refusée");
      return data;
    }),
    validate: useTimesheetMutation(async (id: string) => {
      const { data, error } = await api.POST("/api/v1/timesheets/{id}/validate/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Validation refusée");
      return data;
    }),
    reopen: useTimesheetMutation(async (id: string) => {
      const { data, error } = await api.POST("/api/v1/timesheets/{id}/reopen/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? new Error("Réouverture refusée");
      return data;
    }),
    reject: useTimesheetMutation(async ({ id, comment }: { id: string; comment: string }) => {
      const { data, error } = await api.POST("/api/v1/timesheets/{id}/reject/", {
        params: { path: { id } },
        body: { comment },
      });
      if (error || !data) throw error ?? new Error("Refus impossible");
      return data;
    }),
    addLine: useTimesheetMutation(async ({ id, ...body }: LineInput & { id: string }) => {
      const { data, error } = await api.POST("/api/v1/timesheets/{id}/lines/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Ligne refusée");
      return data;
    }),
    deleteLine: useTimesheetMutation(async ({ id, lid }: { id: string; lid: string }) => {
      const { error } = await api.DELETE("/api/v1/timesheets/{id}/lines/{lid}/", {
        params: { path: { id, lid } },
      });
      if (error) throw error;
    }),
  };
}

export function useTeamIndicators(site: string | null, period: { from: string; to: string }) {
  return useQuery({
    queryKey: ["team-indicators", site, period],
    enabled: Boolean(site),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/team-indicators/", {
        params: { query: { site: site ?? "", from: period.from, to: period.to } },
      });
      if (error || !data) throw error ?? new Error("Indicateurs indisponibles");
      return data;
    },
  });
}

export function useEmployeeIndicators(employee: string, enabled: boolean) {
  return useQuery({
    queryKey: ["employee-indicators", employee],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/employees/{id}/indicators/", {
        params: { path: { id: employee } },
      });
      if (error || !data) throw error ?? new Error("Indicateurs indisponibles");
      return data;
    },
  });
}

/** Lundi (AAAA-MM-JJ) de la semaine de `day`, décalé de `weeks` semaines. */
export function mondayOf(day: Date, weeks = 0): string {
  const copy = new Date(day.getFullYear(), day.getMonth(), day.getDate() + weeks * 7);
  copy.setDate(copy.getDate() - ((copy.getDay() + 6) % 7));
  const month = String(copy.getMonth() + 1).padStart(2, "0");
  const date = String(copy.getDate()).padStart(2, "0");
  return `${copy.getFullYear()}-${month}-${date}`;
}

export function percent(value: string | null | undefined): string {
  return value == null ? "—" : `${Math.round(Number(value) * 100)} %`;
}
