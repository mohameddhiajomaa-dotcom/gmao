import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type ShiftType = components["schemas"]["ShiftType"];
export type ShiftTypeInput = components["schemas"]["ShiftTypeRequest"];
export type WorkCalendar = components["schemas"]["WorkCalendar"];
export type WorkCalendarInput = components["schemas"]["WorkCalendarRequest"];
export type CalendarPreview = components["schemas"]["WorkCalendarPreview"];
export type CalendarAssignmentInput = components["schemas"]["CalendarAssignmentRequest"];
export type Holiday = components["schemas"]["Holiday"];
export type HolidayInput = components["schemas"]["HolidayRequest"];
export type Absence = components["schemas"]["Absence"];
export type AbsenceInput = components["schemas"]["AbsenceRequest"];
export type Overtime = components["schemas"]["Overtime"];
export type OvertimeInput = components["schemas"]["OvertimeRequest"];
export type Schedule = components["schemas"]["Schedule"];

const key = ["people", "calendars"] as const;
const fail = (message: string) => new Error(message);

export function useShiftTypes(site?: string | null) {
  return useQuery({
    queryKey: [...key, "shift-types", site ?? "all"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/shift-types/", {
        params: { query: { site: site ?? undefined, page_size: 200 } },
      });
      if (error || !data) throw error ?? fail("Postes indisponibles");
      return data.results;
    },
  });
}

export function useWorkCalendars(site?: string | null) {
  return useQuery({
    queryKey: [...key, "work-calendars", site ?? "all"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-calendars/", {
        params: { query: { site: site ?? undefined, page_size: 200 } },
      });
      if (error || !data) throw error ?? fail("Calendriers indisponibles");
      return data.results;
    },
  });
}

export function useCalendarPreview(id: string, from: string, to: string) {
  return useQuery({
    queryKey: [...key, "preview", id, from, to],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/work-calendars/{id}/preview/", {
        params: { path: { id }, query: { from, to } },
      });
      if (error || !data) throw error ?? fail("Vue du mois indisponible");
      return data;
    },
  });
}

export function useSchedule(employeeId: string, from: string, to: string) {
  return useQuery({
    queryKey: [...key, "schedule", employeeId, from, to],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/employees/{id}/schedule/", {
        params: { path: { id: employeeId }, query: { from, to } },
      });
      if (error || !data) throw error ?? fail("Calendrier indisponible");
      return data;
    },
  });
}

export function useHolidays(year: number) {
  return useQuery({
    queryKey: [...key, "holidays", year],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/holidays/", {
        params: { query: { year, page_size: 200 } },
      });
      if (error || !data) throw error ?? fail("Jours fériés indisponibles");
      return data.results;
    },
  });
}

function useInvalidating<TInput, TOutput>(run: (input: TInput) => Promise<TOutput>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });
}

export function useSaveShiftType() {
  return useInvalidating(async ({ id, body }: { id?: string; body: ShiftTypeInput }) => {
    const { data, error } = id
      ? await api.PATCH("/api/v1/shift-types/{id}/", { params: { path: { id } }, body })
      : await api.POST("/api/v1/shift-types/", { body });
    if (error || !data) throw error ?? fail("Enregistrement impossible");
    return data;
  });
}

export function useSaveWorkCalendar() {
  return useInvalidating(async ({ id, body }: { id?: string; body: WorkCalendarInput }) => {
    const { data, error } = id
      ? await api.PATCH("/api/v1/work-calendars/{id}/", { params: { path: { id } }, body })
      : await api.POST("/api/v1/work-calendars/", { body });
    if (error || !data) throw error ?? fail("Enregistrement impossible");
    return data;
  });
}

export function useAssignCalendar() {
  return useInvalidating(async (body: CalendarAssignmentInput) => {
    const { data, error } = await api.POST("/api/v1/calendar-assignments/", { body });
    if (error || !data) throw error ?? fail("Affectation impossible");
    return data;
  });
}

export function useSaveHoliday() {
  return useInvalidating(async (body: HolidayInput) => {
    const { data, error } = await api.POST("/api/v1/holidays/", { body });
    if (error || !data) throw error ?? fail("Enregistrement impossible");
    return data;
  });
}

export function useDeleteHoliday() {
  return useInvalidating(async (id: string) => {
    const { error } = await api.DELETE("/api/v1/holidays/{id}/", { params: { path: { id } } });
    if (error) throw error;
  });
}

export function useFixedHolidays() {
  return useInvalidating(async (body: { country: string; year: number }) => {
    const { data, error } = await api.POST("/api/v1/holidays/fixed/", { body });
    if (error || !data) throw error ?? fail("Pré-remplissage impossible");
    return data;
  });
}

export function useDeclareAbsence() {
  return useInvalidating(async (body: AbsenceInput) => {
    const { data, error } = await api.POST("/api/v1/absences/", { body });
    if (error || !data) throw error ?? fail("Déclaration impossible");
    return data;
  });
}

export function useSaveOvertime() {
  return useInvalidating(async (body: OvertimeInput) => {
    const { data, error } = await api.POST("/api/v1/overtime/", { body });
    if (error || !data) throw error ?? fail("Enregistrement impossible");
    return data;
  });
}

export function useDecideOvertime() {
  return useInvalidating(async ({ id, approve }: { id: string; approve: boolean }) => {
    const { data, error } = approve
      ? await api.POST("/api/v1/overtime/{id}/approve/", { params: { path: { id } } })
      : await api.POST("/api/v1/overtime/{id}/reject/", { params: { path: { id } } });
    if (error || !data) throw error ?? fail("Décision impossible");
    return data;
  });
}

/** Premier et dernier jour du mois de `month` (« AAAA-MM »). */
export function monthBounds(month: string): { from: string; to: string } {
  const [year, index] = month.split("-").map(Number);
  const last = new Date(Date.UTC(year, index, 0)).getUTCDate();
  return { from: `${month}-01`, to: `${month}-${String(last).padStart(2, "0")}` };
}

export function currentMonth(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

export function shiftMonth(month: string, delta: number): string {
  const [year, index] = month.split("-").map(Number);
  const date = new Date(Date.UTC(year, index - 1 + delta, 1));
  return `${date.getUTCFullYear()}-${String(date.getUTCMonth() + 1).padStart(2, "0")}`;
}

/** « 08:00 » depuis « 08:00:00 » ou une date ISO avec heure. */
export function hhmm(value: string): string {
  const time = value.includes("T") ? value.split("T")[1] : value;
  return time.slice(0, 5);
}

// Astreintes (lot 13.2)
export type OnCallShift = components["schemas"]["OnCallShift"];
export type OnCallCurrent = components["schemas"]["OnCallCurrent"];
export type OnCallGenerateInput = components["schemas"]["OnCallGenerateRequest"];

export function useOnCallCurrent() {
  return useQuery({
    queryKey: [...key, "on-call", "current"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/on-call-shifts/current/");
      if (error || !data) throw error ?? fail("Astreinte indisponible");
      return data;
    },
  });
}

export function useOnCallShifts(site: string | null, from: string, to: string) {
  return useQuery({
    queryKey: [...key, "on-call", site ?? "all", from, to],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/on-call-shifts/", {
        params: { query: { site: site ?? undefined, from, to, page_size: 200 } as never },
      });
      if (error || !data) throw error ?? fail("Planning d'astreinte indisponible");
      return data.results;
    },
  });
}

export function useSiteStaff(site: string | null) {
  return useQuery({
    queryKey: [...key, "staff", site ?? "all"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/employees/", {
        params: { query: { site: site ?? undefined, status: "ACTIVE", page_size: 200 } },
      });
      if (error || !data) throw error ?? fail("Personnel indisponible");
      return data.results;
    },
  });
}

export function useGenerateOnCall() {
  return useInvalidating(async (body: OnCallGenerateInput) => {
    const { data, error } = await api.POST("/api/v1/on-call-shifts/generate/", { body });
    if (error || !data) throw error ?? fail("Génération impossible");
    return data;
  });
}

export function useDeleteOnCall() {
  return useInvalidating(async (id: string) => {
    const { error } = await api.DELETE("/api/v1/on-call-shifts/{id}/", {
      params: { path: { id } },
    });
    if (error) throw error;
  });
}

/** Numéro composable pour un lien `tel:` (chiffres et « + » seulement). */
export function telHref(phone: string): string {
  return `tel:${phone.replace(/[^0-9+]/g, "")}`;
}
