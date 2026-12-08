import { useNavigate } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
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
import { AssetPicker, type AssetOption } from "@/features/assets/AssetPicker";
import { ScanAssetButton } from "@/features/assets/ScanAssetButton";
import { useEmployeeOptions } from "@/features/employees/api";
import { useTeams } from "@/features/teams/api";
import { isApiError } from "@/lib/api/errors";
import { useCreateWorkOrder, useLookupOptions, type WorkOrder } from "./api";

type Props = {
  onOpenChange: (open: boolean) => void;
  /** OT parent : création d'un sous-OT depuis la fiche (même cible par défaut). */
  parent?: WorkOrder;
};

/** Nouvel OT : cible, titre, type, priorité, équipe, responsable, échéance. */
export function WorkOrderCreateDialog({ onOpenChange, parent }: Props) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const create = useCreateWorkOrder();
  const { data: types = [] } = useLookupOptions("wo_type");
  const [asset, setAsset] = useState<AssetOption | null>(
    parent?.asset
      ? { id: parent.asset, code: parent.asset_code ?? "", name: parent.asset_name ?? "" }
      : null,
  );
  const siteId = parent?.site ?? null;
  const { data: teams = [] } = useTeams(siteId);
  const { data: employees = [] } = useEmployeeOptions(siteId);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [woType, setWoType] = useState(parent?.wo_type ?? "");
  const [priority, setPriority] = useState(String(parent?.priority ?? 3));
  const [team, setTeam] = useState(parent?.team ?? "");
  const [lead, setLead] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const corrective = types.find((type) => type.system_category === "CORRECTIVE") ?? types[0];
  const chosenType = woType || corrective?.id || "";

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const missing: Record<string, string> = {};
    if (!asset && !parent?.location) missing.asset = t("workOrders.targetRequired");
    if (!title.trim()) missing.title = t("validation.required");
    setErrors(missing);
    if (Object.keys(missing).length > 0) return;
    try {
      const created = await create.mutateAsync({
        title: title.trim(),
        description: description.trim(),
        wo_type: chosenType,
        priority: Number(priority),
        asset: asset?.id ?? null,
        location: asset ? null : (parent?.location ?? null),
        parent: parent?.id ?? null,
        team: team || null,
        lead_employee: lead || null,
        due_date: dueDate ? new Date(dueDate).toISOString() : null,
      });
      toast.success(t("workOrders.created", { code: created.code }));
      onOpenChange(false);
      await navigate({ to: "/work-orders/$workOrderId", params: { workOrderId: created.id } });
    } catch (error) {
      if (isApiError(error)) {
        const fieldErrors = Object.fromEntries(
          Object.entries(error.errors ?? {}).map(([field, messages]) => [
            field,
            String((messages as string[])[0]),
          ]),
        );
        setErrors(fieldErrors);
        if (Object.keys(fieldErrors).length === 0) toast.error(error.detail);
      } else {
        toast.error(t("common.unexpectedError"));
      }
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[100dvh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>
            {parent ? t("workOrders.newChild", { code: parent.code }) : t("workOrders.new")}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <div className="grid gap-1">
            <div className="flex items-end gap-2">
              <div className="min-w-0 flex-1">
                <AssetPicker
                  id="work-order-asset"
                  value={asset}
                  onChange={setAsset}
                  siteId={siteId}
                />
              </div>
              <ScanAssetButton onAsset={setAsset} />
            </div>
            {errors.asset && <p className="text-sm text-destructive">{errors.asset}</p>}
          </div>
          <Field id="work-order-title" label={t("workOrders.titleField")} error={errors.title}>
            <Input
              id="work-order-title"
              maxLength={200}
              value={title}
              onChange={(event) => setTitle(event.target.value)}
            />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="work-order-type" label={t("workOrders.type")} error={errors.wo_type}>
              <NativeSelect
                id="work-order-type"
                className="w-full"
                value={chosenType}
                onChange={(event) => setWoType(event.target.value)}
              >
                {types.map((type) => (
                  <NativeSelectOption key={type.id} value={type.id}>
                    {type.label_fr}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="work-order-priority" label={t("workOrders.priority")}>
              <NativeSelect
                id="work-order-priority"
                className="w-full"
                value={priority}
                onChange={(event) => setPriority(event.target.value)}
              >
                {[1, 2, 3, 4, 5].map((value) => (
                  <NativeSelectOption key={value} value={String(value)}>
                    {t(`workOrders.priorities.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="work-order-team" label={t("workOrders.team")} error={errors.team}>
              <NativeSelect
                id="work-order-team"
                className="w-full"
                value={team}
                onChange={(event) => setTeam(event.target.value)}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {teams.map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {row.site_code} · {row.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="work-order-lead" label={t("workOrders.lead")} error={errors.lead_employee}>
              <NativeSelect
                id="work-order-lead"
                className="w-full"
                value={lead}
                onChange={(event) => setLead(event.target.value)}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {employees.map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {row.full_name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="work-order-due" label={t("workOrders.dueDate")}>
              <Input
                id="work-order-due"
                type="datetime-local"
                value={dueDate}
                onChange={(event) => setDueDate(event.target.value)}
              />
            </Field>
          </div>
          <Field id="work-order-description" label={t("workOrders.description")}>
            <Textarea
              id="work-order-description"
              rows={3}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </Field>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={create.isPending}>
              {t("common.create")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
