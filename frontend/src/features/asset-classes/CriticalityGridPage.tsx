import { zodResolver } from "@hookform/resolvers/zod";
import type { TFunction } from "i18next";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { z } from "zod";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { applyFieldErrors } from "@/lib/api/errors";
import { useOrgPermission } from "@/lib/auth/permissions";
import { useCriticalityGrid, useSaveCriticalityGrid, type CriticalityGrid } from "./api";

const DECIMAL = /^\d([.,]\d{1,2})?$/;

function makeSchema(t: TFunction, codes: string[]) {
  const weight = z
    .string()
    .trim()
    .regex(/^(10|\d)$/, t("criticality.weightFormat"));
  const threshold = z.string().trim().regex(DECIMAL, t("criticality.thresholdFormat"));
  return z
    .object({
      weights: z.object(Object.fromEntries(codes.map((code) => [code, weight]))),
      threshold_a: threshold,
      threshold_b: threshold,
    })
    .superRefine((values, context) => {
      const total = Object.values(values.weights).reduce((sum, v) => sum + Number(v || 0), 0);
      if (total === 0) {
        context.addIssue({
          code: "custom",
          path: ["weights"],
          message: t("criticality.weightsRequired"),
        });
      }
      const a = Number(values.threshold_a.replace(",", "."));
      const b = Number(values.threshold_b.replace(",", "."));
      if (!(1 <= b && b < a && a <= 4)) {
        context.addIssue({
          code: "custom",
          path: ["threshold_a"],
          message: t("criticality.thresholds"),
        });
      }
    });
}

type FormValues = { weights: Record<string, string>; threshold_a: string; threshold_b: string };

/** Grille de criticité : poids des cinq critères de SPEC 2.1 et seuils des classes A et B. */
export function CriticalityGridPage() {
  const { t } = useTranslation();
  const { data: grid } = useCriticalityGrid();
  if (!grid) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  return <GridForm key={grid.updated_at} grid={grid} />;
}

function GridForm({ grid }: { grid: CriticalityGrid }) {
  const { t } = useTranslation();
  const canEdit = useOrgPermission("assets.change_criticalitygrid");
  const save = useSaveCriticalityGrid();
  const [formError, setFormError] = useState<string | null>(null);
  const codes = grid.criteria.map((criterion) => criterion.code);
  const form = useForm<FormValues>({
    resolver: zodResolver(makeSchema(t, codes)),
    defaultValues: {
      weights: Object.fromEntries(grid.criteria.map((c) => [c.code, String(c.weight)])),
      threshold_a: grid.threshold_a,
      threshold_b: grid.threshold_b,
    },
  });
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;
  const weightsError = (errors.weights as { message?: string } | undefined)?.message;

  async function onSubmit(values: FormValues) {
    setFormError(null);
    const decimal = (raw: string) => Number(raw.replace(",", ".")).toFixed(2);
    try {
      await save.mutateAsync({
        weights: Object.fromEntries(codes.map((code) => [code, Number(values.weights[code])])),
        threshold_a: decimal(values.threshold_a),
        threshold_b: decimal(values.threshold_b),
      });
      toast.success(t("criticality.saved"));
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <div className="grid max-w-3xl gap-4">
      <h1 className="text-2xl font-semibold">{t("criticality.title")}</h1>
      <p className="text-sm text-muted-foreground">
        {t("criticality.formula", { a: grid.threshold_a, b: grid.threshold_b })}
      </p>
      <Card>
        <CardContent className="pt-6">
          <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-6">
            <fieldset className="grid gap-3" disabled={!canEdit}>
              <legend className="mb-2 font-medium">{t("criticality.weights")}</legend>
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
                {grid.criteria.map((criterion) => (
                  <Field
                    key={criterion.code}
                    id={`weight-${criterion.code}`}
                    label={criterion.label}
                    error={errors.weights?.[criterion.code]?.message}
                  >
                    <Input
                      id={`weight-${criterion.code}`}
                      inputMode="numeric"
                      {...register(`weights.${criterion.code}`)}
                    />
                  </Field>
                ))}
              </div>
              {weightsError && <p className="text-sm text-destructive">{weightsError}</p>}
            </fieldset>
            <fieldset className="grid grid-cols-2 gap-4" disabled={!canEdit}>
              <Field
                id="threshold-a"
                label={t("criticality.thresholdA")}
                error={errors.threshold_a?.message}
              >
                <Input id="threshold-a" inputMode="decimal" {...register("threshold_a")} />
              </Field>
              <Field
                id="threshold-b"
                label={t("criticality.thresholdB")}
                error={errors.threshold_b?.message}
              >
                <Input id="threshold-b" inputMode="decimal" {...register("threshold_b")} />
              </Field>
            </fieldset>
            {formError && (
              <p role="alert" className="text-sm text-destructive">
                {formError}
              </p>
            )}
            {canEdit && (
              <div>
                <Button type="submit" disabled={isSubmitting}>
                  {t("common.save")}
                </Button>
              </div>
            )}
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
