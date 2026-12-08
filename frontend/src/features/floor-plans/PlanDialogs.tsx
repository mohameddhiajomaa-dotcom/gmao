import { useState, type ReactNode } from "react";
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
import { useSiteLocations } from "@/features/locations/api";
import {
  useCalibrate,
  useCreateFloorPlan,
  useNewPlanVersion,
  useSaveSafetyPoint,
  useSaveZone,
  type FloorPlan,
  type PlanSafetyPoint,
  type PlanZone,
} from "./api";
import { metres, toPixels, ZONE_COLORS, type Point } from "./geometry";
import { ATEX_ZONES, ENERGY_TYPES, errorText, POINT_TYPES, ZONE_TYPES } from "./options";

const ACCEPT = ".png,.jpg,.jpeg,.webp,.svg,.pdf,image/png,image/jpeg,image/webp,image/svg+xml";

function FormDialog({
  title,
  error,
  busy,
  submitLabel,
  onSubmit,
  onClose,
  children,
}: {
  title: string;
  error: string | null;
  busy: boolean;
  submitLabel: string;
  onSubmit: () => void;
  onClose: () => void;
  children: ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
        </DialogHeader>
        <form
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            onSubmit();
          }}
        >
          {children}
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={busy}>
              {submitLabel}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Nouveau plan : bâtiment ou niveau du site, nom, fichier (PNG, JPG, WebP, SVG ou PDF). */
export function NewPlanDialog({
  site,
  existing,
  onCreated,
  onClose,
}: {
  site: string;
  existing: FloorPlan[];
  onCreated: (plan: FloorPlan) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const { data: locations = [] } = useSiteLocations(site);
  const create = useCreateFloorPlan();
  const taken = new Set(existing.map((plan) => plan.location));
  const choices = locations.filter(
    (row) =>
      (row.location_type === "BUILDING" || row.location_type === "FLOOR") && !taken.has(row.id),
  );
  const [location, setLocation] = useState("");
  const [name, setName] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    if (!location || !file) {
      setError(t("floorPlans.newPlanMissing"));
      return;
    }
    setError(null);
    try {
      const plan = await create.mutateAsync({ location, name: name.trim(), file });
      toast.success(t("floorPlans.created"));
      onCreated(plan);
    } catch (failure) {
      setError(errorText(failure, t("common.unexpectedError")));
    }
  }

  return (
    <FormDialog
      title={t("floorPlans.newPlan")}
      error={error}
      busy={create.isPending}
      submitLabel={t("common.create")}
      onSubmit={() => void submit()}
      onClose={onClose}
    >
      <Field id="plan-location" label={t("floorPlans.location")}>
        <NativeSelect
          id="plan-location"
          className="w-full"
          value={location}
          onChange={(event) => setLocation(event.target.value)}
        >
          <NativeSelectOption value="">—</NativeSelectOption>
          {choices.map((row) => (
            <NativeSelectOption key={row.id} value={row.id}>
              {`${row.code} · ${row.name}`}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </Field>
      <Field id="plan-name" label={t("floorPlans.name")} hint={t("floorPlans.nameHint")}>
        <Input id="plan-name" value={name} onChange={(event) => setName(event.target.value)} />
      </Field>
      <Field id="plan-file" label={t("floorPlans.file")} hint={t("floorPlans.fileHint")}>
        <Input
          id="plan-file"
          type="file"
          accept={ACCEPT}
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
      </Field>
    </FormDialog>
  );
}

/** Nouvelle version de l'image : positions conservées (en mètres). */
export function NewVersionDialog({ plan, onClose }: { plan: FloorPlan; onClose: () => void }) {
  const { t } = useTranslation();
  const upload = useNewPlanVersion(plan.id);
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    if (!file) {
      setError(t("floorPlans.newPlanMissing"));
      return;
    }
    try {
      await upload.mutateAsync(file);
      toast.success(t("floorPlans.versionPublished"));
      onClose();
    } catch (failure) {
      setError(errorText(failure, t("common.unexpectedError")));
    }
  }

  return (
    <FormDialog
      title={t("floorPlans.newVersionTitle", { version: plan.version + 1 })}
      error={error}
      busy={upload.isPending}
      submitLabel={t("floorPlans.publish")}
      onSubmit={() => void submit()}
      onClose={onClose}
    >
      <p className="text-sm text-muted-foreground">{t("floorPlans.newVersionHelp")}</p>
      <Field id="version-file" label={t("floorPlans.file")} hint={t("floorPlans.fileHint")}>
        <Input
          id="version-file"
          type="file"
          accept={ACCEPT}
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
      </Field>
    </FormDialog>
  );
}

/** Distance réelle entre les deux points cliqués du calibrage. */
export function CalibrateDialog({
  plan,
  points,
  unit,
  onDone,
  onClose,
}: {
  plan: FloorPlan;
  points: [Point, Point];
  unit: number;
  onDone: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const calibrate = useCalibrate(plan.id);
  const [distance, setDistance] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    const value = Number(distance.replace(",", "."));
    if (!(value > 0)) {
      setError(t("floorPlans.distanceRequired"));
      return;
    }
    try {
      await calibrate.mutateAsync({
        p1: toPixels(points[0], unit),
        p2: toPixels(points[1], unit),
        distance_m: metres(value),
      });
      toast.success(t("floorPlans.calibrated"));
      onDone();
    } catch (failure) {
      setError(errorText(failure, t("common.unexpectedError")));
    }
  }

  return (
    <FormDialog
      title={t("floorPlans.calibrate")}
      error={error}
      busy={calibrate.isPending}
      submitLabel={t("floorPlans.calibrate")}
      onSubmit={() => void submit()}
      onClose={onClose}
    >
      <Field id="calibration-distance" label={t("floorPlans.distance")}>
        <Input
          id="calibration-distance"
          inputMode="decimal"
          value={distance}
          onChange={(event) => setDistance(event.target.value)}
        />
      </Field>
    </FormDialog>
  );
}

/** Zone dessinée (nouvelle) ou attributs d'une zone existante. */
export function ZoneDialog({
  plan,
  zone,
  polygon,
  onSaved,
  onClose,
}: {
  plan: FloorPlan;
  zone?: PlanZone;
  polygon?: Point[];
  onSaved: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const save = useSaveZone();
  const { data: locations = [] } = useSiteLocations(plan.site);
  const [name, setName] = useState(zone?.name ?? "");
  const [type, setType] = useState<string>(zone?.zone_type ?? "WORKSHOP");
  const [atex, setAtex] = useState<string>(zone?.atex_zone ?? "");
  const [location, setLocation] = useState(zone?.location ?? "");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    try {
      await save.mutateAsync({
        id: zone?.id,
        body: {
          floor_plan: plan.id,
          name: name.trim(),
          zone_type: type as PlanZone["zone_type"],
          atex_zone: (type === "ATEX" ? atex : "") as PlanZone["atex_zone"],
          location: location || null,
          color: ZONE_COLORS[type] ?? "",
          polygon: polygon
            ? polygon.map((point) => [Number(metres(point.x)), Number(metres(point.y))])
            : (zone?.polygon ?? []),
        },
      });
      toast.success(t("floorPlans.zoneSaved"));
      onSaved();
    } catch (failure) {
      setError(errorText(failure, t("common.unexpectedError")));
    }
  }

  return (
    <FormDialog
      title={zone ? t("floorPlans.editZone") : t("floorPlans.newZone")}
      error={error}
      busy={save.isPending}
      submitLabel={t("common.save")}
      onSubmit={() => void submit()}
      onClose={onClose}
    >
      <Field id="zone-name" label={t("floorPlans.name")}>
        <Input id="zone-name" value={name} onChange={(event) => setName(event.target.value)} />
      </Field>
      <Field id="zone-type" label={t("floorPlans.zoneType")}>
        <NativeSelect
          id="zone-type"
          className="w-full"
          value={type}
          onChange={(event) => setType(event.target.value)}
        >
          {ZONE_TYPES.map((value) => (
            <NativeSelectOption key={value} value={value}>
              {t(`floorPlans.zoneTypes.${value}`)}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </Field>
      {type === "ATEX" && (
        <Field id="zone-atex" label={t("floorPlans.atexZone")}>
          <NativeSelect
            id="zone-atex"
            className="w-full"
            value={atex}
            onChange={(event) => setAtex(event.target.value)}
          >
            <NativeSelectOption value="">—</NativeSelectOption>
            {ATEX_ZONES.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {value}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
      )}
      <Field id="zone-location" label={t("floorPlans.zoneLocation")}>
        <NativeSelect
          id="zone-location"
          className="w-full"
          value={location}
          onChange={(event) => setLocation(event.target.value)}
        >
          <NativeSelectOption value="">—</NativeSelectOption>
          {locations.map((row) => (
            <NativeSelectOption key={row.id} value={row.id}>
              {`${row.code} · ${row.name}`}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </Field>
    </FormDialog>
  );
}

/** Point de sécurité ou de consignation, placé au clic ou modifié. */
export function SafetyPointDialog({
  plan,
  point,
  at,
  onSaved,
  onClose,
}: {
  plan: FloorPlan;
  point?: PlanSafetyPoint;
  at?: Point;
  onSaved: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const save = useSaveSafetyPoint();
  const [code, setCode] = useState(point?.code ?? "");
  const [label, setLabel] = useState(point?.label ?? "");
  const [type, setType] = useState<string>(point?.point_type ?? "ELECTRICAL_ISOLATOR");
  const [energy, setEnergy] = useState<string>(point?.energy_type ?? "ELECTRICAL");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    try {
      await save.mutateAsync({
        id: point?.id,
        body: {
          floor_plan: plan.id,
          code: code.trim(),
          label: label.trim(),
          point_type: type as PlanSafetyPoint["point_type"],
          energy_type: energy as PlanSafetyPoint["energy_type"],
          x_m: at ? metres(at.x) : (point?.x_m ?? "0"),
          y_m: at ? metres(at.y) : (point?.y_m ?? "0"),
        },
      });
      toast.success(t("floorPlans.pointSaved"));
      onSaved();
    } catch (failure) {
      setError(errorText(failure, t("common.unexpectedError")));
    }
  }

  return (
    <FormDialog
      title={point ? t("floorPlans.editPoint") : t("floorPlans.newPoint")}
      error={error}
      busy={save.isPending}
      submitLabel={t("common.save")}
      onSubmit={() => void submit()}
      onClose={onClose}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="point-code" label={t("floorPlans.code")}>
          <Input id="point-code" value={code} onChange={(event) => setCode(event.target.value)} />
        </Field>
        <Field id="point-type" label={t("floorPlans.pointType")}>
          <NativeSelect
            id="point-type"
            className="w-full"
            value={type}
            onChange={(event) => setType(event.target.value)}
          >
            {POINT_TYPES.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`floorPlans.pointTypes.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
      </div>
      <Field id="point-label" label={t("floorPlans.label")}>
        <Input id="point-label" value={label} onChange={(event) => setLabel(event.target.value)} />
      </Field>
      <Field id="point-energy" label={t("floorPlans.energy")}>
        <NativeSelect
          id="point-energy"
          className="w-full"
          value={energy}
          onChange={(event) => setEnergy(event.target.value)}
        >
          <NativeSelectOption value="">—</NativeSelectOption>
          {ENERGY_TYPES.map((value) => (
            <NativeSelectOption key={value} value={value}>
              {t(`floorPlans.energies.${value}`)}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </Field>
    </FormDialog>
  );
}
