import { Paperclip, Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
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
import { DocumentsPanel } from "@/features/attachments/DocumentsPanel";
import { isApiError } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { formatDay } from "@/lib/format";
import {
  useCertificationTypes,
  useDeleteCertification,
  useEmployeeCertifications,
  useMedicalFitness,
  useSaveCertification,
  useSetMedicalFitness,
} from "./api";
import { DueBadge } from "./CertificationsPage";

type Person = { id: string; full_name: string; site: string };

function CertificationDialog({
  employee,
  onOpenChange,
}: {
  employee: Person;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const { data: types = [] } = useCertificationTypes();
  const save = useSaveCertification();
  const [type, setType] = useState("");
  const [obtained, setObtained] = useState("");
  const [expires, setExpires] = useState("");
  const [number, setNumber] = useState("");
  const [body, setBody] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setError(null);
    try {
      await save.mutateAsync({
        employee: employee.id,
        certification_type: type,
        obtained_on: obtained,
        expires_on: expires || null,
        number,
        issuing_body: body,
      });
      toast.success(t("certifications.saved"));
      onOpenChange(false);
    } catch (caught) {
      if (isApiError(caught)) {
        const first = Object.values(caught.errors ?? {})[0];
        setError(Array.isArray(first) ? String(first[0]) : caught.detail);
      } else {
        setError(t("common.unexpectedError"));
      }
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("certifications.addTitle", { name: employee.full_name })}</DialogTitle>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          <Field id="cert-type" label={t("certifications.type")}>
            <NativeSelect
              id="cert-type"
              className="w-full"
              value={type}
              onChange={(event) => setType(event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {types.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {`${row.code} — ${row.name}`}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="cert-obtained" label={t("certifications.obtainedOn")}>
              <Input
                id="cert-obtained"
                type="date"
                value={obtained}
                onChange={(event) => setObtained(event.target.value)}
              />
            </Field>
            <Field
              id="cert-expires"
              label={t("certifications.expiresOn")}
              hint={t("certifications.expiresHint")}
            >
              <Input
                id="cert-expires"
                type="date"
                value={expires}
                onChange={(event) => setExpires(event.target.value)}
              />
            </Field>
            <Field id="cert-number" label={t("certifications.number")}>
              <Input
                id="cert-number"
                value={number}
                onChange={(event) => setNumber(event.target.value)}
              />
            </Field>
            <Field id="cert-body" label={t("certifications.issuingBody")}>
              <Input
                id="cert-body"
                value={body}
                onChange={(event) => setBody(event.target.value)}
              />
            </Field>
          </div>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={save.isPending || !type || !obtained}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Aptitude médicale : statut et validité seulement ; affichée à la demande (accès journalisé). */
function MedicalFitnessSection({ employee }: { employee: Person }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [shown, setShown] = useState(false);
  const { data } = useMedicalFitness(employee.id, shown);
  const save = useSetMedicalFitness(employee.id);
  const canEdit = hasPerm(me, "people.change_medicalfitness", employee.site);
  if (!hasPerm(me, "people.view_medicalfitness", employee.site)) return null;
  return (
    <section className="grid gap-2" aria-label={t("certifications.fitness")}>
      <h2 className="text-lg font-medium">{t("certifications.fitness")}</h2>
      <p className="text-xs text-muted-foreground">{t("certifications.fitnessHelp")}</p>
      {!shown ? (
        <div>
          <Button variant="outline" onClick={() => setShown(true)}>
            {t("certifications.show")}
          </Button>
        </div>
      ) : data ? (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          {canEdit ? (
            <>
              <NativeSelect
                aria-label={t("certifications.fitnessStatus")}
                value={data.status ?? ""}
                onChange={(event) =>
                  void save
                    .mutateAsync({
                      status: (event.target.value || null) as never,
                      valid_until: data.valid_until,
                    })
                    .then(() => toast.success(t("certifications.saved")))
                }
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {(["FIT", "FIT_WITH_RESTRICTIONS", "UNFIT"] as const).map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`certifications.fitnessStatuses.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
              <Input
                type="date"
                aria-label={t("certifications.validUntil")}
                className="w-40"
                value={data.valid_until ?? ""}
                onChange={(event) =>
                  void save
                    .mutateAsync({ status: data.status, valid_until: event.target.value || null })
                    .then(() => toast.success(t("certifications.saved")))
                }
              />
            </>
          ) : (
            <span>
              {data.status ? t(`certifications.fitnessStatuses.${data.status}`) : "—"}
              {data.valid_until ? ` · ${formatDay(data.valid_until, i18n.language)}` : ""}
            </span>
          )}
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      )}
    </section>
  );
}

/** Fiche personnel › Habilitations (SPEC 9.5). */
export function EmployeeCertificationsTab({ employee }: { employee: Person }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const { data: rows = [] } = useEmployeeCertifications(employee.id);
  const remove = useDeleteCertification();
  const [adding, setAdding] = useState(false);
  const [proofOf, setProofOf] = useState<string | null>(null);
  const canAdd = hasPerm(me, "people.add_certification", employee.site);
  const canDelete = hasPerm(me, "people.delete_certification", employee.site);

  return (
    <div className="grid gap-6">
      <section className="grid gap-2">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-lg font-medium">{t("certifications.list")}</h2>
          {canAdd && (
            <Button variant="outline" onClick={() => setAdding(true)}>
              {t("certifications.add")}
            </Button>
          )}
        </div>
        {rows.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("certifications.none")}</p>
        ) : (
          <table aria-label={t("certifications.list")} className="w-full max-w-4xl text-sm">
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="p-2 font-normal">{t("certifications.type")}</th>
                <th className="p-2 font-normal">{t("certifications.obtainedOn")}</th>
                <th className="p-2 font-normal">{t("certifications.expiresOn")}</th>
                <th className="p-2 font-normal">{t("certifications.issuingBody")}</th>
                <th className="p-2 font-normal" />
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id} className="border-b align-top last:border-0">
                  <td className="p-2">
                    <span className="font-medium">{row.type_code}</span>
                    <span className="block text-xs text-muted-foreground">{row.type_name}</span>
                    {proofOf === row.id && (
                      <div className="mt-2">
                        <DocumentsPanel
                          target={`people.certification:${row.id}`}
                          canEdit={canAdd}
                        />
                      </div>
                    )}
                  </td>
                  <td className="p-2">{formatDay(row.obtained_on, i18n.language)}</td>
                  <td className="p-2">
                    {row.expires_on ? formatDay(row.expires_on, i18n.language) : "—"}
                    {row.days_left !== null && row.days_left <= 60 && (
                      <span className="ml-2">
                        <DueBadge days={row.days_left} />
                      </span>
                    )}
                  </td>
                  <td className="p-2">{row.issuing_body || "—"}</td>
                  <td className="flex gap-1 p-2">
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={t("certifications.proofOf", { code: row.type_code })}
                      onClick={() => setProofOf(proofOf === row.id ? null : row.id)}
                    >
                      <Paperclip className="size-4" aria-hidden />
                    </Button>
                    {canDelete && (
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={t("certifications.deleteOf", { code: row.type_code })}
                        onClick={() =>
                          void remove
                            .mutateAsync(row.id)
                            .then(() => toast.success(t("certifications.deleted")))
                            .catch((error) =>
                              toast.error(
                                isApiError(error) ? error.detail : t("common.unexpectedError"),
                              ),
                            )
                        }
                      >
                        <Trash2 className="size-4" aria-hidden />
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      <MedicalFitnessSection employee={employee} />
      {adding && (
        <CertificationDialog
          employee={employee}
          onOpenChange={(open) => !open && setAdding(false)}
        />
      )}
    </div>
  );
}
