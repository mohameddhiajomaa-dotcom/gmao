import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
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
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useJobTitles, useTrades } from "@/features/people-settings/api";
import { isApiError } from "@/lib/api/errors";
import { skillLevelEnumValues } from "@/lib/api/schema";
import { usePermission } from "@/lib/auth/permissions";
import { useSaveSkill, useSaveTarget, useSkills, useTargets, type Skill } from "./api";

function SkillDialog({
  skill,
  onOpenChange,
}: {
  skill?: Skill;
  onOpenChange: (o: boolean) => void;
}) {
  const { t } = useTranslation();
  const { data: trades = [] } = useTrades();
  const save = useSaveSkill();
  const [code, setCode] = useState(skill?.code ?? "");
  const [name, setName] = useState(skill?.name ?? "");
  const [trade, setTrade] = useState(skill?.trade ?? "");
  const [critical, setCritical] = useState(skill?.is_critical ?? false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    try {
      await save.mutateAsync({
        id: skill?.id,
        body: { code, name, trade: trade || null, is_critical: critical },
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
          <DialogTitle>{skill ? t("skills.editSkill") : t("skills.newSkill")}</DialogTitle>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="skill-code" label={t("skills.code")}>
              <Input id="skill-code" value={code} onChange={(e) => setCode(e.target.value)} />
            </Field>
            <Field id="skill-name" label={t("skills.name")}>
              <Input id="skill-name" value={name} onChange={(e) => setName(e.target.value)} />
            </Field>
          </div>
          <Field id="skill-trade" label={t("skills.trade")}>
            <NativeSelect
              id="skill-trade"
              className="w-full"
              value={trade}
              onChange={(e) => setTrade(e.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {trades.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {row.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <label className="flex items-center gap-2 text-sm">
            <Checkbox checked={critical} onCheckedChange={(value) => setCritical(value === true)} />
            {t("skills.criticalHelp")}
          </label>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={save.isPending}>
              {skill ? t("common.save") : t("common.create")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Paramètres du personnel › Compétences : référentiel et niveaux cibles par fonction. */
export function SkillsReferenceTab() {
  const { t } = useTranslation();
  const { data: skills = [] } = useSkills();
  const { data: titles = [] } = useJobTitles();
  const [jobTitle, setJobTitle] = useState("");
  const { data: targets = [] } = useTargets(jobTitle || null);
  const saveTarget = useSaveTarget();
  const canEdit = usePermission("people.change_skill");
  const canTarget = usePermission("people.change_targetskilllevel");
  const [editing, setEditing] = useState<Skill | "new" | null>(null);
  const targetBySkill = new Map(targets.map((row) => [row.skill, row]));

  async function changeTarget(skill: string, value: string) {
    try {
      await saveTarget.mutateAsync({
        id: targetBySkill.get(skill)?.id,
        jobTitle,
        skill,
        level: value ? Number(value) : null,
      });
      toast.success(t("skills.saved"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">{t("skills.referenceHelp")}</p>
        {canEdit && <Button onClick={() => setEditing("new")}>{t("skills.newSkill")}</Button>}
      </div>
      <div className="flex items-center gap-2">
        <span className="text-sm">{t("skills.targetsFor")}</span>
        <NativeSelect
          aria-label={t("skills.jobTitle")}
          value={jobTitle}
          onChange={(event) => setJobTitle(event.target.value)}
        >
          <NativeSelectOption value="">—</NativeSelectOption>
          {titles.map((row) => (
            <NativeSelectOption key={row.id} value={row.id}>
              {row.name}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </div>
      <table aria-label={t("skills.reference")} className="w-full max-w-4xl text-sm">
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            <th className="p-2 font-normal">{t("skills.code")}</th>
            <th className="p-2 font-normal">{t("skills.name")}</th>
            <th className="p-2 font-normal">{t("skills.trade")}</th>
            <th className="p-2 font-normal">{t("skills.critical")}</th>
            {jobTitle && <th className="p-2 font-normal">{t("skills.target")}</th>}
            <th />
          </tr>
        </thead>
        <tbody>
          {skills.map((skill) => (
            <tr key={skill.id} className="border-b last:border-0">
              <td className="p-2 font-mono">{skill.code}</td>
              <td className="p-2">{skill.name}</td>
              <td className="p-2">{skill.trade_code ?? "—"}</td>
              <td className="p-2">{skill.is_critical ? "★" : ""}</td>
              {jobTitle && (
                <td className="p-2">
                  <NativeSelect
                    aria-label={t("skills.targetOf", { skill: skill.name })}
                    value={String(targetBySkill.get(skill.id)?.target_level ?? "")}
                    disabled={!canTarget}
                    onChange={(event) => void changeTarget(skill.id, event.target.value)}
                  >
                    <NativeSelectOption value="">—</NativeSelectOption>
                    {skillLevelEnumValues.map((value) => (
                      <NativeSelectOption key={value} value={String(value)}>
                        {value}
                      </NativeSelectOption>
                    ))}
                  </NativeSelect>
                </td>
              )}
              <td className="p-2">
                {canEdit && (
                  <Button variant="link" size="sm" onClick={() => setEditing(skill)}>
                    {t("common.edit")}
                  </Button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {editing && (
        <SkillDialog
          skill={editing === "new" ? undefined : editing}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
    </div>
  );
}
