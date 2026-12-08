import { Pencil, Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { isApiError } from "@/lib/api/errors";
import { hasPerm, usePermission } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import { useDeleteTeam, useTeams, type Team } from "./api";
import { TeamDialog } from "./TeamDialog";

/** Équipes par spécialité, sur le site courant (SPEC 9.2). */
export function TeamsPage() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const [site] = useCurrentSite();
  const { data: teams = [], isPending } = useTeams(site);
  const canAdd = usePermission("people.add_team");
  const remove = useDeleteTeam();
  const [editing, setEditing] = useState<Team | "new" | null>(null);
  const [deleting, setDeleting] = useState<Team | null>(null);

  async function handleDelete() {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success(t("teams.deleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("teams.title")}</h1>
        {canAdd && <Button onClick={() => setEditing("new")}>{t("teams.new")}</Button>}
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : teams.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("teams.empty")}</p>
      ) : (
        <div className="max-w-5xl rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{t("teams.code")}</TableHead>
                <TableHead>{t("teams.name")}</TableHead>
                <TableHead>{t("teams.site")}</TableHead>
                <TableHead>{t("teams.specialty")}</TableHead>
                <TableHead>{t("teams.leader")}</TableHead>
                <TableHead>{t("teams.members")}</TableHead>
                <TableHead className="w-24" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {teams.map((team) => (
                <TableRow key={team.id}>
                  <TableCell className="font-mono">{team.code}</TableCell>
                  <TableCell>{team.name}</TableCell>
                  <TableCell>{team.site_code}</TableCell>
                  <TableCell>{team.specialty_name ?? "—"}</TableCell>
                  <TableCell>{team.leader_name ?? "—"}</TableCell>
                  <TableCell>{team.member_count}</TableCell>
                  <TableCell className="flex gap-1">
                    {hasPerm(me, "people.change_team", team.site) && (
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={t("teams.edit", { name: team.name })}
                        onClick={() => setEditing(team)}
                      >
                        <Pencil className="size-4" aria-hidden />
                      </Button>
                    )}
                    {hasPerm(me, "people.delete_team", team.site) && (
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={t("teams.delete", { name: team.name })}
                        onClick={() => setDeleting(team)}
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
      {editing && (
        <TeamDialog
          team={editing === "new" ? undefined : editing}
          defaultSite={site}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t("teams.deleteTitle", { name: deleting?.name ?? "" })}
        description={t("teams.deleteDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </div>
  );
}
