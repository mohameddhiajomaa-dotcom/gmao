import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { formatTimestamp } from "@/features/audit/format";
import { useAssetPositions } from "@/features/floor-plans/api";
import { useSiteLocations } from "@/features/locations/api";
import { isApiError } from "@/lib/api/errors";
import { useMe } from "@/lib/auth/session";
import {
  useMovements,
  useMoveAsset,
  useNeighbours,
  useSiteAssets,
  type Asset,
  type AssetMovement,
} from "./api";

/** Emplacement actuel, machines voisines et frise des déplacements (règle 6, bloc 3.3). */
export function LocationTab({ asset, canMove }: { asset: Asset; canMove: boolean }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const { data: movements = [], isPending } = useMovements(asset.id);
  const [moving, setMoving] = useState(false);
  const isMachine = asset.node_type === "MACHINE";
  const { data: neighbours = [] } = useNeighbours(isMachine ? asset.location : null);
  const { data: positions = [] } = useAssetPositions(isMachine ? asset.id : null);
  const current = positions.find((position) => !position.valid_to);
  const others = neighbours.filter((row) => row.id !== asset.id);
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const parent = asset.ancestors.at(-1);
  const none = t("assets.notInstalled");

  function describe(movement: AssetMovement) {
    if (movement.from_parent || movement.to_parent) {
      return `${movement.from_parent?.code ?? "—"} → ${movement.to_parent?.code ?? "—"}`;
    }
    return `${movement.from_location?.name ?? none} → ${movement.to_location?.name ?? none}`;
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {isMachine ? (
          <nav aria-label={t("assets.currentLocation")} className="text-sm">
            <span className="text-muted-foreground">{t("assets.currentLocation")} : </span>
            {asset.location_path.length > 0 ? (
              asset.location_path.map((place, index) => (
                <span key={place.id}>
                  {index > 0 && <span aria-hidden>{" › "}</span>}
                  <Link
                    to="/locations"
                    search={{ location: place.id }}
                    title={place.code}
                    className="font-medium hover:underline"
                  >
                    {place.name}
                  </Link>
                </span>
              ))
            ) : (
              <p className="inline">
                <span>{none}</span>
              </p>
            )}
          </nav>
        ) : (
          parent && (
            <p className="text-sm">
              <span className="text-muted-foreground">{t("assets.parent")} : </span>
              <Link
                to="/assets/$assetId"
                params={{ assetId: parent.id }}
                className="font-medium hover:underline"
              >
                {`${parent.code} · ${parent.name}`}
              </Link>
            </p>
          )
        )}
        <div className="flex flex-wrap gap-2">
          {current && (
            <Button variant="outline" asChild>
              <Link
                to="/floor-plans"
                search={{ site: asset.site, plan: current.floor_plan, asset: asset.id }}
              >
                {t("floorPlans.seeOnPlan")}
              </Link>
            </Button>
          )}
          {canMove && <Button onClick={() => setMoving(true)}>{t("locations.move")}</Button>}
        </div>
      </div>
      {isMachine && asset.location && (
        <section className="grid gap-2">
          <h3 className="font-medium">{t("assets.neighbours")}</h3>
          {others.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("assets.noNeighbours")}</p>
          ) : (
            <ul aria-label={t("assets.neighbours")} className="flex flex-wrap gap-2 text-sm">
              {others.map((row) => (
                <li key={row.id}>
                  <Link
                    to="/assets/$assetId"
                    params={{ assetId: row.id }}
                    className="block rounded-md border px-2 py-1 hover:bg-accent"
                  >
                    <span className="font-mono">{row.code}</span> · {row.name}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
      <h3 className="font-medium">{t("assets.movements")}</h3>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : movements.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("assets.noMovements")}</p>
      ) : (
        <ol aria-label={t("assets.movements")} className="grid gap-3 border-l pl-4">
          {movements.map((movement, index) => (
            <li key={movement.id} className="relative grid gap-1 text-sm">
              <span
                aria-hidden
                className={`absolute -left-[21px] top-1.5 size-2.5 rounded-full ${
                  index === 0 ? "bg-primary" : "bg-muted-foreground/40"
                }`}
              />
              <div className="font-medium">{describe(movement)}</div>
              <div className="flex flex-wrap gap-x-2 text-muted-foreground">
                <span>
                  {formatTimestamp(movement.moved_at, i18n.resolvedLanguage ?? "fr", timeZone)}
                </span>
                <span>· {movement.moved_by?.full_name ?? t("audit.system")}</span>
                {movement.reason && <span>· {movement.reason}</span>}
              </div>
            </li>
          ))}
        </ol>
      )}
      {isMachine && (
        <section className="grid gap-2">
          <h3 className="font-medium">{t("floorPlans.positions")}</h3>
          {positions.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("floorPlans.noPositions")}</p>
          ) : (
            <ol aria-label={t("floorPlans.positions")} className="grid gap-3 border-l pl-4">
              {positions.map((position) => (
                <li key={position.id} className="relative grid gap-1 text-sm">
                  <span
                    aria-hidden
                    className={`absolute -left-[21px] top-1.5 size-2.5 rounded-full ${
                      position.valid_to ? "bg-muted-foreground/40" : "bg-primary"
                    }`}
                  />
                  <div className="font-medium">
                    {`${position.floor_plan_name} · x ${Number(position.x_m).toLocaleString(
                      i18n.resolvedLanguage,
                    )} m, y ${Number(position.y_m).toLocaleString(i18n.resolvedLanguage)} m`}
                    {!position.valid_to && (
                      <span className="ml-2 text-xs text-primary">
                        {t("floorPlans.currentPosition")}
                      </span>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-x-2 text-muted-foreground">
                    <span>
                      {formatTimestamp(
                        position.valid_from,
                        i18n.resolvedLanguage ?? "fr",
                        timeZone,
                      )}
                    </span>
                    <span>· {position.moved_by?.full_name ?? t("audit.system")}</span>
                    {position.reason && <span>· {position.reason}</span>}
                  </div>
                </li>
              ))}
            </ol>
          )}
        </section>
      )}
      {moving && <MoveAssetDialog asset={asset} onOpenChange={setMoving} />}
    </div>
  );
}

/** Machine : nouvel emplacement du site ; composant : nouveau parent sur la même machine ou ailleurs. */
function MoveAssetDialog({
  asset,
  onOpenChange,
}: {
  asset: Asset;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const isMachine = asset.node_type === "MACHINE";
  const { data: locations = [] } = useSiteLocations(isMachine ? asset.site : undefined);
  const { data: siteAssets = [] } = useSiteAssets(asset.site);
  const move = useMoveAsset(asset.id);
  const [target, setTarget] = useState(isMachine ? (asset.location ?? "") : (asset.parent ?? ""));
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  // Ni lui-même ni l'un de ses descendants : l'API refuserait la boucle.
  const parents = siteAssets.filter(
    (row) => row.id !== asset.id && !row.ancestors.some((ancestor) => ancestor.id === asset.id),
  );

  async function submit() {
    setError(null);
    try {
      await move.mutateAsync(
        isMachine
          ? { location: target || null, reason: reason.trim() }
          : { parent: target, reason: reason.trim() },
      );
      toast.success(t("assets.moved"));
      onOpenChange(false);
    } catch (failure) {
      const fieldError = isApiError(failure)
        ? Object.values(failure.errors ?? {}).flat()[0]
        : undefined;
      setError(
        fieldError
          ? String(fieldError)
          : isApiError(failure)
            ? failure.detail
            : t("common.unexpectedError"),
      );
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("assets.moveTitle", { code: asset.code })}</DialogTitle>
        </DialogHeader>
        <div className="grid gap-4">
          <Field
            id="move-target"
            label={isMachine ? t("assets.newLocation") : t("assets.newParent")}
            error={error ?? undefined}
          >
            <NativeSelect
              id="move-target"
              className="w-full"
              value={target}
              onChange={(event) => setTarget(event.target.value)}
            >
              {isMachine ? (
                <>
                  <NativeSelectOption value="">{t("assets.notInstalled")}</NativeSelectOption>
                  {locations.map((row) => (
                    <NativeSelectOption key={row.id} value={row.id}>
                      {`${row.code} · ${row.name}`}
                    </NativeSelectOption>
                  ))}
                </>
              ) : (
                parents.map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {`${row.code} · ${row.name}`}
                  </NativeSelectOption>
                ))
              )}
            </NativeSelect>
          </Field>
          <Field id="move-reason" label={t("assets.reason")}>
            <Textarea
              id="move-reason"
              rows={2}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </Field>
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            {t("common.cancel")}
          </Button>
          <Button type="button" disabled={move.isPending} onClick={() => void submit()}>
            {t("locations.move")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
