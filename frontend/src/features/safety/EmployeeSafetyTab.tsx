import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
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
import { errorMessage } from "@/features/purchasing/messages";
import { useLookupOptions } from "@/features/work-orders/api";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { formatDay } from "@/lib/format";
import {
  useInductions,
  useIssuePpe,
  usePpeIssues,
  useRenewPpe,
  useReturnPpe,
  useSaveInduction,
} from "./api";

type Person = { id: string; site: string; full_name: string };

function Due({ days }: { days: number | null | undefined }) {
  const { t } = useTranslation();
  if (days == null) return null;
  if (days < 0) return <Badge variant="destructive">{t("safety.late", { count: -days })}</Badge>;
  if (days <= 30) return <Badge variant="outline">{t("safety.dueIn", { count: days })}</Badge>;
  return null;
}

/** Fiche personnel › « EPI et sécurité » (lot 23.1) : dotations EPI et accueils sécurité. Les
 * incidents où la personne est concernée s'ajoutent sous ces deux sections (lot 23.2). */
export function EmployeeSafetyTab({
  employee,
  children,
}: {
  employee: Person;
  children?: React.ReactNode;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: me } = useMe();
  const canPpe = hasPerm(me, "people.add_ppeissue", employee.site);
  const canChangePpe = hasPerm(me, "people.change_ppeissue", employee.site);
  const canInduct = hasPerm(me, "people.add_safetyinduction", employee.site);
  const { data: issues = [] } = usePpeIssues(employee.id);
  const { data: inductions = [] } = useInductions(employee.id);
  const renew = useRenewPpe();
  const giveBack = useReturnPpe();
  const [dialog, setDialog] = useState<"ppe" | "induction" | null>(null);

  async function run(action: () => Promise<unknown>, done: string) {
    try {
      await action();
      toast.success(done);
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <div className="grid gap-6">
      <section className="grid gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold">{t("safety.ppe")}</h2>
          {canPpe && (
            <Button size="sm" onClick={() => setDialog("ppe")}>
              {t("safety.issuePpe")}
            </Button>
          )}
        </div>
        {issues.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("safety.noPpe")}</p>
        ) : (
          <table className="w-full text-sm" aria-label={t("safety.ppe")}>
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="py-2 pr-3 font-medium">{t("safety.ppeType")}</th>
                <th className="py-2 pr-3 font-medium">{t("safety.size")}</th>
                <th className="py-2 pr-3 font-medium">{t("safety.issuedOn")}</th>
                <th className="py-2 pr-3 font-medium">{t("safety.renewalDue")}</th>
                <th className="py-2 font-medium">
                  <span className="sr-only">{t("safety.actions")}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {issues.map((issue) => (
                <tr
                  key={issue.id}
                  className={`border-b ${issue.is_open ? "" : "text-muted-foreground"}`}
                >
                  <td className="py-2 pr-3">
                    {issue.ppe_label}
                    {(issue.quantity ?? 1) > 1 ? ` × ${issue.quantity}` : ""}
                  </td>
                  <td className="py-2 pr-3">{issue.size || "—"}</td>
                  <td className="py-2 pr-3">
                    {issue.issued_on ? formatDay(issue.issued_on, language) : "—"}
                  </td>
                  <td className="py-2 pr-3">
                    <span className="flex flex-wrap items-center gap-2">
                      {issue.returned_on
                        ? t("safety.closedOn", { date: formatDay(issue.returned_on, language) })
                        : issue.renewal_due_on
                          ? formatDay(issue.renewal_due_on, language)
                          : "—"}
                      <Due days={issue.days_left} />
                    </span>
                  </td>
                  <td className="py-2 text-right">
                    {issue.is_open && canChangePpe && (
                      <span className="flex justify-end gap-1">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() =>
                            void run(() => renew.mutateAsync(issue.id), t("safety.renewed"))
                          }
                        >
                          {t("safety.renew")}
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() =>
                            void run(() => giveBack.mutateAsync(issue.id), t("safety.returned"))
                          }
                        >
                          {t("safety.giveBack")}
                        </Button>
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      <section className="grid gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold">{t("safety.inductions")}</h2>
          {canInduct && (
            <Button size="sm" onClick={() => setDialog("induction")}>
              {t("safety.recordInduction")}
            </Button>
          )}
        </div>
        {inductions.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("safety.noInduction")}</p>
        ) : (
          <table className="w-full text-sm" aria-label={t("safety.inductions")}>
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="py-2 pr-3 font-medium">{t("safety.site")}</th>
                <th className="py-2 pr-3 font-medium">{t("safety.completedOn")}</th>
                <th className="py-2 pr-3 font-medium">{t("safety.validUntil")}</th>
                <th className="py-2 font-medium">{t("safety.conductedBy")}</th>
              </tr>
            </thead>
            <tbody>
              {inductions.map((row) => (
                <tr key={row.id} className="border-b">
                  <td className="py-2 pr-3">{row.site_code}</td>
                  <td className="py-2 pr-3">
                    {row.completed_on ? formatDay(row.completed_on, language) : "—"}
                  </td>
                  <td className="py-2 pr-3">
                    <span className="flex flex-wrap items-center gap-2">
                      {row.valid_until ? formatDay(row.valid_until, language) : "—"}
                      <Due days={row.days_left} />
                    </span>
                  </td>
                  <td className="py-2">{row.conducted_by_name ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      {children}
      {dialog === "ppe" && <PpeDialog employee={employee} onClose={() => setDialog(null)} />}
      {dialog === "induction" && (
        <InductionDialog employee={employee} onClose={() => setDialog(null)} />
      )}
    </div>
  );
}

function PpeDialog({ employee, onClose }: { employee: Person; onClose: () => void }) {
  const { t } = useTranslation();
  const { data: types = [] } = useLookupOptions("ppe");
  const issue = useIssuePpe();
  const [ppeType, setPpeType] = useState("");
  const [size, setSize] = useState("");
  const [issuedOn, setIssuedOn] = useState("");
  const [renewal, setRenewal] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    if (!ppeType) {
      setError(t("validation.required"));
      return;
    }
    try {
      await issue.mutateAsync({
        employee: employee.id,
        ppe_type: ppeType,
        size,
        issued_on: issuedOn || null,
        renewal_due_on: renewal || null,
      });
      toast.success(t("safety.issued"));
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("safety.issuePpeTitle", { name: employee.full_name })}</DialogTitle>
        </DialogHeader>
        <Field id="ppe-type" label={t("safety.ppeType")}>
          <NativeSelect
            id="ppe-type"
            className="w-full"
            value={ppeType}
            onChange={(event) => setPpeType(event.target.value)}
          >
            <NativeSelectOption value="">—</NativeSelectOption>
            {types.map((type) => (
              <NativeSelectOption key={type.id} value={type.id}>
                {type.label_fr}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field id="ppe-size" label={t("safety.size")}>
          <Input id="ppe-size" value={size} onChange={(event) => setSize(event.target.value)} />
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field id="ppe-issued" label={t("safety.issuedOn")}>
            <Input
              id="ppe-issued"
              type="date"
              value={issuedOn}
              onChange={(event) => setIssuedOn(event.target.value)}
            />
          </Field>
          <Field id="ppe-renewal" label={t("safety.renewalDue")} hint={t("safety.renewalHint")}>
            <Input
              id="ppe-renewal"
              type="date"
              value={renewal}
              onChange={(event) => setRenewal(event.target.value)}
            />
          </Field>
        </div>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button disabled={issue.isPending} onClick={() => void submit()}>
            {t("safety.issuePpe")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function InductionDialog({ employee, onClose }: { employee: Person; onClose: () => void }) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const save = useSaveInduction();
  const [site, setSite] = useState(employee.site);
  const [completedOn, setCompletedOn] = useState(new Date().toISOString().slice(0, 10));
  const [validUntil, setValidUntil] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    try {
      await save.mutateAsync({
        employee: employee.id,
        site,
        completed_on: completedOn,
        valid_until: validUntil || null,
      });
      toast.success(t("safety.inductionSaved"));
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("safety.inductionTitle", { name: employee.full_name })}</DialogTitle>
        </DialogHeader>
        <Field id="induction-site" label={t("safety.site")}>
          <NativeSelect
            id="induction-site"
            className="w-full"
            value={site}
            onChange={(event) => setSite(event.target.value)}
          >
            {(me?.sites ?? []).map((option) => (
              <NativeSelectOption key={option.id} value={option.id}>
                {option.code} · {option.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field id="induction-done" label={t("safety.completedOn")}>
            <Input
              id="induction-done"
              type="date"
              value={completedOn}
              onChange={(event) => setCompletedOn(event.target.value)}
            />
          </Field>
          <Field id="induction-until" label={t("safety.validUntil")} hint={t("safety.renewalHint")}>
            <Input
              id="induction-until"
              type="date"
              value={validUntil}
              onChange={(event) => setValidUntil(event.target.value)}
            />
          </Field>
        </div>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button disabled={save.isPending} onClick={() => void submit()}>
            {t("common.save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
