import { Link } from "@tanstack/react-router";
import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { useDocuments } from "@/features/attachments/api";
import { useCertificationTypes } from "@/features/certifications/api";
import { useSiteSafetyPoints } from "@/features/floor-plans/api";
import { useLookupOptions } from "@/features/work-orders/api";
import { isApiError } from "@/lib/api/errors";
import { downloadFile } from "@/lib/api/files";
import { type MachineSafety, useMachineSafety, useSaveMachineSafety } from "./machine-safety-api";

const ENERGIES = ["ELECTRICAL", "PNEUMATIC", "HYDRAULIC", "MECHANICAL", "THERMAL", "OTHER"];
const PERMIT_TYPES = ["HOT_WORK", "CONFINED_SPACE", "ELECTRICAL", "HEIGHT", "OTHER"];
const SAFETY_DOCUMENTS = ["RISK_ASSESSMENT", "CE_CERTIFICATE"];

type Point = {
  energy_type: string;
  isolation_point: string;
  instruction: string;
  /** Lot 19.1 : sectionneur ou vanne du plan d'usine. */
  safety_point: string | null;
};
// Points d'un plan qui consignent une énergie.
const ISOLATION_TYPES = ["ELECTRICAL_ISOLATOR", "VALVE"];

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="grid content-start gap-2 rounded-lg border p-4">
      <h2 className="text-sm font-semibold">{title}</h2>
      {children}
    </section>
  );
}

/** Bloc 3.1 (E57) : sécurité de la machine pour le service HSE ; chaque nouvel OT de la machine
 *  ou de ses composants la reprend (EPI, habilitations, permis, consignation). */
export function MachineSafetyTab({ assetId, siteId }: { assetId: string; siteId?: string }) {
  const { t } = useTranslation();
  const { data, isPending } = useMachineSafety(assetId);
  const [editing, setEditing] = useState(false);
  if (isPending || !data) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  if (editing)
    return (
      <SafetyForm
        assetId={assetId}
        siteId={siteId}
        safety={data}
        onDone={() => setEditing(false)}
      />
    );
  return <SafetyView assetId={assetId} safety={data} onEdit={() => setEditing(true)} />;
}

function SafetyView({
  assetId,
  safety,
  onEdit,
}: {
  assetId: string;
  safety: MachineSafety;
  onEdit: () => void;
}) {
  const { t } = useTranslation();
  const { data: documents = [] } = useDocuments(`assets.asset:${assetId}`);
  const safetyDocuments = documents.filter((row) => SAFETY_DOCUMENTS.includes(row.kind));
  const none = <p className="text-sm text-muted-foreground">—</p>;
  const chips = (rows: { id: string; label?: string; name?: string }[]) =>
    rows.length === 0 ? (
      none
    ) : (
      <div className="flex flex-wrap gap-2">
        {rows.map((row) => (
          <Badge key={row.id} variant="outline">
            {row.label ?? row.name}
          </Badge>
        ))}
      </div>
    );

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">{t("assets.safety.copied")}</p>
        {safety.can_edit && (
          <Button variant="outline" onClick={onEdit}>
            {t("common.edit")}
          </Button>
        )}
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <Block title={t("assets.safety.hazards")}>
          {chips(safety.hazards)}
          {safety.hazard_notes && <p className="text-sm">{safety.hazard_notes}</p>}
        </Block>
        <Block title={t("assets.safety.ppe")}>{chips(safety.ppe)}</Block>
        <Block title={t("assets.safety.isolationPoints")}>
          {safety.isolation_points.length === 0 ? (
            none
          ) : (
            <ol aria-label={t("assets.safety.isolationPoints")} className="grid gap-1 text-sm">
              {safety.isolation_points.map((point) => (
                <li key={point.sequence} className="flex flex-wrap gap-2">
                  <span className="font-mono">{point.sequence}.</span>
                  <Badge variant="secondary">
                    {t(`workOrders.safety.energies.${point.energy_type}`)}
                  </Badge>
                  <span>{point.isolation_point}</span>
                  {point.safety_point_code && point.floor_plan && (
                    <Link
                      to="/floor-plans"
                      search={{ plan: point.floor_plan, asset: assetId }}
                      className="font-mono text-primary hover:underline"
                      title={t("floorPlans.seeOnPlan")}
                    >
                      {point.safety_point_code}
                    </Link>
                  )}
                  {point.instruction && (
                    <span className="text-muted-foreground">— {point.instruction}</span>
                  )}
                </li>
              ))}
            </ol>
          )}
        </Block>
        <Block title={t("assets.safety.certifications")}>
          {chips(safety.required_certifications)}
          <p className="text-sm">
            {safety.requires_permit
              ? t("assets.safety.permitRequired", {
                  type: safety.permit_type
                    ? t(`workOrders.safety.permitTypes.${safety.permit_type}`)
                    : t("assets.safety.anyPermit"),
                })
              : t("assets.safety.noPermit")}
          </p>
        </Block>
        <Block title={t("assets.safety.documents")}>
          {safetyDocuments.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("assets.safety.noDocument")}</p>
          ) : (
            <ul className="grid gap-1 text-sm">
              {safetyDocuments.map((row) => (
                <li key={row.id}>
                  <Button
                    variant="link"
                    className="h-auto p-0"
                    onClick={() =>
                      void downloadFile(
                        `/api/v1/documents/${row.id}/download/`,
                        row.original_name,
                      ).catch(() => toast.error(t("assets.safety.downloadFailed")))
                    }
                  >
                    {row.title} ({t(`documents.kinds.${row.kind}`)})
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </Block>
      </div>
      {safety.updated_by_name && (
        <p className="text-xs text-muted-foreground">
          {t("assets.safety.updatedBy", { name: safety.updated_by_name })}
        </p>
      )}
    </div>
  );
}

function SafetyForm({
  assetId,
  siteId,
  safety,
  onDone,
}: {
  assetId: string;
  siteId?: string;
  safety: MachineSafety;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const save = useSaveMachineSafety(assetId);
  const { data: hazardOptions = [] } = useLookupOptions("hazard");
  const { data: ppeOptions = [] } = useLookupOptions("ppe");
  const { data: certificationOptions = [] } = useCertificationTypes();
  const { data: sitePoints = [] } = useSiteSafetyPoints(siteId);
  const planPoints = sitePoints.filter((row) => ISOLATION_TYPES.includes(row.point_type));
  const [hazards, setHazards] = useState(safety.hazards.map((row) => row.id));
  const [notes, setNotes] = useState(safety.hazard_notes);
  const [ppe, setPpe] = useState(safety.ppe.map((row) => row.id));
  const [certifications, setCertifications] = useState(
    safety.required_certifications.map((row) => row.id),
  );
  const [requiresPermit, setRequiresPermit] = useState(safety.requires_permit);
  const [permitType, setPermitType] = useState(safety.permit_type);
  const [points, setPoints] = useState<Point[]>(
    safety.isolation_points.map(({ energy_type, isolation_point, instruction, safety_point }) => ({
      energy_type,
      isolation_point,
      instruction: instruction ?? "",
      safety_point: safety_point ?? null,
    })),
  );

  const toggle = (list: string[], set: (next: string[]) => void, id: string) =>
    set(list.includes(id) ? list.filter((value) => value !== id) : [...list, id]);
  const setPoint = (index: number, change: Partial<Point>) =>
    setPoints((rows) => rows.map((row, i) => (i === index ? { ...row, ...change } : row)));
  const move = (index: number, delta: number) =>
    setPoints((rows) => {
      const next = [...rows];
      const target = index + delta;
      if (target < 0 || target >= next.length) return rows;
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });

  async function submit() {
    try {
      await save.mutateAsync({
        hazard_ids: hazards,
        hazard_notes: notes,
        ppe_ids: ppe,
        certification_ids: certifications,
        requires_permit: requiresPermit,
        permit_type: requiresPermit ? permitType : "",
        isolation_points: points.filter((point) => point.isolation_point.trim()),
      } as Parameters<typeof save.mutateAsync>[0]);
      toast.success(t("assets.safety.saved"));
      onDone();
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("assets.safety.saveFailed"));
    }
  }

  const boxes = (
    prefix: string,
    options: { id: string; label: string }[],
    selected: string[],
    set: (next: string[]) => void,
  ) => (
    <div className="flex flex-wrap gap-4">
      {options.map((option) => (
        <div key={option.id} className="flex items-center gap-2">
          <Checkbox
            id={`${prefix}-${option.id}`}
            checked={selected.includes(option.id)}
            onCheckedChange={() => toggle(selected, set, option.id)}
          />
          <Label htmlFor={`${prefix}-${option.id}`}>{option.label}</Label>
        </div>
      ))}
    </div>
  );

  return (
    <div className="grid max-w-4xl gap-4">
      <Block title={t("assets.safety.hazards")}>
        {boxes(
          "hazard",
          hazardOptions.map((row) => ({ id: row.id, label: row.label_fr })),
          hazards,
          setHazards,
        )}
        <Field id="safety-notes" label={t("assets.safety.hazardNotes")}>
          <Textarea id="safety-notes" value={notes} onChange={(e) => setNotes(e.target.value)} />
        </Field>
      </Block>
      <Block title={t("assets.safety.ppe")}>
        {boxes(
          "ppe",
          ppeOptions.map((row) => ({ id: row.id, label: row.label_fr })),
          ppe,
          setPpe,
        )}
      </Block>
      <Block title={t("assets.safety.isolationPoints")}>
        <div className="grid gap-3">
          {points.map((point, index) => (
            <div
              key={index}
              className="grid gap-2 rounded-md border p-3 sm:grid-cols-[auto_10rem_1fr_12rem_auto]"
            >
              <span className="pt-7 font-mono text-sm">{index + 1}.</span>
              <Field id={`point-energy-${index}`} label={t("workOrders.safety.energy")}>
                <NativeSelect
                  id={`point-energy-${index}`}
                  value={point.energy_type}
                  onChange={(e) => setPoint(index, { energy_type: e.target.value })}
                >
                  {ENERGIES.map((energy) => (
                    <NativeSelectOption key={energy} value={energy}>
                      {t(`workOrders.safety.energies.${energy}`)}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
              <Field id={`point-place-${index}`} label={t("workOrders.safety.isolationPoint")}>
                <Input
                  id={`point-place-${index}`}
                  value={point.isolation_point}
                  onChange={(e) => setPoint(index, { isolation_point: e.target.value })}
                />
              </Field>
              <Field id={`point-plan-${index}`} label={t("floorPlans.planPoint")}>
                <NativeSelect
                  id={`point-plan-${index}`}
                  value={point.safety_point ?? ""}
                  onChange={(e) => setPoint(index, { safety_point: e.target.value || null })}
                >
                  <NativeSelectOption value="">—</NativeSelectOption>
                  {planPoints.map((row) => (
                    <NativeSelectOption key={row.id} value={row.id}>
                      {`${row.code} · ${row.label}`}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
              <div className="flex items-end gap-1">
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={t("assets.safety.up")}
                  disabled={index === 0}
                  onClick={() => move(index, -1)}
                >
                  ▲
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={t("assets.safety.down")}
                  disabled={index === points.length - 1}
                  onClick={() => move(index, 1)}
                >
                  ▼
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setPoints((rows) => rows.filter((_, i) => i !== index))}
                >
                  {t("common.delete")}
                </Button>
              </div>
            </div>
          ))}
          <div>
            <Button
              variant="outline"
              onClick={() =>
                setPoints((rows) => [
                  ...rows,
                  {
                    energy_type: "ELECTRICAL",
                    isolation_point: "",
                    instruction: "",
                    safety_point: null,
                  },
                ])
              }
            >
              {t("assets.safety.addPoint")}
            </Button>
          </div>
        </div>
      </Block>
      <Block title={t("assets.safety.certifications")}>
        {boxes(
          "certification",
          certificationOptions.map((row) => ({ id: row.id, label: row.name })),
          certifications,
          setCertifications,
        )}
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-2">
            <Checkbox
              id="safety-permit"
              checked={requiresPermit}
              onCheckedChange={(checked) => setRequiresPermit(checked === true)}
            />
            <Label htmlFor="safety-permit">{t("workOrders.safety.requires_permit")}</Label>
          </div>
          {requiresPermit && (
            <NativeSelect
              aria-label={t("workOrders.safety.permitType")}
              value={permitType}
              onChange={(e) => setPermitType(e.target.value)}
            >
              <NativeSelectOption value="">{t("assets.safety.anyPermit")}</NativeSelectOption>
              {PERMIT_TYPES.map((type) => (
                <NativeSelectOption key={type} value={type}>
                  {t(`workOrders.safety.permitTypes.${type}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          )}
        </div>
      </Block>
      <div className="flex gap-2">
        <Button onClick={() => void submit()} disabled={save.isPending}>
          {t("common.save")}
        </Button>
        <Button variant="ghost" onClick={onDone}>
          {t("common.cancel")}
        </Button>
      </div>
    </div>
  );
}
