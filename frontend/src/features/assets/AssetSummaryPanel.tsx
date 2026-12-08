import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { Card, CardContent } from "@/components/ui/card";
import { useAsset } from "./api";
import { AssetStatusBadge, CriticalityBadge } from "./labels";

/** Résumé d'une machine ou d'un composant choisi dans l'explorateur. */
export function AssetSummaryPanel({ assetId }: { assetId: string }) {
  const { t } = useTranslation();
  const { data: asset } = useAsset(assetId);
  if (!asset) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  return (
    <Card>
      <CardContent className="grid gap-3 pt-6">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-xl font-semibold">{`${asset.code} · ${asset.name}`}</h2>
          <AssetStatusBadge status={asset.status} reason={asset.status_reason} />
          <CriticalityBadge criticality={asset.criticality} />
        </div>
        <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-1 text-sm">
          <dt className="text-muted-foreground">{t("assets.nodeType")}</dt>
          <dd>{t(`assets.nodeTypes.${asset.node_type}`)}</dd>
          <dt className="text-muted-foreground">
            {asset.node_type === "MACHINE" ? t("assets.family") : t("assets.componentType")}
          </dt>
          <dd>{asset.asset_class_name ?? "—"}</dd>
          <dt className="text-muted-foreground">{t("assets.manufacturer")}</dt>
          <dd>{asset.manufacturer_name ?? "—"}</dd>
          {asset.machine && (
            <>
              <dt className="text-muted-foreground">{t("assets.machine")}</dt>
              <dd>{`${asset.machine.code} · ${asset.machine.name}`}</dd>
            </>
          )}
        </dl>
        <Link
          to="/assets/$assetId"
          params={{ assetId: asset.id }}
          className="text-sm font-medium underline-offset-4 hover:underline"
        >
          {t("assets.openSheet")}
        </Link>
      </CardContent>
    </Card>
  );
}
