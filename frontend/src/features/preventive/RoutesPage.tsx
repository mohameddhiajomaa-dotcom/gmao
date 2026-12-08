import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";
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
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { useSiteLocations } from "@/features/locations/api";
import { isApiError } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import { useRoutes, useSaveRoute, useSiteMachines, type InspectionRoute } from "./api";

type StopRow = { asset: string; instructions: string };

function firstError(error: unknown, fallback: string): string {
  if (!isApiError(error)) return fallback;
  const first = Object.values(error.errors ?? {})[0];
  return Array.isArray(first) ? String(first[0]) : error.detail;
}

function RouteEditor({
  site,
  route,
  onOpenChange,
}: {
  site: string;
  route?: InspectionRoute;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const { data: zones = [] } = useSiteLocations(site);
  const { data: machines = [] } = useSiteMachines(site);
  const save = useSaveRoute();
  const [code, setCode] = useState(route?.code ?? "");
  const [name, setName] = useState(route?.name ?? "");
  const [description, setDescription] = useState(route?.description ?? "");
  const [location, setLocation] = useState(route?.location ?? "");
  const [stops, setStops] = useState<StopRow[]>(
    (route?.stops ?? []).map((stop) => ({
      asset: stop.asset,
      instructions: stop.instructions ?? "",
    })),
  );
  const [error, setError] = useState<string | null>(null);
  const update = (index: number, patch: Partial<StopRow>) =>
    setStops((rows) => rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  const swap = (index: number, other: number) =>
    setStops((rows) => {
      const next = [...rows];
      [next[index], next[other]] = [next[other], next[index]];
      return next;
    });

  async function submit() {
    setError(null);
    const body = {
      ...(route ? {} : { site }),
      code,
      name,
      description,
      location,
      stops: stops.map((stop) => ({ asset: stop.asset, instructions: stop.instructions })),
    };
    try {
      await save.mutateAsync({ id: route?.id, body: body as never });
      toast.success(t("preventive.saved"));
      onOpenChange(false);
    } catch (caught) {
      setError(firstError(caught, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{route ? t("preventive.editRoute") : t("preventive.newRoute")}</DialogTitle>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          <div className="grid gap-4 sm:grid-cols-3">
            <Field id="rt-code" label={t("preventive.code")}>
              <Input id="rt-code" value={code} onChange={(e) => setCode(e.target.value)} />
            </Field>
            <div className="sm:col-span-2">
              <Field id="rt-name" label={t("preventive.name")}>
                <Input id="rt-name" value={name} onChange={(e) => setName(e.target.value)} />
              </Field>
            </div>
          </div>
          <Field id="rt-zone" label={t("preventive.zone")}>
            <NativeSelect
              id="rt-zone"
              className="w-full"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {zones.map((zone) => (
                <NativeSelectOption key={zone.id} value={zone.id}>
                  {`${zone.code} · ${zone.name}`}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="rt-description" label={t("preventive.description")}>
            <Textarea
              id="rt-description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </Field>
          <fieldset className="grid gap-2">
            <legend className="text-sm font-medium">{t("preventive.stops")}</legend>
            {stops.map((stop, index) => (
              <div key={index} className="grid gap-2 sm:grid-cols-[2rem_12rem_1fr_auto]">
                <span className="self-center text-sm text-muted-foreground">{index + 1}</span>
                <NativeSelect
                  aria-label={t("preventive.stopMachine", { number: index + 1 })}
                  value={stop.asset}
                  onChange={(e) => update(index, { asset: e.target.value })}
                >
                  <NativeSelectOption value="">—</NativeSelectOption>
                  {machines.map((machine) => (
                    <NativeSelectOption key={machine.id} value={machine.id}>
                      {`${machine.code} · ${machine.name}`}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
                <Input
                  aria-label={t("preventive.stopInstructions", { number: index + 1 })}
                  value={stop.instructions}
                  onChange={(e) => update(index, { instructions: e.target.value })}
                />
                <div className="flex">
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    disabled={index === 0}
                    aria-label={t("preventive.moveUp", { number: index + 1 })}
                    onClick={() => swap(index, index - 1)}
                  >
                    <ArrowUp className="size-4" aria-hidden />
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    disabled={index === stops.length - 1}
                    aria-label={t("preventive.moveDown", { number: index + 1 })}
                    onClick={() => swap(index, index + 1)}
                  >
                    <ArrowDown className="size-4" aria-hidden />
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={t("preventive.removeStop", { number: index + 1 })}
                    onClick={() => setStops((rows) => rows.filter((_row, i) => i !== index))}
                  >
                    <Trash2 className="size-4" aria-hidden />
                  </Button>
                </div>
              </div>
            ))}
            <div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setStops((rows) => [...rows, { asset: "", instructions: "" }])}
              >
                <Plus className="size-4" aria-hidden />
                {t("preventive.addStop")}
              </Button>
            </div>
          </fieldset>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={save.isPending || !code.trim() || !location}>
              {route ? t("common.save") : t("common.create")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Préventif › Routes d'inspection : machines visitées dans l'ordre, une consigne par arrêt. */
export function RoutesPage() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const [site] = useCurrentSite();
  const { data: rows = [], isPending } = useRoutes(site);
  const writableSite = site ?? me?.sites[0]?.id ?? null;
  const canAdd = hasPerm(me, "preventive.add_inspectionroute", writableSite);
  const [editing, setEditing] = useState<InspectionRoute | "new" | null>(null);

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("preventive.routes")}</h1>
        {canAdd && writableSite && (
          <Button onClick={() => setEditing("new")}>{t("preventive.newRoute")}</Button>
        )}
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : (
        <table aria-label={t("preventive.routes")} className="w-full max-w-5xl text-sm">
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="p-2 font-normal">{t("preventive.code")}</th>
              <th className="p-2 font-normal">{t("preventive.name")}</th>
              <th className="p-2 font-normal">{t("preventive.zone")}</th>
              <th className="p-2 font-normal">{t("preventive.stops")}</th>
              <th className="p-2 font-normal">{t("preventive.plans")}</th>
              <th className="p-2 font-normal" />
            </tr>
          </thead>
          <tbody>
            {rows.map((route) => (
              <tr key={route.id} className="border-b last:border-0">
                <td className="p-2 font-mono">{route.code}</td>
                <td className="p-2">{route.name}</td>
                <td className="p-2">{route.location_code}</td>
                <td className="p-2">{route.stops.map((stop) => stop.asset_code).join(" → ")}</td>
                <td className="p-2">{route.plan_count}</td>
                <td className="p-2">
                  {hasPerm(me, "preventive.change_inspectionroute", route.site) && (
                    <Button variant="ghost" size="sm" onClick={() => setEditing(route)}>
                      {t("common.edit")}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {editing && writableSite && (
        <RouteEditor
          site={editing === "new" ? writableSite : editing.site}
          route={editing === "new" ? undefined : editing}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
    </div>
  );
}
