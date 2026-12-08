import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { DataTable } from "@/components/data-table/DataTable";
import { ExportMenu } from "@/components/ExportMenu";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { isApiError } from "@/lib/api/errors";
import { useOrgPermission, usePermission } from "@/lib/auth/permissions";
import { countryName, governorateName } from "@/lib/geo";
import { useDeleteSite, useSites, type Site } from "./api";
import { useDebouncedValue } from "@/lib/use-debounced";
import { SiteFormDialog } from "./SiteFormDialog";

export function SitesPage() {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [dialog, setDialog] = useState<{ open: boolean; site?: Site }>({ open: false });
  const [toDelete, setToDelete] = useState<Site | null>(null);
  const debouncedSearch = useDebouncedValue(search);
  const { data, isPending } = useSites({ page, search: debouncedSearch });
  const deleteSite = useDeleteSite();
  // Créer un site exige un rôle valable sur tous les sites (règle de l'API).
  const canCreate = useOrgPermission("core.add_site");
  const canEdit = usePermission("core.change_site");
  const canDelete = usePermission("core.delete_site");

  async function handleDelete(site: Site) {
    try {
      await deleteSite.mutateAsync(site.id);
      toast.success(t("sites.deleted"));
      // Dernière ligne de la dernière page supprimée : page précédente (audit, défaut 4).
      if (page > 1 && data?.results.length === 1) setPage(page - 1);
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  const columns: ColumnDef<Site>[] = [
    {
      accessorKey: "code",
      header: t("sites.code"),
      cell: (info) => <span className="font-mono">{info.getValue<string>()}</span>,
    },
    { accessorKey: "name", header: t("sites.name") },
    {
      accessorKey: "site_type",
      header: t("sites.type"),
      cell: (info) => t(`sites.siteTypes.${info.getValue<string>()}`),
    },
    {
      accessorKey: "country",
      header: t("sites.country"),
      cell: (info) => countryName(info.getValue<string>(), language),
    },
    {
      accessorKey: "governorate",
      header: t("sites.governorate"),
      cell: (info) => {
        const code = info.getValue<string>();
        return code ? governorateName(code) : "—";
      },
    },
    {
      accessorKey: "is_active",
      header: t("sites.active"),
      cell: (info) => (
        <Badge variant={info.getValue<boolean>() ? "default" : "secondary"}>
          {info.getValue<boolean>() ? t("common.yes") : t("common.no")}
        </Badge>
      ),
    },
    {
      id: "actions",
      header: "",
      cell: ({ row }) => (
        <div className="flex justify-end gap-2">
          {canEdit && (
            <Button
              size="sm"
              variant="outline"
              onClick={() => setDialog({ open: true, site: row.original })}
            >
              {t("common.edit")}
            </Button>
          )}
          {canDelete && (
            <Button size="sm" variant="ghost" onClick={() => setToDelete(row.original)}>
              {t("common.delete")}
            </Button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="grid gap-4">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("sites.title")}</h1>
        <div className="flex gap-2">
          <ExportMenu
            path="/api/v1/sites/export/"
            name="sites"
            params={{ search: debouncedSearch }}
          />
          {canCreate && <Button onClick={() => setDialog({ open: true })}>{t("sites.new")}</Button>}
        </div>
      </div>
      <Input
        type="search"
        aria-label={t("common.search")}
        placeholder={`${t("common.search")}…`}
        value={search}
        onChange={(event) => {
          setSearch(event.target.value);
          setPage(1);
        }}
        className="max-w-sm"
      />
      <DataTable
        columns={columns}
        data={data?.results}
        isPending={isPending}
        emptyLabel={t("sites.empty")}
        pagination={{
          page,
          count: data?.count ?? 0,
          hasNext: Boolean(data?.next),
          hasPrevious: Boolean(data?.previous),
          onPageChange: setPage,
        }}
      />
      <SiteFormDialog
        open={dialog.open}
        site={dialog.site}
        onOpenChange={(open) => setDialog((current) => ({ ...current, open }))}
      />
      <ConfirmDialog
        open={toDelete !== null}
        onOpenChange={(open) => !open && setToDelete(null)}
        title={t("sites.deleteTitle", { code: toDelete?.code ?? "" })}
        description={t("sites.deleteDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={() => (toDelete ? handleDelete(toDelete) : undefined)}
      />
    </div>
  );
}
