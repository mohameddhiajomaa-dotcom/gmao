import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { AssetStatus } from "@/features/assets/api";
import { AssetStatusBadge } from "@/features/assets/labels";
import { cn } from "@/lib/utils";
import { useWhereUsed, type Item } from "./api";

/** « Où utilisé » (SPEC 10.2) : machines et composants qui utilisent l'article. */
export function WhereUsedTab({ item }: { item: Item }) {
  const { t, i18n } = useTranslation();
  const { data: rows = [], isPending } = useWhereUsed(item.id);
  const format = (value: number) =>
    new Intl.NumberFormat(i18n.resolvedLanguage ?? "fr", { maximumFractionDigits: 3 }).format(
      value,
    );
  const total = rows
    .filter((row) => row.status !== "DECOMMISSIONED")
    .reduce((sum, row) => sum + Number(row.installed_quantity), 0);

  if (isPending) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">{t("items.whereUsed.empty")}</p>;
  }
  return (
    <section className="grid gap-2" aria-labelledby="where-used">
      <h2 id="where-used" className="font-medium">
        {t("items.whereUsed.title")}
      </h2>
      <p className="text-sm">
        {t("items.whereUsed.total", { quantity: format(total), unit: item.stock_unit_code })}
      </p>
      <div className="rounded-md border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{t("items.whereUsed.site")}</TableHead>
              <TableHead>{t("items.whereUsed.machine")}</TableHead>
              <TableHead>{t("items.whereUsed.node")}</TableHead>
              <TableHead>{t("bom.kind")}</TableHead>
              <TableHead>{t("bom.quantity")}</TableHead>
              <TableHead>{t("bom.position")}</TableHead>
              <TableHead>{t("items.whereUsed.status")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((row) => (
              <TableRow
                key={`${row.kind}-${row.asset}-${row.position_ref}`}
                className={cn(row.status === "DECOMMISSIONED" && "text-muted-foreground")}
              >
                <TableCell>{row.site_code}</TableCell>
                <TableCell className="font-mono">
                  <Link
                    to="/assets/$assetId"
                    params={{ assetId: row.machine }}
                    className="hover:underline"
                  >
                    {row.machine_code}
                  </Link>
                </TableCell>
                <TableCell className="font-mono">
                  {row.asset === row.machine ? (
                    "—"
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
                <TableCell>{t(`bom.kinds.${row.kind}`)}</TableCell>
                <TableCell>{`${format(Number(row.installed_quantity))} ${item.stock_unit_code}`}</TableCell>
                <TableCell className="font-mono">{row.position_ref}</TableCell>
                <TableCell>
                  <AssetStatusBadge status={row.status as AssetStatus} />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </section>
  );
}
