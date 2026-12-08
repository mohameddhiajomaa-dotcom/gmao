import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { TargetPhoto } from "@/features/assets/media";
import { CommentsPanel } from "@/features/attachments/CommentsPanel";
import { DocumentsPanel } from "@/features/attachments/DocumentsPanel";
import { HistoryList } from "@/features/audit/HistoryList";
import { ItemPurchaseHistoryTab } from "@/features/purchasing/ItemPurchaseHistoryTab";
import { SupplierItemsTab } from "@/features/purchasing/SupplierItemsTab";
import { useOrgPermission, usePermission } from "@/lib/auth/permissions";
import { useItem, type Item } from "./api";
import { EquivalencesTab } from "./EquivalencesTab";
import { ItemAttributesForm, ItemGeneralForm } from "./ItemSheetForms";
import { ItemCriticalityBadge, ItemFlags } from "./labels";
import { ReferencesTab } from "./ReferencesTab";
import { ReviewBanner } from "./ReviewBanner";
import { MovementsTab } from "./MovementsTab";
import { StockTab } from "./StockTab";
import { ItemPolicySection } from "@/features/stock/ItemPolicySection";
import { ReplenishmentTab } from "@/features/stock/ReplenishmentTab";
import { SerialUnitsTab } from "@/features/serials/SerialUnitsTab";
import { WhereUsedTab } from "./WhereUsedTab";

/** Fiche article : classification, caractéristiques, références et équivalences. */
export function ItemPage({ itemId, initialTab }: { itemId: string; initialTab?: string }) {
  const { t } = useTranslation();
  const { data: item } = useItem(itemId);
  if (!item) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  return <ItemSheet item={item} initialTab={initialTab} />;
}

function ItemSheet({ item, initialTab }: { item: Item; initialTab?: string }) {
  const { t } = useTranslation();
  const canEdit = useOrgPermission("inventory.change_item");
  const canSeeStock = usePermission("inventory.view_itemstock");
  const canSeeMovements = usePermission("inventory.view_stockmovement");
  const canSeePurchasing = usePermission("purchasing.view_supplieritem");
  const canSeeOrders = usePermission("purchasing.view_purchaseorder");
  const canSeeUnits = usePermission("inventory.view_serialunit");
  // Lot 20.1 : onglet des unités pour un article sérialisé, ou réparable (passage au suivi).
  const showUnits = canSeeUnits && (item.tracking === "SERIAL" || Boolean(item.is_repairable));
  const [tab, setTab] = useState(initialTab ?? "general");
  const target = `inventory.item:${item.id}`;
  return (
    <div className="grid gap-4">
      <Link to="/items" className="text-sm text-muted-foreground hover:underline">
        ‹ {t("items.title")}
      </Link>
      <div className="flex gap-4">
        <TargetPhoto target={target} alt={item.name ?? item.code ?? ""} />
        <div className="grid gap-1">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold">
              <span className="font-mono">{item.code}</span> · {item.name}
            </h1>
            <ItemCriticalityBadge criticality={item.criticality ?? "STANDARD"} />
            <ItemFlags item={item} />
          </div>
          <p className="text-sm text-muted-foreground">
            {`${item.family_name} › ${item.category_name}`} · {item.category_full_code}
          </p>
        </div>
      </div>
      <ReviewBanner item={item} />
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="flex-wrap">
          <TabsTrigger value="general">{t("items.tabs.general")}</TabsTrigger>
          <TabsTrigger value="attributes">{t("items.tabs.attributes")}</TabsTrigger>
          <TabsTrigger value="references">{t("items.tabs.references")}</TabsTrigger>
          <TabsTrigger value="where-used">{t("items.tabs.whereUsed")}</TabsTrigger>
          {canSeeStock && <TabsTrigger value="stock">{t("items.tabs.stock")}</TabsTrigger>}
          {showUnits && <TabsTrigger value="serials">{t("serials.tab")}</TabsTrigger>}
          {canSeeMovements && (
            <TabsTrigger value="movements">{t("items.tabs.movements")}</TabsTrigger>
          )}
          {canSeeStock && (
            <TabsTrigger value="replenishment">{t("items.tabs.replenishment")}</TabsTrigger>
          )}
          {canSeePurchasing && (
            <TabsTrigger value="purchasing">{t("items.tabs.purchasing")}</TabsTrigger>
          )}
          {canSeeOrders && (
            <TabsTrigger value="orders">{t("items.tabs.purchaseHistory")}</TabsTrigger>
          )}
          <TabsTrigger value="documents">{t("items.tabs.documents")}</TabsTrigger>
          <TabsTrigger value="comments">{t("items.tabs.comments")}</TabsTrigger>
          <TabsTrigger value="history">{t("items.tabs.history")}</TabsTrigger>
        </TabsList>
        <TabsContent value="general" className="pt-4">
          <ItemGeneralForm key={item.updated_at} item={item} canEdit={canEdit} />
        </TabsContent>
        <TabsContent value="attributes" className="pt-4">
          <ItemAttributesForm key={item.updated_at} item={item} canEdit={canEdit} />
        </TabsContent>
        <TabsContent value="references" className="grid gap-6 pt-4">
          <ReferencesTab itemId={item.id} />
          <EquivalencesTab itemId={item.id} />
        </TabsContent>
        <TabsContent value="where-used" className="pt-4">
          <WhereUsedTab item={item} />
        </TabsContent>
        {canSeeStock && (
          <TabsContent value="stock" className="grid gap-6 pt-4">
            <ItemPolicySection item={item} />
            <StockTab itemId={item.id} />
          </TabsContent>
        )}
        {showUnits && (
          <TabsContent value="serials" className="pt-4">
            <SerialUnitsTab itemId={item.id} tracking={item.tracking ?? "NONE"} />
          </TabsContent>
        )}
        {canSeeMovements && (
          <TabsContent value="movements" className="pt-4">
            <MovementsTab itemId={item.id} unit={item.stock_unit_code} />
          </TabsContent>
        )}
        {canSeeStock && (
          <TabsContent value="replenishment" className="pt-4">
            <ReplenishmentTab itemId={item.id} onShowPolicy={() => setTab("stock")} />
          </TabsContent>
        )}
        {canSeePurchasing && (
          <TabsContent value="purchasing" className="pt-4">
            <SupplierItemsTab itemId={item.id} />
          </TabsContent>
        )}
        {canSeeOrders && (
          <TabsContent value="orders" className="pt-4">
            <ItemPurchaseHistoryTab
              itemId={item.id}
              onShowRanking={canSeePurchasing ? () => setTab("purchasing") : undefined}
            />
          </TabsContent>
        )}
        <TabsContent value="documents" className="pt-4">
          <DocumentsPanel target={target} canEdit={canEdit} />
        </TabsContent>
        <TabsContent value="comments" className="pt-4">
          <CommentsPanel target={target} />
        </TabsContent>
        <TabsContent value="history" className="pt-4">
          <HistoryList resource="items" id={item.id} />
        </TabsContent>
      </Tabs>
    </div>
  );
}
