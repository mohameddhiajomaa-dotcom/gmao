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
import { useCompanyMachines, type AssetStatus } from "@/features/assets/api";
import { AssetStatusBadge } from "@/features/assets/labels";

// Ordre d'affichage des rôles d'un tiers sur une machine.
const ROLE_ORDER = [
  "MANUFACTURER",
  "INTEGRATOR",
  "AFTER_SALES",
  "MAINTENANCE_CONTRACT",
  "AUTHORIZED_PROVIDER",
];

/** Machines et composants liés au tiers (constructeur, intégrateur, SAV, prestataire…). */
export function MachinesTab({ companyId }: { companyId: string }) {
  const { t } = useTranslation();
  const { data: rows = [], isPending } = useCompanyMachines(companyId);
  if (isPending) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  if (rows.length === 0)
    return <p className="text-sm text-muted-foreground">{t("companies.noMachines")}</p>;
  return (
    <div className="rounded-md border">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>{t("assets.code")}</TableHead>
            <TableHead>{t("assets.name")}</TableHead>
            <TableHead>{t("assets.nodeType")}</TableHead>
            <TableHead>{t("assets.site")}</TableHead>
            <TableHead>{t("assets.status")}</TableHead>
            <TableHead>{t("companies.machineRoles")}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => (
            <TableRow key={row.id}>
              <TableCell>
                <Link
                  to="/assets/$assetId"
                  params={{ assetId: row.id }}
                  className="font-mono underline-offset-4 hover:underline"
                >
                  {row.code}
                </Link>
              </TableCell>
              <TableCell>{row.name}</TableCell>
              <TableCell>{t(`assets.nodeTypes.${row.node_type}`)}</TableCell>
              <TableCell>{row.site_code}</TableCell>
              <TableCell>
                <AssetStatusBadge status={row.status as AssetStatus} />
              </TableCell>
              <TableCell>
                {[...row.roles]
                  .sort((a, b) => ROLE_ORDER.indexOf(a) - ROLE_ORDER.indexOf(b))
                  .map((role) => t(`companies.machineRoleLabels.${role}`))
                  .join(", ")}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
