import { Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { isApiError } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { formatDay } from "@/lib/format";
import {
  useDeleteQualification,
  useEmployeeSkills,
  useQualifications,
  useSkills,
  useTargets,
} from "./api";
import { LevelDialog } from "./LevelDialog";
import { QualificationDialog } from "./QualificationDialog";

type Person = { id: string; full_name: string; site: string; job_title?: string | null };

/** Fiche personnel › Compétences : niveaux comparés à la cible de la fonction, machines. */
export function EmployeeSkillsTab({ employee }: { employee: Person }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const { data: levels = [] } = useEmployeeSkills(employee.id);
  const { data: targets = [] } = useTargets(employee.job_title ?? null);
  const { data: skills = [] } = useSkills();
  const { data: qualifications = [] } = useQualifications(employee.id);
  const remove = useDeleteQualification();
  const [rating, setRating] = useState<{ skill?: string; level?: number | null } | null>(null);
  const [adding, setAdding] = useState(false);
  const canRate =
    hasPerm(me, "people.change_employeeskill", employee.site) ||
    hasPerm(me, "people.manage_team_skill");
  const canQualify =
    hasPerm(me, "people.add_machinequalification", employee.site) ||
    hasPerm(me, "people.manage_team_qualification");
  const bySkill = new Map(levels.map((row) => [row.skill, row]));
  const targetBySkill = new Map(targets.map((row) => [row.skill, row.target_level]));
  const shown = skills.filter((skill) => bySkill.has(skill.id) || targetBySkill.has(skill.id));

  async function handleDelete(id: string) {
    try {
      await remove.mutateAsync(id);
      toast.success(t("skills.saved"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <div className="grid gap-6">
      <section className="grid gap-2">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-lg font-medium">{t("skills.levelsTitle")}</h2>
          {canRate && (
            <Button variant="outline" onClick={() => setRating({})}>
              {t("skills.rate")}
            </Button>
          )}
        </div>
        {shown.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("skills.noLevel")}</p>
        ) : (
          <table aria-label={t("skills.levelsTitle")} className="w-full max-w-3xl text-sm">
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="p-2 font-normal">{t("skills.skill")}</th>
                <th className="p-2 font-normal">{t("skills.level")}</th>
                <th className="p-2 font-normal">{t("skills.target")}</th>
                <th className="p-2 font-normal" />
              </tr>
            </thead>
            <tbody>
              {shown.map((skill) => {
                const row = bySkill.get(skill.id);
                const target = targetBySkill.get(skill.id);
                const gap = target ? target - (row?.level ?? 0) : 0;
                return (
                  <tr key={skill.id} className="border-b last:border-0">
                    <td className="p-2">
                      {skill.name}
                      {skill.is_critical && <span className="text-amber-600"> ★</span>}
                    </td>
                    <td className="p-2">
                      {row ? `${row.level} — ${t(`skills.levels.${row.level}`)}` : "—"}
                      {row && (
                        <span className="block text-xs text-muted-foreground">
                          {formatDay(row.assessed_on, i18n.language)}
                          {row.assessed_by_name ? ` · ${row.assessed_by_name}` : ""}
                        </span>
                      )}
                    </td>
                    <td className="p-2">{target ?? "—"}</td>
                    <td className="p-2">
                      {gap > 0 && (
                        <Badge variant="destructive">{t("skills.gap", { count: gap })}</Badge>
                      )}
                      {canRate && (
                        <Button
                          variant="link"
                          size="sm"
                          onClick={() => setRating({ skill: skill.id, level: row?.level ?? null })}
                        >
                          {t("skills.rate")}
                        </Button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>

      <section className="grid gap-2">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-lg font-medium">{t("skills.machines")}</h2>
          {canQualify && (
            <Button variant="outline" onClick={() => setAdding(true)}>
              {t("skills.addMachine")}
            </Button>
          )}
        </div>
        {qualifications.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("skills.noMachine")}</p>
        ) : (
          <table aria-label={t("skills.machines")} className="w-full max-w-3xl text-sm">
            <tbody>
              {qualifications.map((row) => (
                <tr key={row.id} className="border-b last:border-0">
                  <td className="p-2 font-mono">{`${row.asset_code} · ${row.asset_name}`}</td>
                  <td className="p-2">{t(`skills.qualificationLevels.${row.level}`)}</td>
                  <td className="p-2">{formatDay(row.trained_on, i18n.language)}</td>
                  <td className="p-2">
                    {row.valid_until
                      ? t("skills.validUntil", { date: formatDay(row.valid_until, i18n.language) })
                      : ""}
                  </td>
                  <td className="p-2">
                    {canQualify && (
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={t("skills.removeMachine", { code: row.asset_code })}
                        onClick={() => void handleDelete(row.id)}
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

      {rating && (
        <LevelDialog
          employee={employee}
          skills={skills}
          initialSkill={rating.skill}
          initialLevel={rating.level}
          onOpenChange={(open) => !open && setRating(null)}
        />
      )}
      {adding && (
        <QualificationDialog
          employee={employee}
          onOpenChange={(open) => !open && setAdding(false)}
        />
      )}
    </div>
  );
}
