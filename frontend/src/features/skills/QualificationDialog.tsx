import { useQuery } from "@tanstack/react-query";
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
import { api } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import { qualificationLevelEnumValues } from "@/lib/api/schema";
import { useSaveQualification, type MachineQualification } from "./api";

function useSiteMachines(site: string) {
  return useQuery({
    queryKey: ["assets", "machines", site],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/", {
        params: { query: { site, node_type: "MACHINE", page_size: 200 } as never },
      });
      if (error || !data) throw error ?? new Error("Machines indisponibles");
      return data.results;
    },
  });
}

/** Ajouter une machine sur laquelle la personne est formée ou autorisée. */
export function QualificationDialog({
  employee,
  onOpenChange,
}: {
  employee: { id: string; site: string; full_name: string };
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const { data: machines = [] } = useSiteMachines(employee.site);
  const save = useSaveQualification();
  const [asset, setAsset] = useState("");
  const [level, setLevel] = useState<string>("TRAINED");
  const [trainedOn, setTrainedOn] = useState(new Date().toISOString().slice(0, 10));
  const [validUntil, setValidUntil] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setError(null);
    try {
      await save.mutateAsync({
        employee: employee.id,
        asset,
        level: level as MachineQualification["level"],
        trained_on: trainedOn,
        valid_until: validUntil || null,
      });
      toast.success(t("skills.saved"));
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
          <DialogTitle>{t("skills.addMachineTitle", { name: employee.full_name })}</DialogTitle>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          <Field id="qualification-asset" label={t("skills.machine")}>
            <NativeSelect
              id="qualification-asset"
              className="w-full"
              value={asset}
              onChange={(event) => setAsset(event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {machines.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {`${row.code} · ${row.name}`}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field id="qualification-level" label={t("skills.qualificationLevel")}>
              <NativeSelect
                id="qualification-level"
                className="w-full"
                value={level}
                onChange={(event) => setLevel(event.target.value)}
              >
                {qualificationLevelEnumValues.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`skills.qualificationLevels.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="qualification-date" label={t("skills.trainedOn")}>
              <Input
                id="qualification-date"
                type="date"
                value={trainedOn}
                onChange={(event) => setTrainedOn(event.target.value)}
              />
            </Field>
            <Field id="qualification-until" label={t("skills.validUntilLabel")}>
              <Input
                id="qualification-until"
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
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={save.isPending || !asset}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
