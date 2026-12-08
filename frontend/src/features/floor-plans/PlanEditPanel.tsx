import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  useDeletePlan,
  useDeleteSafetyPoint,
  useDeleteZone,
  usePlaceMachine,
  usePlaceWarehouse,
  useRemoveMachine,
  useRenamePlan,
  type FloorPlan,
  type Layers,
} from "./api";
import { errorText } from "./options";
import { NewVersionDialog, SafetyPointDialog, ZoneDialog } from "./PlanDialogs";

/** Outil actif du mode édition : le prochain clic sur le plan sert à cet outil. */
export type Tool =
  | { kind: "calibrate" }
  | { kind: "place"; assetId: string; code: string }
  | { kind: "zone" }
  | { kind: "point" }
  | { kind: "warehouse"; id: string; code: string };

export type Selection = { kind: "machine" | "zone" | "point" | "warehouse"; id: string } | null;

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="grid min-w-0 gap-2 border-t pt-3 first:border-t-0 first:pt-0 [&>*]:min-w-0">
      <h3 className="text-sm font-medium">{title}</h3>
      {children}
    </section>
  );
}

/** Formulaire de la machine choisie : position, rotation, emprise ; retrait du plan. */
function MachineForm({
  plan,
  machine,
  onDone,
}: {
  plan: FloorPlan;
  machine: Layers["machines"][number];
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const place = usePlaceMachine();
  const remove = useRemoveMachine();
  const [values, setValues] = useState({
    x: machine.x_m,
    y: machine.y_m,
    rotation: String(machine.rotation_deg),
    width: machine.width_m ?? "",
    depth: machine.depth_m ?? "",
    reason: "",
  });
  const [error, setError] = useState<string | null>(null);
  const set = (key: keyof typeof values) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setValues((current) => ({ ...current, [key]: event.target.value }));
  const number = (value: string) => value.replace(",", ".").trim();

  async function save() {
    setError(null);
    try {
      await place.mutateAsync({
        assetId: machine.id,
        body: {
          floor_plan: plan.id,
          x_m: number(values.x),
          y_m: number(values.y),
          rotation_deg: Number(values.rotation) || 0,
          width_m: number(values.width) || null,
          depth_m: number(values.depth) || null,
          reason: values.reason.trim(),
        },
      });
      toast.success(t("floorPlans.machineMoved"));
    } catch (failure) {
      setError(errorText(failure, t("common.unexpectedError")));
    }
  }

  async function unplace() {
    try {
      await remove.mutateAsync(machine.id);
      toast.success(t("floorPlans.machineRemoved"));
      onDone();
    } catch (failure) {
      setError(errorText(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Section title={`${machine.code} · ${machine.name}`}>
      <div className="grid grid-cols-2 gap-2 [&>*]:min-w-0">
        <Field id="machine-x" label={t("floorPlans.x")}>
          <Input id="machine-x" inputMode="decimal" value={values.x} onChange={set("x")} />
        </Field>
        <Field id="machine-y" label={t("floorPlans.y")}>
          <Input id="machine-y" inputMode="decimal" value={values.y} onChange={set("y")} />
        </Field>
        <Field id="machine-rotation" label={t("floorPlans.rotation")}>
          <Input
            id="machine-rotation"
            inputMode="numeric"
            value={values.rotation}
            onChange={set("rotation")}
          />
        </Field>
        <span />
        <Field id="machine-width" label={t("floorPlans.width")}>
          <Input
            id="machine-width"
            inputMode="decimal"
            value={values.width}
            onChange={set("width")}
          />
        </Field>
        <Field id="machine-depth" label={t("floorPlans.depth")}>
          <Input
            id="machine-depth"
            inputMode="decimal"
            value={values.depth}
            onChange={set("depth")}
          />
        </Field>
      </div>
      <Field id="machine-reason" label={t("floorPlans.reason")}>
        <Input id="machine-reason" value={values.reason} onChange={set("reason")} />
      </Field>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button size="sm" disabled={place.isPending} onClick={() => void save()}>
          {t("common.save")}
        </Button>
        <Button size="sm" variant="outline" onClick={() => void unplace()}>
          {t("floorPlans.removeFromPlan")}
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">{t("floorPlans.dragHint")}</p>
    </Section>
  );
}

export function PlanEditPanel({
  plan,
  layers,
  tool,
  draftCount,
  selection,
  onTool,
  onSelect,
  onFinishZone,
  onUndoPoint,
  onDeleted,
}: {
  plan: FloorPlan;
  layers: Layers | undefined;
  tool: Tool | null;
  draftCount: number;
  selection: Selection;
  onTool: (tool: Tool | null) => void;
  onSelect: (selection: Selection) => void;
  onFinishZone: () => void;
  onUndoPoint: () => void;
  onDeleted: () => void;
}) {
  const { t } = useTranslation();
  const rename = useRenamePlan(plan.id);
  const deletePlan = useDeletePlan(plan.id);
  const deleteZone = useDeleteZone();
  const deletePoint = useDeleteSafetyPoint();
  const placeWarehouse = usePlaceWarehouse();
  const [name, setName] = useState(plan.name);
  const [newVersion, setNewVersion] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [editingZone, setEditingZone] = useState<string | null>(null);
  const [editingPoint, setEditingPoint] = useState<string | null>(null);
  const calibrated = plan.is_calibrated;
  const machine =
    selection?.kind === "machine"
      ? layers?.machines.find((row) => row.id === selection.id)
      : undefined;
  const placedWarehouses = new Set(layers?.warehouses.map((row) => row.id));
  const zone = layers?.zones.find((row) => row.id === editingZone);
  const point = layers?.safety_points.find((row) => row.id === editingPoint);

  async function saveName() {
    if (!name.trim() || name.trim() === plan.name) return;
    try {
      await rename.mutateAsync(name.trim());
      toast.success(t("floorPlans.renamed"));
    } catch (failure) {
      toast.error(errorText(failure, t("common.unexpectedError")));
    }
  }

  async function unplaceWarehouse(id: string) {
    try {
      await placeWarehouse.mutateAsync({ id, body: { floor_plan: null } });
    } catch (failure) {
      toast.error(errorText(failure, t("common.unexpectedError")));
    }
  }

  const hint =
    tool?.kind === "calibrate"
      ? t("floorPlans.hints.calibrate")
      : tool?.kind === "place"
        ? t("floorPlans.hints.place", { code: tool.code })
        : tool?.kind === "zone"
          ? t("floorPlans.hints.zone", { count: draftCount })
          : tool?.kind === "point"
            ? t("floorPlans.hints.point")
            : tool?.kind === "warehouse"
              ? t("floorPlans.hints.warehouse", { code: tool.code })
              : null;

  return (
    <div
      aria-label={t("floorPlans.editPanel")}
      role="region"
      className="grid min-w-0 content-start gap-3 rounded-lg border bg-card p-3 text-sm [&>*]:min-w-0"
    >
      {hint && (
        <div className="grid gap-2 rounded-md bg-primary/10 p-2" role="status">
          <p>{hint}</p>
          <div className="flex flex-wrap gap-2">
            {tool?.kind === "zone" && (
              <>
                <Button size="sm" disabled={draftCount < 3} onClick={onFinishZone}>
                  {t("floorPlans.finishZone")}
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={draftCount === 0}
                  onClick={onUndoPoint}
                >
                  {t("floorPlans.undoPoint")}
                </Button>
              </>
            )}
            <Button size="sm" variant="ghost" onClick={() => onTool(null)}>
              {t("common.cancel")}
            </Button>
          </div>
        </div>
      )}

      <Section title={t("floorPlans.planSection")}>
        <div className="flex gap-2">
          <Input
            aria-label={t("floorPlans.name")}
            value={name}
            onChange={(event) => setName(event.target.value)}
            onBlur={() => void saveName()}
          />
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={() => onTool({ kind: "calibrate" })}>
            {t("floorPlans.calibrate")}
          </Button>
          <Button size="sm" variant="outline" onClick={() => setNewVersion(true)}>
            {t("floorPlans.newVersion")}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setConfirmDelete(true)}>
            {t("floorPlans.deletePlan")}
          </Button>
        </div>
        <p className="text-xs text-muted-foreground">
          {calibrated
            ? t("floorPlans.scale", {
                size: `${Number(plan.width_m).toLocaleString()} × ${Number(plan.height_m).toLocaleString()} m`,
              })
            : t("floorPlans.notCalibrated")}
        </p>
      </Section>

      {machine && (
        <MachineForm
          key={`${machine.id}-${machine.position_id}`}
          plan={plan}
          machine={machine}
          onDone={() => onSelect(null)}
        />
      )}

      <Section title={t("floorPlans.unplaced", { count: layers?.unplaced.length ?? 0 })}>
        {(layers?.unplaced.length ?? 0) === 0 ? (
          <p className="text-muted-foreground">{t("floorPlans.allPlaced")}</p>
        ) : (
          <ul className="grid max-h-56 gap-1 overflow-auto">
            {layers?.unplaced.map((row) => (
              <li key={row.id} className="flex items-center justify-between gap-2">
                <span className="truncate">
                  <span className="font-mono">{row.code}</span> · {row.name}
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={!calibrated}
                  aria-label={t("floorPlans.placeMachine", { code: row.code })}
                  onClick={() => onTool({ kind: "place", assetId: row.id, code: row.code })}
                >
                  {t("floorPlans.place")}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title={t("floorPlans.zones")}>
        <Button
          size="sm"
          variant="outline"
          className="justify-self-start"
          disabled={!calibrated}
          onClick={() => onTool({ kind: "zone" })}
        >
          {t("floorPlans.drawZone")}
        </Button>
        <ul className="grid gap-1">
          {layers?.zones.map((row) => (
            <li key={row.id} className="flex items-center justify-between gap-2">
              <span className="truncate">
                {row.name}
                <span className="ml-1 text-xs text-muted-foreground">
                  {t(`floorPlans.zoneTypes.${row.zone_type}`)}
                  {row.atex_zone ? ` ${row.atex_zone}` : ""}
                </span>
              </span>
              <span className="flex gap-1">
                <Button size="sm" variant="ghost" onClick={() => setEditingZone(row.id)}>
                  {t("common.edit")}
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  aria-label={t("floorPlans.deleteNamed", { name: row.name })}
                  onClick={() => void deleteZone.mutateAsync(row.id)}
                >
                  {t("common.delete")}
                </Button>
              </span>
            </li>
          ))}
        </ul>
      </Section>

      <Section title={t("floorPlans.safetyPoints")}>
        <Button
          size="sm"
          variant="outline"
          className="justify-self-start"
          disabled={!calibrated}
          onClick={() => onTool({ kind: "point" })}
        >
          {t("floorPlans.addPoint")}
        </Button>
        <ul className="grid max-h-56 gap-1 overflow-auto">
          {layers?.safety_points.map((row) => (
            <li key={row.id} className="grid gap-0.5">
              <span className="flex items-center justify-between gap-2">
                <span className="truncate">
                  <span className="font-mono">{row.code}</span> · {row.label}
                </span>
                <span className="flex gap-1">
                  <Button size="sm" variant="ghost" onClick={() => setEditingPoint(row.id)}>
                    {t("common.edit")}
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    aria-label={t("floorPlans.deleteNamed", { name: row.code })}
                    onClick={() => void deletePoint.mutateAsync(row.id)}
                  >
                    {t("common.delete")}
                  </Button>
                </span>
              </span>
              {row.machines.length > 0 && (
                <span className="text-xs text-muted-foreground">
                  {t("floorPlans.isolates", {
                    machines: row.machines.map((item) => item.code).join(", "),
                  })}
                </span>
              )}
            </li>
          ))}
        </ul>
        <p className="text-xs text-muted-foreground">{t("floorPlans.isolationHint")}</p>
      </Section>

      <Section title={t("floorPlans.warehouses")}>
        <ul className="grid gap-1">
          {layers?.site_warehouses.map((row) => (
            <li key={row.id} className="flex items-center justify-between gap-2">
              <span className="truncate">
                <span className="font-mono">{row.code}</span> · {row.name}
              </span>
              {placedWarehouses.has(row.id) ? (
                <Button size="sm" variant="ghost" onClick={() => void unplaceWarehouse(row.id)}>
                  {t("floorPlans.removeFromPlan")}
                </Button>
              ) : (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={!calibrated}
                  onClick={() => onTool({ kind: "warehouse", id: row.id, code: row.code })}
                >
                  {t("floorPlans.place")}
                </Button>
              )}
            </li>
          ))}
        </ul>
      </Section>

      {newVersion && <NewVersionDialog plan={plan} onClose={() => setNewVersion(false)} />}
      {zone && (
        <ZoneDialog
          plan={plan}
          zone={zone}
          onSaved={() => setEditingZone(null)}
          onClose={() => setEditingZone(null)}
        />
      )}
      {point && (
        <SafetyPointDialog
          plan={plan}
          point={point}
          onSaved={() => setEditingPoint(null)}
          onClose={() => setEditingPoint(null)}
        />
      )}
      <ConfirmDialog
        open={confirmDelete}
        onOpenChange={setConfirmDelete}
        title={t("floorPlans.deletePlanTitle", { name: plan.name })}
        description={t("floorPlans.deletePlanHelp")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={async () => {
          await deletePlan.mutateAsync();
          onDeleted();
        }}
      />
    </div>
  );
}
