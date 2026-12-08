import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useTeams } from "@/features/teams/api";
import { regimeEnumValues } from "@/lib/api/schema";
import {
  useAssignCalendar,
  useSaveShiftType,
  useSaveWorkCalendar,
  type ShiftType,
  type WorkCalendar,
} from "./api";
import { FormError } from "./FormError";
import { useSubmit } from "./form";

/** Nouveau poste ou modification : code, libellé, horaires, heures payées. */
export function ShiftDialog({
  site,
  shift,
  onOpenChange,
}: {
  site: string;
  shift?: ShiftType;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const save = useSaveShiftType();
  const { errors, formError, run } = useSubmit(() => onOpenChange(false));
  const [values, setValues] = useState({
    code: shift?.code ?? "",
    label: shift?.label ?? "",
    start_time: shift ? shift.start_time.slice(0, 5) : "08:00",
    end_time: shift ? shift.end_time.slice(0, 5) : "16:00",
    paid_hours: shift?.paid_hours ?? "8",
  });
  const set = (name: keyof typeof values) => (event: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [name]: event.target.value }));

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{shift ? t("calendars.editShift") : t("calendars.newShift")}</DialogTitle>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void run(() => save.mutateAsync({ id: shift?.id, body: { site, ...values } as never }));
          }}
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="shift-code" label={t("calendars.code")} error={errors.code}>
              <Input id="shift-code" value={values.code} onChange={set("code")} />
            </Field>
            <Field id="shift-label" label={t("calendars.label")} error={errors.label}>
              <Input id="shift-label" value={values.label} onChange={set("label")} />
            </Field>
            <Field id="shift-start" label={t("calendars.start")} error={errors.start_time}>
              <Input
                id="shift-start"
                type="time"
                value={values.start_time}
                onChange={set("start_time")}
              />
            </Field>
            <Field id="shift-end" label={t("calendars.end")} error={errors.end_time}>
              <Input
                id="shift-end"
                type="time"
                value={values.end_time}
                onChange={set("end_time")}
              />
            </Field>
            <Field id="shift-hours" label={t("calendars.paidHours")} error={errors.paid_hours}>
              <Input
                id="shift-hours"
                inputMode="decimal"
                value={values.paid_hours}
                onChange={set("paid_hours")}
              />
            </Field>
          </div>
          <FormError message={formError} />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={save.isPending}>
              {shift ? t("common.save") : t("common.create")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Calendrier de travail : nom, régime, durée du cycle et poste de chaque jour du cycle. */
export function CalendarDialog({
  site,
  calendar,
  shifts,
  onOpenChange,
}: {
  site: string;
  calendar?: WorkCalendar;
  shifts: ShiftType[];
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const save = useSaveWorkCalendar();
  const { errors, formError, run } = useSubmit(() => onOpenChange(false));
  const [name, setName] = useState(calendar?.name ?? "");
  const [regime, setRegime] = useState<string>(calendar?.regime ?? "DAY");
  const [cycle, setCycle] = useState(String(calendar?.cycle_days ?? 7));
  const [pattern, setPattern] = useState<string[]>(calendar?.pattern ?? []);
  const days = Math.min(Math.max(Number(cycle) || 0, 0), 56);
  const codes = Array.from({ length: days }, (_, index) => pattern[index] ?? "OFF");

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>
            {calendar ? t("calendars.editCalendar") : t("calendars.newCalendar")}
          </DialogTitle>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void run(() =>
              save.mutateAsync({
                id: calendar?.id,
                body: {
                  site,
                  name,
                  regime: regime as WorkCalendar["regime"],
                  cycle_days: days,
                  pattern: codes,
                },
              }),
            );
          }}
        >
          <div className="grid gap-4 sm:grid-cols-3">
            <Field id="calendar-name" label={t("calendars.name")} error={errors.name}>
              <Input
                id="calendar-name"
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
            </Field>
            <Field id="calendar-regime" label={t("calendars.regime")} error={errors.regime}>
              <NativeSelect
                id="calendar-regime"
                className="w-full"
                value={regime}
                onChange={(event) => setRegime(event.target.value)}
              >
                {regimeEnumValues.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`calendars.regimes.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="calendar-cycle" label={t("calendars.cycleDays")} error={errors.cycle_days}>
              <Input
                id="calendar-cycle"
                inputMode="numeric"
                value={cycle}
                onChange={(event) => setCycle(event.target.value)}
              />
            </Field>
          </div>
          <fieldset className="grid gap-2">
            <legend className="text-sm font-medium">{t("calendars.pattern")}</legend>
            <div className="grid grid-cols-3 gap-2 sm:grid-cols-7">
              {codes.map((code, index) => (
                <label key={index} className="grid gap-1 text-xs">
                  <span>{t("calendars.day", { number: index + 1 })}</span>
                  <NativeSelect
                    aria-label={t("calendars.day", { number: index + 1 })}
                    value={code}
                    onChange={(event) => {
                      const next = [...codes];
                      next[index] = event.target.value;
                      setPattern(next);
                    }}
                  >
                    <NativeSelectOption value="OFF">{t("calendars.off")}</NativeSelectOption>
                    {shifts.map((shift) => (
                      <NativeSelectOption key={shift.id} value={shift.code}>
                        {shift.code}
                      </NativeSelectOption>
                    ))}
                  </NativeSelect>
                </label>
              ))}
            </div>
            {errors.pattern && <p className="text-sm text-destructive">{errors.pattern}</p>}
          </fieldset>
          <FormError message={formError} />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={save.isPending}>
              {calendar ? t("common.save") : t("common.create")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Affecte un calendrier à une équipe du site, avec le jour 1 du cycle (rotation). */
export function AssignDialog({
  calendar,
  onOpenChange,
}: {
  calendar: WorkCalendar;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const assign = useAssignCalendar();
  const { data: teams = [] } = useTeams(calendar.site);
  const { errors, formError, run } = useSubmit(() => onOpenChange(false));
  const today = new Date().toISOString().slice(0, 10);
  const [team, setTeam] = useState("");
  const [cycleStart, setCycleStart] = useState(today);
  const [validFrom, setValidFrom] = useState(today);

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("calendars.assignTitle", { name: calendar.name })}</DialogTitle>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void run(() =>
              assign.mutateAsync({
                work_calendar: calendar.id,
                team: team || null,
                cycle_start: cycleStart,
                valid_from: validFrom,
              }),
            );
          }}
        >
          <Field id="assign-team" label={t("calendars.team")} error={errors.team}>
            <NativeSelect
              id="assign-team"
              className="w-full"
              value={team}
              onChange={(event) => setTeam(event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {teams.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {row.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="assign-cycle" label={t("calendars.cycleStart")} error={errors.cycle_start}>
              <Input
                id="assign-cycle"
                type="date"
                value={cycleStart}
                onChange={(event) => setCycleStart(event.target.value)}
              />
            </Field>
            <Field id="assign-from" label={t("calendars.validFrom")} error={errors.valid_from}>
              <Input
                id="assign-from"
                type="date"
                value={validFrom}
                onChange={(event) => setValidFrom(event.target.value)}
              />
            </Field>
          </div>
          <p className="text-sm text-muted-foreground">{t("calendars.assignHelp")}</p>
          <FormError message={formError} />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={assign.isPending}>
              {t("calendars.assign")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
