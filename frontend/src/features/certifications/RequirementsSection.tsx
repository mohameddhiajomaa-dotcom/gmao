import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useSkills } from "@/features/skills/api";
import { isApiError } from "@/lib/api/errors";
import { skillLevelEnumValues } from "@/lib/api/schema";
import {
  useCertificationTypes,
  useRequirements,
  useSaveRequirements,
  type Requirements,
} from "./api";

/** Exigences de l'intervention (règle 13) : habilitations, compétences, formation machine. */
export function RequirementsSection({
  workOrderId,
  canEdit,
}: {
  workOrderId: string;
  canEdit: boolean;
}) {
  const { data: requirements } = useRequirements(workOrderId);
  if (!requirements) return null;
  return <RequirementsForm workOrderId={workOrderId} canEdit={canEdit} initial={requirements} />;
}

function RequirementsForm({
  workOrderId,
  canEdit,
  initial,
}: {
  workOrderId: string;
  canEdit: boolean;
  initial: Requirements;
}) {
  const { t } = useTranslation();
  const { data: types = [] } = useCertificationTypes();
  const { data: skills = [] } = useSkills();
  const save = useSaveRequirements(workOrderId);
  const [chosen, setChosen] = useState<string[]>(initial.certification_types);
  const [levels, setLevels] = useState<Record<string, string>>(() =>
    Object.fromEntries(initial.skills.map((row) => [row.skill, String(row.min_level)])),
  );
  const [machine, setMachine] = useState(initial.machine_qualification);

  async function submit() {
    try {
      await save.mutateAsync({
        certification_types: chosen,
        skills: Object.entries(levels)
          .filter(([, level]) => level)
          .map(([skill, level]) => ({ skill, min_level: Number(level) })) as never,
        machine_qualification: machine,
      });
      toast.success(t("certifications.requirementsSaved"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <section aria-label={t("certifications.requirements")} className="grid gap-3">
      <h3 className="font-medium">{t("certifications.requirements")}</h3>
      <fieldset className="grid gap-1" disabled={!canEdit}>
        <legend className="text-sm text-muted-foreground">
          {t("certifications.requiredTypes")}
        </legend>
        <div className="flex flex-wrap gap-3">
          {types.map((type) => (
            <label key={type.id} className="flex items-center gap-2 text-sm">
              <Checkbox
                checked={chosen.includes(type.id)}
                aria-label={`${type.code} — ${type.name}`}
                onCheckedChange={(value) =>
                  setChosen((current) =>
                    value === true ? [...current, type.id] : current.filter((id) => id !== type.id),
                  )
                }
              />
              {type.code}
            </label>
          ))}
        </div>
      </fieldset>
      {skills.length > 0 && (
        <fieldset className="grid gap-1" disabled={!canEdit}>
          <legend className="text-sm text-muted-foreground">
            {t("certifications.requiredSkills")}
          </legend>
          <div className="flex flex-wrap gap-3">
            {skills.map((skill) => (
              <label key={skill.id} className="flex items-center gap-2 text-sm">
                {skill.name}
                <NativeSelect
                  aria-label={t("certifications.minLevelOf", { skill: skill.name })}
                  value={levels[skill.id] ?? ""}
                  onChange={(event) =>
                    setLevels((current) => ({ ...current, [skill.id]: event.target.value }))
                  }
                >
                  <NativeSelectOption value="">—</NativeSelectOption>
                  {skillLevelEnumValues.map((value) => (
                    <NativeSelectOption key={value} value={String(value)}>
                      {`≥ ${value}`}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </label>
            ))}
          </div>
        </fieldset>
      )}
      <label className="flex items-center gap-2 text-sm">
        <Checkbox
          checked={machine}
          disabled={!canEdit}
          aria-label={t("certifications.machineRequired")}
          onCheckedChange={(value) => setMachine(value === true)}
        />
        {t("certifications.machineRequired")}
      </label>
      {canEdit && (
        <div>
          <Button variant="outline" onClick={() => void submit()} disabled={save.isPending}>
            {t("certifications.saveRequirements")}
          </Button>
        </div>
      )}
    </section>
  );
}
