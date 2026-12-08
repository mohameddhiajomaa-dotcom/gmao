import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useGenerateOnCall, useSiteStaff } from "./api";
import { useSubmit } from "./form";
import { FormError } from "./FormError";

/** Planning tournant : les personnes cochées, dans l'ordre où elles sont cochées. */
export function GenerateOnCallDialog({
  site,
  onOpenChange,
}: {
  site: string;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const { data: staff = [] } = useSiteStaff(site);
  const generate = useGenerateOnCall();
  const { errors, formError, run } = useSubmit(() => onOpenChange(false));
  const [order, setOrder] = useState<string[]>([]);
  const [start, setStart] = useState("");
  const [days, setDays] = useState("7");
  const [turns, setTurns] = useState("8");

  function toggle(id: string) {
    setOrder((current) =>
      current.includes(id) ? current.filter((value) => value !== id) : [...current, id],
    );
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{t("onCall.generate")}</DialogTitle>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void run(() =>
              generate.mutateAsync({
                site,
                employees: order,
                start,
                days: Number(days),
                turns: Number(turns),
              }),
            );
          }}
        >
          <fieldset className="grid gap-2">
            <legend className="text-sm font-medium">{t("onCall.people")}</legend>
            <p className="text-xs text-muted-foreground">{t("onCall.orderHelp")}</p>
            <ul className="grid max-h-56 gap-1 overflow-y-auto rounded-md border p-2">
              {staff.map((person) => {
                const rank = order.indexOf(person.id);
                return (
                  <li key={person.id}>
                    <label className="flex items-center gap-2 text-sm">
                      <Checkbox
                        checked={rank >= 0}
                        onCheckedChange={() => toggle(person.id)}
                        aria-label={`${person.full_name} (${person.employee_number})`}
                      />
                      <span className="w-6 text-right font-mono text-muted-foreground">
                        {rank >= 0 ? rank + 1 : ""}
                      </span>
                      {person.full_name}
                    </label>
                  </li>
                );
              })}
            </ul>
            {errors.employees && <p className="text-sm text-destructive">{errors.employees}</p>}
          </fieldset>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field id="on-call-start" label={t("onCall.start")} error={errors.start}>
              <Input
                id="on-call-start"
                type="date"
                value={start}
                onChange={(event) => setStart(event.target.value)}
              />
            </Field>
            <Field id="on-call-days" label={t("onCall.days")} error={errors.days}>
              <Input
                id="on-call-days"
                inputMode="numeric"
                value={days}
                onChange={(event) => setDays(event.target.value)}
              />
            </Field>
            <Field id="on-call-turns" label={t("onCall.turns")} error={errors.turns}>
              <Input
                id="on-call-turns"
                inputMode="numeric"
                value={turns}
                onChange={(event) => setTurns(event.target.value)}
              />
            </Field>
          </div>
          <p className="text-sm text-muted-foreground">{t("onCall.handoverHelp")}</p>
          <FormError message={formError ?? errors.starts_at ?? null} />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={generate.isPending || order.length === 0 || !start}>
              {t("onCall.generateSubmit")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
