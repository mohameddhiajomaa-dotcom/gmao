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
import { Textarea } from "@/components/ui/textarea";
import { absenceTypeEnumValues } from "@/lib/api/schema";
import { useDeclareAbsence, useSaveOvertime, type Absence } from "./api";
import { FormError } from "./FormError";
import { useSubmit } from "./form";

function nextDay(day: string): string {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + 1);
  return date.toISOString().slice(0, 10);
}

/** Déclarer une absence (journées entières), sans aucune information médicale (SPEC 9.3). */
export function AbsenceDialog({
  employeeId,
  onDeclared,
  onOpenChange,
}: {
  employeeId: string;
  onDeclared: (absence: Absence) => void;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const declare = useDeclareAbsence();
  const { errors, formError, run } = useSubmit(() => onOpenChange(false));
  const [type, setType] = useState("LEAVE");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [comment, setComment] = useState("");

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("calendars.declareAbsence")}</DialogTitle>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void run(async () => {
              const absence = await declare.mutateAsync({
                employee: employeeId,
                absence_type: type as Absence["absence_type"],
                starts_at: `${from}T00:00:00`,
                ends_at: `${nextDay(to || from)}T00:00:00`,
                comment,
              });
              onDeclared(absence);
            });
          }}
        >
          <Field id="absence-type" label={t("calendars.absenceType")} error={errors.absence_type}>
            <NativeSelect
              id="absence-type"
              className="w-full"
              value={type}
              onChange={(event) => setType(event.target.value)}
            >
              {absenceTypeEnumValues.map((value) => (
                <NativeSelectOption key={value} value={value}>
                  {t(`calendars.absenceTypes.${value}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="absence-from" label={t("calendars.from")} error={errors.starts_at}>
              <Input
                id="absence-from"
                type="date"
                value={from}
                onChange={(event) => setFrom(event.target.value)}
              />
            </Field>
            <Field id="absence-to" label={t("calendars.to")} error={errors.ends_at}>
              <Input
                id="absence-to"
                type="date"
                value={to}
                onChange={(event) => setTo(event.target.value)}
              />
            </Field>
          </div>
          <Field
            id="absence-comment"
            label={t("calendars.comment")}
            hint={t("calendars.noMedical")}
            error={errors.comment}
          >
            <Textarea
              id="absence-comment"
              value={comment}
              onChange={(event) => setComment(event.target.value)}
            />
          </Field>
          <FormError message={formError} />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={declare.isPending || !from}>
              {t("calendars.declare")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Saisir des heures supplémentaires : elles comptent une fois approuvées. */
export function OvertimeDialog({
  employeeId,
  onOpenChange,
}: {
  employeeId: string;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const save = useSaveOvertime();
  const { errors, formError, run } = useSubmit(() => onOpenChange(false));
  const [day, setDay] = useState("");
  const [start, setStart] = useState("08:00");
  const [end, setEnd] = useState("12:00");
  const [reason, setReason] = useState("");

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("calendars.addOvertime")}</DialogTitle>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            const endDay = end <= start ? nextDay(day) : day;
            void run(() =>
              save.mutateAsync({
                employee: employeeId,
                starts_at: `${day}T${start}:00`,
                ends_at: `${endDay}T${end}:00`,
                reason,
              }),
            );
          }}
        >
          <div className="grid gap-4 sm:grid-cols-3">
            <Field id="overtime-day" label={t("calendars.date")} error={errors.starts_at}>
              <Input
                id="overtime-day"
                type="date"
                value={day}
                onChange={(event) => setDay(event.target.value)}
              />
            </Field>
            <Field id="overtime-start" label={t("calendars.start")}>
              <Input
                id="overtime-start"
                type="time"
                value={start}
                onChange={(event) => setStart(event.target.value)}
              />
            </Field>
            <Field id="overtime-end" label={t("calendars.end")} error={errors.ends_at}>
              <Input
                id="overtime-end"
                type="time"
                value={end}
                onChange={(event) => setEnd(event.target.value)}
              />
            </Field>
          </div>
          <Field id="overtime-reason" label={t("calendars.reason")} error={errors.reason}>
            <Textarea
              id="overtime-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </Field>
          <FormError message={formError} />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={save.isPending || !day}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
