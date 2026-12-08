import { Link } from "@tanstack/react-router";
import { Pencil, Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { ExportMenu } from "@/components/ExportMenu";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { ItemCriticality } from "@/features/items/api";
import { ItemCriticalityBadge } from "@/features/items/labels";
import { isApiError } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import type { Asset } from "./api";
import { useDeleteBomLine, useSpareParts, type SparePart } from "./bom-api";
import { BomImportDialog } from "./BomImportDialog";
import { BomLineDialog } from "./BomLineDialog";

/** Pièces de rechange d'un nœud : sa nomenclature, celle de son arbre et les pièces de
 * remplacement de ses composants (SPEC 10.2). Le stock disponible arrive en phase 2A. */
export function SparePartsTab({ asset }: { asset: Asset }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const { data: parts = [], isPending } = useSpareParts(asset.id);
  const remove = useDeleteBomLine(asset.id);
  const frozen = asset.status === "DECOMMISSIONED";
  const canAdd = hasPerm(me, "assets.add_bomline", asset.site) && !frozen;
  const canChange = hasPerm(me, "assets.change_bomline", asset.site) && !frozen;
  const canDelete = hasPerm(me, "assets.delete_bomline", asset.site) && !frozen;
  const [onlyThis, setOnlyThis] = useState(false);
  const [editing, setEditing] = useState<SparePart | "new" | null>(null);
  const [deleting, setDeleting] = useState<SparePart | null>(null);
  const [importing, setImporting] = useState(false);
  const rows = onlyThis ? parts.filter((row) => row.asset === asset.id) : parts;
  const quantity = (value: string) =>
    new Intl.NumberFormat(i18n.resolvedLanguage ?? "fr", { maximumFractionDigits: 3 }).format(
      Number(value),
    );
  const own = (row: SparePart) => row.kind === "BOM" && row.asset === asset.id && row.id;

  async function handleDelete() {
    if (!deleting?.id) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success(t("bom.deleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <section className="grid gap-3" aria-labelledby="spare-parts">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="spare-parts" className="font-medium">
          {t("bom.title")}
        </h2>
        <div className="flex flex-wrap gap-2">
          <ExportMenu
            path={`/api/v1/assets/${asset.id}/spare-parts/export/`}
            name={`pieces-${asset.code}`}
          />
          {canAdd && (
            <Button variant="outline" onClick={() => setImporting(true)}>
              {t("bom.import.open")}
            </Button>
          )}
          {canAdd && <Button onClick={() => setEditing("new")}>{t("bom.add")}</Button>}
        </div>
      </div>
      {frozen && <p className="text-sm text-muted-foreground">{t("bom.frozen")}</p>}
      <div className="flex items-center gap-2">
        <Checkbox
          id="spare-parts-only-this"
          checked={onlyThis}
          onCheckedChange={(checked) => setOnlyThis(checked === true)}
        />
        <Label htmlFor="spare-parts-only-this">{t("bom.onlyThisNode")}</Label>
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("bom.empty")}</p>
      ) : (
        <div className="rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{t("bom.node")}</TableHead>
                <TableHead>{t("bom.item")}</TableHead>
                <TableHead>{t("bom.designation")}</TableHead>
                <TableHead>{t("bom.quantity")}</TableHead>
                <TableHead>{t("bom.position")}</TableHead>
                <TableHead>{t("bom.kind")}</TableHead>
                <TableHead>{t("items.criticality")}</TableHead>
                <TableHead title={t("bom.stockLater")}>{t("bom.stock")}</TableHead>
                {(canChange || canDelete) && <TableHead className="w-24" />}
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((row) => (
                <TableRow key={`${row.kind}-${row.id ?? row.asset}-${row.item}`}>
                  <TableCell className="font-mono">
                    {row.asset === asset.id ? (
                      row.asset_code
                    ) : (
                      <Link
                        to="/assets/$assetId"
                        params={{ assetId: row.asset }}
                        title={row.asset_name}
                        className="hover:underline"
                      >
                        {row.asset_code}
                      </Link>
                    )}
                  </TableCell>
                  <TableCell className="font-mono">
                    <Link
                      to="/items/$itemId"
                      params={{ itemId: row.item }}
                      className="hover:underline"
                    >
                      {row.item_code}
                    </Link>
                  </TableCell>
                  <TableCell>{row.item_name}</TableCell>
                  <TableCell>{`${quantity(row.installed_quantity)} ${row.stock_unit_code}`}</TableCell>
                  <TableCell className="font-mono">{row.position_ref}</TableCell>
                  <TableCell>{t(`bom.kinds.${row.kind}`)}</TableCell>
                  <TableCell>
                    <ItemCriticalityBadge criticality={row.criticality as ItemCriticality} />
                  </TableCell>
                  <TableCell className="text-muted-foreground">—</TableCell>
                  {(canChange || canDelete) && (
                    <TableCell className="flex gap-1">
                      {own(row) && canChange && (
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={t("bom.edit", { code: row.item_code })}
                          onClick={() => setEditing(row)}
                        >
                          <Pencil className="size-4" aria-hidden />
                        </Button>
                      )}
                      {own(row) && canDelete && (
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={t("bom.delete", { code: row.item_code })}
                          onClick={() => setDeleting(row)}
                        >
                          <Trash2 className="size-4" aria-hidden />
                        </Button>
                      )}
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      {editing && (
        <BomLineDialog
          assetId={asset.id}
          line={editing === "new" ? undefined : editing}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
      {importing && <BomImportDialog asset={asset} onOpenChange={setImporting} />}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t("bom.deleteTitle", { code: deleting?.item_code ?? "" })}
        description={t("bom.deleteDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </section>
  );
}
