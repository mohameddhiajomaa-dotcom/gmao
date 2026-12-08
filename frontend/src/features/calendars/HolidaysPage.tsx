import { ChevronLeft, ChevronRight, Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { isApiError } from "@/lib/api/errors";
import { usePermission } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { formatDay } from "@/lib/format";
import { useDeleteHoliday, useFixedHolidays, useHolidays, useSaveHoliday } from "./api";
import { FormError } from "./FormError";
import { useSubmit } from "./form";

/** Administration › Jours fériés : par pays, ou propres à un site (SPEC 9.3). */
export function HolidaysPage() {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [year, setYear] = useState(() => new Date().getFullYear());
  const { data: holidays = [], isPending } = useHolidays(year);
  const canAdd = usePermission("people.add_holiday");
  const canDelete = usePermission("people.delete_holiday");
  const fixed = useFixedHolidays();
  const remove = useDeleteHoliday();
  const save = useSaveHoliday();
  const [day, setDay] = useState("");
  const [name, setName] = useState("");
  const [site, setSite] = useState("");
  const { errors, formError, run } = useSubmit(() => {
    setDay("");
    setName("");
  });

  async function handle(action: () => Promise<unknown>, success: string) {
    try {
      await action();
      toast.success(success);
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("holidays.title")}</h1>
        <div className="flex items-center gap-2">
          <Button
            variant="ghost"
            size="icon"
            aria-label={t("holidays.previousYear")}
            onClick={() => setYear((value) => value - 1)}
          >
            <ChevronLeft className="size-4" aria-hidden />
          </Button>
          <span data-testid="holiday-year" className="min-w-12 text-center font-medium">
            {year}
          </span>
          <Button
            variant="ghost"
            size="icon"
            aria-label={t("holidays.nextYear")}
            onClick={() => setYear((value) => value + 1)}
          >
            <ChevronRight className="size-4" aria-hidden />
          </Button>
          {canAdd && (
            <Button
              variant="outline"
              disabled={fixed.isPending}
              onClick={() =>
                void handle(
                  () => fixed.mutateAsync({ country: "TN", year }),
                  t("holidays.prefilled"),
                )
              }
            >
              {t("holidays.prefill")}
            </Button>
          )}
        </div>
      </div>
      <p className="text-sm text-muted-foreground">{t("holidays.help")}</p>

      {canAdd && (
        <form
          noValidate
          className="flex max-w-4xl flex-wrap items-end gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            void run(() =>
              save.mutateAsync({ country: "TN", day, name, site: site || null } as never),
            );
          }}
        >
          <Field id="holiday-day" label={t("holidays.day")} error={errors.day}>
            <Input
              id="holiday-day"
              type="date"
              value={day}
              onChange={(event) => setDay(event.target.value)}
            />
          </Field>
          <Field id="holiday-name" label={t("holidays.name")} error={errors.name}>
            <Input
              id="holiday-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </Field>
          <Field id="holiday-site" label={t("holidays.site")} error={errors.site}>
            <NativeSelect
              id="holiday-site"
              value={site}
              onChange={(event) => setSite(event.target.value)}
            >
              <NativeSelectOption value="">{t("holidays.wholeCountry")}</NativeSelectOption>
              {(me?.sites ?? []).map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {row.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Button type="submit" disabled={save.isPending || !day}>
            {t("holidays.add")}
          </Button>
          <FormError message={formError} />
        </form>
      )}

      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : holidays.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("holidays.empty")}</p>
      ) : (
        <div className="max-w-4xl rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{t("holidays.day")}</TableHead>
                <TableHead>{t("holidays.name")}</TableHead>
                <TableHead>{t("holidays.country")}</TableHead>
                <TableHead>{t("holidays.site")}</TableHead>
                <TableHead className="w-12" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {holidays.map((holiday) => (
                <TableRow key={holiday.id}>
                  <TableCell>{formatDay(holiday.day, i18n.language)}</TableCell>
                  <TableCell>{holiday.name}</TableCell>
                  <TableCell>{holiday.country}</TableCell>
                  <TableCell>{holiday.site_code ?? t("holidays.wholeCountry")}</TableCell>
                  <TableCell>
                    {canDelete && (
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={t("holidays.delete", { name: holiday.name })}
                        onClick={() =>
                          void handle(() => remove.mutateAsync(holiday.id), t("holidays.deleted"))
                        }
                      >
                        <Trash2 className="size-4" aria-hidden />
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  );
}
