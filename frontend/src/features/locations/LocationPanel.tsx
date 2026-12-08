import { Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { AssetCreateDialog } from "@/features/assets/AssetCreateDialog";
import { useFloorPlans } from "@/features/floor-plans/api";
import { DocumentsPanel } from "@/features/attachments/DocumentsPanel";
import { HistoryList } from "@/features/audit/HistoryList";
import { isApiError } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useDeleteLocation, useLocation, type Location } from "./api";
import { LocationTypeIcon, SiteIcon } from "./labels";
import { LocationFormDialog } from "./LocationFormDialog";
import { MoveLocationDialog } from "./MoveLocationDialog";

type Site = { id: string; code: string; name: string };

/** Site choisi dans l'arbre : ajout d'un emplacement à sa racine. */
export function SitePanel({ site }: { site: Site }) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const navigate = useNavigate();
  const [adding, setAdding] = useState(false);
  const canAdd = hasPerm(me, "locations.add_location", site.id);

  return (
    <Card>
      <CardContent className="grid gap-4 pt-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <SiteIcon className="size-5 text-muted-foreground" aria-hidden />
            <h2 className="text-xl font-semibold">{site.name}</h2>
            <span className="font-mono text-sm text-muted-foreground">{site.code}</span>
          </div>
          {canAdd && <Button onClick={() => setAdding(true)}>{t("locations.addRoot")}</Button>}
        </div>
        <p className="text-sm text-muted-foreground">{t("locations.selectHint")}</p>
      </CardContent>
      {adding && (
        <LocationFormDialog
          siteId={site.id}
          parent={null}
          onOpenChange={setAdding}
          onSaved={(saved) =>
            void navigate({ to: "/locations", search: { location: saved.id }, replace: true })
          }
        />
      )}
    </Card>
  );
}

/** Emplacement choisi dans l'arbre (ou désigné par l'adresse `?location=`). */
export function LocationPanel({ locationId }: { locationId: string }) {
  const { t } = useTranslation();
  const { data: location } = useLocation(locationId);
  if (!location) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  return <LocationDetail key={location.id} location={location} />;
}

type Dialog = "child" | "edit" | "move" | "delete" | "machine" | null;

function LocationDetail({ location }: { location: Location }) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const navigate = useNavigate();
  const remove = useDeleteLocation();
  const [dialog, setDialog] = useState<Dialog>(null);
  const canAdd = hasPerm(me, "locations.add_location", location.site);
  const canEdit = hasPerm(me, "locations.change_location", location.site);
  const canDelete = hasPerm(me, "locations.delete_location", location.site);
  const canInstall = hasPerm(me, "assets.add_asset", location.site);
  // Refonte 1 : un bâtiment ou un niveau qui a un plan d'usine y mène.
  const canSeePlans = hasPerm(me, "locations.view_floorplan", location.site);
  const { data: plans = [] } = useFloorPlans(canSeePlans ? location.site : null);
  const plan = plans.find((row) => row.location === location.id);
  const close = (open: boolean) => {
    if (!open) setDialog(null);
  };
  const select = (id: string) =>
    void navigate({ to: "/locations", search: { location: id }, replace: true });

  async function handleDelete() {
    try {
      await remove.mutateAsync(location.id);
      toast.success(t("locations.deleted"));
      await navigate({
        to: "/locations",
        search: location.parent ? { location: location.parent } : { site: location.site },
        replace: true,
      });
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <Card>
      <CardContent className="grid gap-4 pt-6">
        <nav aria-label={t("locations.title")} className="flex flex-wrap gap-1 text-sm">
          {location.ancestors.map((ancestor) => (
            <span key={ancestor.id} className="flex items-center gap-1">
              <button
                type="button"
                className="font-mono text-muted-foreground hover:underline"
                title={ancestor.name}
                onClick={() => select(ancestor.id)}
              >
                {ancestor.code}
              </button>
              <span aria-hidden className="text-muted-foreground">
                ›
              </span>
            </span>
          ))}
          <span className="font-mono">{location.code}</span>
        </nav>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="grid gap-1">
            <div className="flex items-center gap-2">
              <LocationTypeIcon type={location.location_type} />
              <h2 className="text-xl font-semibold">{location.name}</h2>
              {!location.is_active && <Badge variant="outline">{t("locations.inactive")}</Badge>}
            </div>
            <p className="flex gap-2 text-sm text-muted-foreground">
              <span>{t(`locations.types.${location.location_type}`)}</span>
              {location.floor_number != null && (
                <span>{t("locations.floorLabel", { number: location.floor_number })}</span>
              )}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {plan && (
              <Button asChild variant="outline">
                <Link to="/floor-plans" search={{ site: location.site, plan: plan.id }}>
                  {t("locations.seeOnPlan")}
                </Link>
              </Button>
            )}
            {canAdd && (
              <Button onClick={() => setDialog("child")}>{t("locations.addChild")}</Button>
            )}
            {canInstall && (
              <Button variant="outline" onClick={() => setDialog("machine")}>
                {t("locations.installMachine")}
              </Button>
            )}
            {canEdit && (
              <Button variant="outline" onClick={() => setDialog("edit")}>
                {t("common.edit")}
              </Button>
            )}
            {canEdit && (
              <Button variant="outline" onClick={() => setDialog("move")}>
                {t("locations.move")}
              </Button>
            )}
            {canDelete && (
              <Button variant="ghost" onClick={() => setDialog("delete")}>
                {t("common.delete")}
              </Button>
            )}
          </div>
        </div>
        <Tabs defaultValue="details">
          <TabsList>
            <TabsTrigger value="details">{t("locations.tabs.details")}</TabsTrigger>
            <TabsTrigger value="documents">{t("locations.tabs.documents")}</TabsTrigger>
            <TabsTrigger value="history">{t("locations.tabs.history")}</TabsTrigger>
          </TabsList>
          <TabsContent value="details" className="pt-4">
            <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-2 text-sm">
              <dt className="text-muted-foreground">{t("locations.code")}</dt>
              <dd className="font-mono">{location.code}</dd>
              <dt className="text-muted-foreground">{t("locations.type")}</dt>
              <dd>{t(`locations.types.${location.location_type}`)}</dd>
              <dt className="text-muted-foreground">{t("locations.description")}</dt>
              <dd className="whitespace-pre-line">{location.description || "—"}</dd>
            </dl>
          </TabsContent>
          <TabsContent value="documents" className="pt-4">
            <DocumentsPanel target={`locations.location:${location.id}`} canEdit={canEdit} />
          </TabsContent>
          <TabsContent value="history" className="pt-4">
            <HistoryList resource="locations" id={location.id} />
          </TabsContent>
        </Tabs>
      </CardContent>
      {dialog === "child" && (
        <LocationFormDialog
          siteId={location.site}
          parent={location}
          onOpenChange={close}
          onSaved={(saved) => select(saved.id)}
        />
      )}
      {dialog === "edit" && (
        <LocationFormDialog siteId={location.site} location={location} onOpenChange={close} />
      )}
      {dialog === "move" && <MoveLocationDialog location={location} onOpenChange={close} />}
      {dialog === "machine" && (
        <AssetCreateDialog siteId={location.site} locationId={location.id} onOpenChange={close} />
      )}
      <ConfirmDialog
        open={dialog === "delete"}
        onOpenChange={close}
        title={t("locations.deleteTitle", { name: location.name })}
        description={t("locations.deleteDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </Card>
  );
}
