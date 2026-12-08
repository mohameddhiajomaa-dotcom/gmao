import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { formatValue } from "@/features/monitoring/api";
import { PointDialog, type PointValues } from "@/features/monitoring/PointDialog";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import type { MachineTemplate } from "./api";

type TemplatePoint = components["schemas"]["TemplateMeasurementPoint"];

/** Points de mesure d'un modèle (lot 27.2, E14) : recopiés sur chaque machine créée. */
export function TemplateMeasurementPointsTab({
  template,
  canEdit,
}: {
  template: MachineTemplate;
  canEdit: boolean;
}) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const key = ["machine-templates", template.id, "measurement-points"];
  const { data: rows = [] } = useQuery({
    queryKey: key,
    queryFn: async () => {
      const { data, error } = await api.GET(
        "/api/v1/machine-templates/{template_pk}/measurement-points/",
        { params: { path: { template_pk: template.id } } },
      );
      if (error || !data) throw error ?? new Error("Points indisponibles");
      return data;
    },
  });
  const save = useMutation({
    mutationFn: async ({ id, values }: { id?: string; values: PointValues }) => {
      const { data, error } = id
        ? await api.PATCH("/api/v1/machine-templates/{template_pk}/measurement-points/{id}/", {
            params: { path: { template_pk: template.id, id } },
            body: values,
          })
        : await api.POST("/api/v1/machine-templates/{template_pk}/measurement-points/", {
            params: { path: { template_pk: template.id } },
            body: values,
          });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });
  const [editing, setEditing] = useState<TemplatePoint | "new" | null>(null);
  const editable = canEdit && template.status === "DRAFT";
  const number = (value: string | null | undefined) =>
    value == null ? "—" : formatValue(value, i18n.language);
  return (
    <div className="grid gap-3">
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">{t("templates.points.help")}</p>
        {editable && <Button onClick={() => setEditing("new")}>{t("templates.points.add")}</Button>}
      </div>
      <table className="w-full text-sm" aria-label={t("templates.points.title")}>
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            <th className="py-2 pr-3 font-medium">{t("monitoring.point.code")}</th>
            <th className="py-2 pr-3 font-medium">{t("monitoring.point.name")}</th>
            <th className="py-2 pr-3 font-medium">{t("monitoring.point.type")}</th>
            <th className="py-2 pr-3 font-medium">{t("templates.points.warning")}</th>
            <th className="py-2 pr-3 font-medium">{t("templates.points.alarm")}</th>
            <th className="py-2 pr-3 font-medium">{t("monitoring.point.action")}</th>
            <th className="py-2" />
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} aria-label={`${row.code} ${row.name}`} className="border-b">
              <td className="py-2 pr-3 font-medium">{row.code}</td>
              <td className="py-2 pr-3">{row.name}</td>
              <td className="py-2 pr-3">{row.measure_type_label}</td>
              <td className="py-2 pr-3">
                {number(row.warning_low)} – {number(row.warning_high)} {row.unit_code ?? ""}
              </td>
              <td className="py-2 pr-3">
                {number(row.alarm_low)} – {number(row.alarm_high)} {row.unit_code ?? ""}
              </td>
              <td className="py-2 pr-3">{t(`monitoring.point.actions.${row.alarm_action}`)}</td>
              <td className="py-2 text-right">
                {editable && (
                  <Button size="sm" variant="ghost" onClick={() => setEditing(row)}>
                    {t("common.edit")}
                  </Button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {editing && (
        <PointDialog
          point={editing === "new" ? null : editing}
          withTag={false}
          onSave={(values) =>
            save.mutateAsync({ id: editing === "new" ? undefined : editing.id, values })
          }
          onClose={() => setEditing(null)}
        />
      )}
    </div>
  );
}
