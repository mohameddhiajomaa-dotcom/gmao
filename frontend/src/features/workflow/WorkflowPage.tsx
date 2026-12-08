import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useStatuses } from "@/features/work-orders/api";
import { isApiError } from "@/lib/api/errors";
import { useOrgPermission } from "@/lib/auth/permissions";
import {
  useSaveStatus,
  useSaveTransition,
  useTransitions,
  type WorkOrderStatus,
  type WorkOrderTransition,
} from "./api";

const PERMISSIONS = [
  "work.change_workorder",
  "work.approve_workorder",
  "work.plan_workorder",
  "work.execute_workorder",
  "work.close_workorder",
  "work.cancel_workorder",
] as const;

function failed(error: unknown, fallback: string) {
  toast.error(isApiError(error) ? error.detail : fallback);
}

/** Workflow des OT (D4) : statuts libres rattachés aux états système, transitions et droits. */
export function WorkflowPage() {
  const { t } = useTranslation();
  const { data: statuses = [] } = useStatuses();
  const { data: transitions = [] } = useTransitions();
  const canEditStatus = useOrgPermission("work.change_workorderstatus");
  const canEditTransition = useOrgPermission("work.change_workordertransition");
  const labels = Object.fromEntries(statuses.map((status) => [status.id, status.label]));

  return (
    <div className="grid gap-6">
      <div className="grid gap-1">
        <h1 className="text-2xl font-semibold">{t("workflow.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("workflow.description")}</p>
      </div>
      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("workflow.statuses")}</h2>
        <table className="w-full max-w-5xl text-sm">
          <thead className="text-left text-muted-foreground">
            <tr>
              <th className="py-1 font-medium">{t("workflow.labelFr")}</th>
              <th className="py-1 font-medium">{t("workflow.labelEn")}</th>
              <th className="py-1 font-medium">{t("workflow.baseState")}</th>
              <th className="py-1 font-medium">{t("workflow.color")}</th>
              <th className="py-1 font-medium">{t("workflow.rank")}</th>
              <th className="py-1 font-medium">{t("workflow.active")}</th>
              <th className="py-1" />
            </tr>
          </thead>
          <tbody>
            {statuses.map((status) => (
              <StatusRow key={status.id} status={status} canEdit={canEditStatus} />
            ))}
          </tbody>
        </table>
      </section>
      <section className="grid gap-2">
        <h2 className="text-lg font-semibold">{t("workflow.transitions")}</h2>
        <table className="w-full max-w-5xl text-sm">
          <thead className="text-left text-muted-foreground">
            <tr>
              <th className="py-1 font-medium">{t("workflow.from")}</th>
              <th className="py-1 font-medium">{t("workflow.to")}</th>
              <th className="py-1 font-medium">{t("workflow.permission")}</th>
              <th className="py-1 font-medium">{t("workflow.commentRequired")}</th>
              <th className="py-1 font-medium">{t("workflow.types")}</th>
            </tr>
          </thead>
          <tbody>
            {transitions.map((transition) => (
              <TransitionRow
                key={transition.id}
                transition={transition}
                from={labels[transition.from_status] ?? "—"}
                to={labels[transition.to_status] ?? "—"}
                canEdit={canEditTransition}
              />
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}

function StatusRow({ status, canEdit }: { status: WorkOrderStatus; canEdit: boolean }) {
  const { t } = useTranslation();
  const save = useSaveStatus();
  const [labelFr, setLabelFr] = useState(status.label_fr);
  const [labelEn, setLabelEn] = useState(status.label_en ?? "");
  const [color, setColor] = useState(status.color || "#9ca3af");
  const [rank, setRank] = useState(String(status.rank ?? 0));
  const [active, setActive] = useState(status.is_active !== false);

  async function onSave() {
    try {
      await save.mutateAsync({
        id: status.id,
        body: {
          label_fr: labelFr.trim(),
          label_en: labelEn.trim(),
          color,
          rank: Number(rank),
          is_active: active,
        },
      });
      toast.success(t("workflow.saved"));
    } catch (error) {
      failed(error, t("common.unexpectedError"));
    }
  }

  if (!canEdit) {
    return (
      <tr className="border-t">
        <td className="py-2">{status.label_fr}</td>
        <td className="py-2">{status.label_en}</td>
        <td className="py-2">{t(`workflow.states.${status.base_state}`)}</td>
        <td className="py-2">
          <span
            className="inline-block size-3 rounded-full"
            style={{ backgroundColor: status.color || "#9ca3af" }}
          />
        </td>
        <td className="py-2">{status.rank}</td>
        <td className="py-2">{status.is_active !== false ? t("common.yes") : t("common.no")}</td>
        <td />
      </tr>
    );
  }

  return (
    <tr className="border-t">
      <td className="py-2 pr-2">
        <Input
          aria-label={t("workflow.labelOf", { label: status.label_fr })}
          value={labelFr}
          maxLength={60}
          onChange={(event) => setLabelFr(event.target.value)}
        />
      </td>
      <td className="py-2 pr-2">
        <Input
          aria-label={t("workflow.labelEnOf", { label: status.label_fr })}
          value={labelEn}
          maxLength={60}
          onChange={(event) => setLabelEn(event.target.value)}
        />
      </td>
      <td className="py-2 pr-2">{t(`workflow.states.${status.base_state}`)}</td>
      <td className="py-2 pr-2">
        <Input
          type="color"
          className="h-9 w-14 p-1"
          aria-label={t("workflow.colorOf", { label: status.label_fr })}
          value={color}
          onChange={(event) => setColor(event.target.value)}
        />
      </td>
      <td className="py-2 pr-2">
        <Input
          type="number"
          className="w-20"
          aria-label={t("workflow.rankOf", { label: status.label_fr })}
          value={rank}
          onChange={(event) => setRank(event.target.value)}
        />
      </td>
      <td className="py-2 pr-2">
        <Checkbox
          aria-label={t("workflow.activeOf", { label: status.label_fr })}
          checked={active}
          disabled={status.is_initial}
          onCheckedChange={(checked) => setActive(checked === true)}
        />
      </td>
      <td className="py-2 text-right">
        <Button size="sm" variant="outline" disabled={save.isPending} onClick={onSave}>
          {t("common.save")}
        </Button>
      </td>
    </tr>
  );
}

function TransitionRow({
  transition,
  from,
  to,
  canEdit,
}: {
  transition: WorkOrderTransition;
  from: string;
  to: string;
  canEdit: boolean;
}) {
  const { t } = useTranslation();
  const save = useSaveTransition();
  const update = async (body: Parameters<typeof save.mutateAsync>[0]["body"]) => {
    try {
      await save.mutateAsync({ id: transition.id, body });
      toast.success(t("workflow.saved"));
    } catch (error) {
      failed(error, t("common.unexpectedError"));
    }
  };
  const categories = transition.wo_type_categories ?? [];

  return (
    <tr className="border-t">
      <td className="py-2">{from}</td>
      <td className="py-2">{to}</td>
      <td className="py-2 pr-2">
        {canEdit ? (
          <NativeSelect
            aria-label={t("workflow.permissionOf", { from, to })}
            value={transition.required_permission}
            onChange={(event) =>
              update({
                required_permission: event.target.value as (typeof PERMISSIONS)[number],
              })
            }
          >
            {PERMISSIONS.map((permission) => (
              <NativeSelectOption key={permission} value={permission}>
                {t(`workflow.permissions.${permission.replace("work.", "")}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        ) : (
          t(`workflow.permissions.${transition.required_permission.replace("work.", "")}`)
        )}
      </td>
      <td className="py-2">
        <Checkbox
          aria-label={t("workflow.commentRequiredOf", { from, to })}
          checked={Boolean(transition.comment_required)}
          disabled={!canEdit || save.isPending}
          onCheckedChange={(checked) => update({ comment_required: checked === true })}
        />
      </td>
      <td className="py-2 text-muted-foreground">
        {categories.length === 0 ? t("workflow.allTypes") : categories.join(", ")}
      </td>
    </tr>
  );
}
