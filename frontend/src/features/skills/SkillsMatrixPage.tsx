import { useState } from "react";
import { useTranslation } from "react-i18next";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useTrades } from "@/features/people-settings/api";
import { useTeams } from "@/features/teams/api";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import { cn } from "@/lib/utils";
import { LEVEL_CLASSES, useSingleHolders, useSkillMatrix } from "./api";
import { LevelDialog } from "./LevelDialog";

type Editing = {
  employee: { id: string; full_name: string };
  skill: { id: string; name: string };
  level: number | null;
};

/** Personnel › Compétences : matrice de polyvalence (SPEC 9.4, lot 14.1). */
export function SkillsMatrixPage() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const [site] = useCurrentSite();
  const [team, setTeam] = useState("");
  const [trade, setTrade] = useState("");
  const { data: teams = [] } = useTeams(site);
  const { data: trades = [] } = useTrades();
  const { data, isPending } = useSkillMatrix({ site, team, trade });
  const { data: risks = [] } = useSingleHolders(site);
  const [editing, setEditing] = useState<Editing | null>(null);
  const canRate =
    hasPerm(me, "people.change_employeeskill", site) || hasPerm(me, "people.manage_team_skill");

  return (
    <div className="grid gap-4">
      <h1 className="text-2xl font-semibold">{t("skills.title")}</h1>
      <div className="flex flex-wrap gap-3">
        <NativeSelect
          aria-label={t("skills.team")}
          value={team}
          onChange={(event) => setTeam(event.target.value)}
        >
          <NativeSelectOption value="">{t("skills.allTeams")}</NativeSelectOption>
          {teams.map((row) => (
            <NativeSelectOption key={row.id} value={row.id}>
              {row.name}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label={t("skills.trade")}
          value={trade}
          onChange={(event) => setTrade(event.target.value)}
        >
          <NativeSelectOption value="">{t("skills.allTrades")}</NativeSelectOption>
          {trades.map((row) => (
            <NativeSelectOption key={row.id} value={row.id}>
              {row.name}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </div>

      {risks.length > 0 && (
        <section
          aria-label={t("skills.risks")}
          className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-800 dark:bg-amber-950"
        >
          <p className="font-medium">{t("skills.risks")}</p>
          <ul className="mt-1 grid gap-1">
            {risks.map((row) => (
              <li key={row.skill.id}>
                {row.skill.name} ·{" "}
                {row.holders.length === 0
                  ? t("skills.noHolder")
                  : t("skills.onlyHolder", { name: row.holders[0].full_name })}
              </li>
            ))}
          </ul>
        </section>
      )}

      {isPending || !data ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : data.rows.length === 0 || data.skills.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("skills.empty")}</p>
      ) : (
        <div className="overflow-x-auto rounded-md border">
          <table aria-label={t("skills.matrix")} className="w-full border-collapse text-sm">
            <thead>
              <tr>
                <th className="sticky left-0 bg-background p-2 text-left font-medium">
                  {t("skills.person")}
                </th>
                {data.skills.map((skill) => (
                  <th
                    key={skill.id}
                    title={skill.name}
                    className="min-w-14 p-2 text-center font-medium"
                  >
                    {skill.code}
                    {skill.is_critical && (
                      <span className="text-amber-600" title={t("skills.critical")}>
                        {" "}
                        ★
                      </span>
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.rows.map((row) => (
                <tr key={row.employee.id} className="border-t">
                  <td className="sticky left-0 bg-background p-2 whitespace-nowrap">
                    {row.employee.full_name}
                    <span className="block text-xs text-muted-foreground">
                      {row.employee.team_name}
                    </span>
                  </td>
                  {row.cells.map((cell, index) => {
                    const skill = data.skills[index];
                    const gap = cell.target !== null && (cell.level ?? 0) < cell.target;
                    const content = (
                      <>
                        <span>{cell.level ?? "·"}</span>
                        {cell.target !== null && (
                          <span className="ml-1 text-xs opacity-70">/{cell.target}</span>
                        )}
                      </>
                    );
                    const label = t("skills.cellLabel", {
                      name: row.employee.full_name,
                      skill: skill.name,
                      level: cell.level ?? "—",
                      target: cell.target ?? "—",
                    });
                    return (
                      <td
                        key={cell.skill}
                        className={cn(
                          "p-1 text-center",
                          cell.level ? LEVEL_CLASSES[cell.level] : "",
                          gap && "underline decoration-red-600 decoration-2",
                        )}
                      >
                        {canRate ? (
                          <button
                            type="button"
                            aria-label={label}
                            className="w-full"
                            onClick={() =>
                              setEditing({
                                employee: row.employee,
                                skill: { id: skill.id, name: skill.name },
                                level: cell.level,
                              })
                            }
                          >
                            {content}
                          </button>
                        ) : (
                          content
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-xs text-muted-foreground">{t("skills.legend")}</p>
      {editing && (
        <LevelDialog
          employee={editing.employee}
          skills={[editing.skill]}
          initialSkill={editing.skill.id}
          initialLevel={editing.level}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
    </div>
  );
}
