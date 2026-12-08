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
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { isApiError } from "@/lib/api/errors";
import { skillLevelEnumValues } from "@/lib/api/schema";
import { useSetLevel } from "./api";

/** Évaluer une personne sur une compétence (1 à 4, ou « Non évalué »). */
export function LevelDialog({
  employee,
  skills,
  initialSkill,
  initialLevel,
  onOpenChange,
}: {
  employee: { id: string; full_name: string };
  skills: { id: string; name: string }[];
  initialSkill?: string;
  initialLevel?: number | null;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const save = useSetLevel();
  const [skill, setSkill] = useState(initialSkill ?? skills[0]?.id ?? "");
  const [level, setLevel] = useState(initialLevel ? String(initialLevel) : "");

  async function submit() {
    try {
      await save.mutateAsync({ employee: employee.id, skill, level: level ? Number(level) : null });
      toast.success(t("skills.saved"));
      onOpenChange(false);
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("skills.rateTitle", { name: employee.full_name })}</DialogTitle>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          {!initialSkill && (
            <Field id="level-skill" label={t("skills.skill")}>
              <NativeSelect
                id="level-skill"
                className="w-full"
                value={skill}
                onChange={(event) => setSkill(event.target.value)}
              >
                {skills.map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {row.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
          )}
          <Field id="level-value" label={t("skills.level")}>
            <NativeSelect
              id="level-value"
              className="w-full"
              value={level}
              onChange={(event) => setLevel(event.target.value)}
            >
              <NativeSelectOption value="">{t("skills.notRated")}</NativeSelectOption>
              {skillLevelEnumValues.map((value) => (
                <NativeSelectOption key={value} value={String(value)}>
                  {`${value} — ${t(`skills.levels.${value}`)}`}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={save.isPending || !skill}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
