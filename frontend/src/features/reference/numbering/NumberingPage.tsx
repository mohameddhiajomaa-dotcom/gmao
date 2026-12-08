import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { z } from "zod";
import { DataTable } from "@/components/data-table/DataTable";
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
import { api } from "@/lib/api/client";
import { resetPolicyEnumValues, type components } from "@/lib/api/schema";
import { applyFieldErrors } from "@/lib/api/errors";
import { useOrgPermission } from "@/lib/auth/permissions";

type Sequence = components["schemas"]["NumberingSequence"];
type SequenceInput = components["schemas"]["PatchedNumberingSequenceRequest"];

const KEY = ["numbering-sequences"];

function useSequences() {
  return useQuery({
    queryKey: KEY,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/numbering-sequences/", {
        params: { query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? new Error("Numérotation indisponible");
      return data.results;
    },
  });
}

function useSaveSequence() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id: string; body: SequenceInput }) => {
      const { data, error } = await api.PATCH("/api/v1/numbering-sequences/{id}/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
}

export function NumberingPage() {
  const { t } = useTranslation();
  const { data, isPending } = useSequences();
  const [editing, setEditing] = useState<Sequence | null>(null);
  const canEdit = useOrgPermission("core.change_numberingsequence");

  const columns: ColumnDef<Sequence>[] = [
    {
      accessorKey: "object_label",
      header: t("numbering.object"),
      cell: ({ row }) =>
        row.original.scope_key
          ? `${row.original.object_label} (${row.original.scope_key})`
          : row.original.object_label,
    },
    {
      accessorKey: "pattern",
      header: t("numbering.pattern"),
      cell: (info) => <span className="font-mono">{info.getValue<string>()}</span>,
    },
    {
      accessorKey: "reset_policy",
      header: t("numbering.resetPolicy"),
      cell: (info) => t(`numbering.policies.${info.getValue<string>()}`),
    },
    { accessorKey: "next_value", header: t("numbering.nextValue") },
    {
      accessorKey: "preview",
      header: t("numbering.preview"),
      cell: (info) => <span className="font-mono">{info.getValue<string>()}</span>,
    },
    {
      id: "actions",
      header: "",
      cell: ({ row }) =>
        canEdit && (
          <div className="flex justify-end">
            <Button size="sm" variant="outline" onClick={() => setEditing(row.original)}>
              {t("common.edit")}
            </Button>
          </div>
        ),
    },
  ];

  return (
    <div className="grid gap-4">
      <div>
        <h1 className="text-2xl font-semibold">{t("numbering.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("numbering.subtitle")}</p>
      </div>
      <DataTable
        columns={columns}
        data={data}
        isPending={isPending}
        emptyLabel={t("numbering.empty")}
      />
      {editing && (
        <SequenceFormDialog
          key={editing.id}
          sequence={editing}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
    </div>
  );
}

type DialogProps = { sequence: Sequence; onOpenChange: (open: boolean) => void };

function SequenceFormDialog({ sequence, onOpenChange }: DialogProps) {
  const { t } = useTranslation();
  const save = useSaveSequence();
  const schema = useMemo(
    () =>
      z.object({
        pattern: z.string().trim().min(1, t("validation.required")).max(100),
        reset_policy: z.enum(resetPolicyEnumValues),
        next_value: z.string().regex(/^[1-9]\d*$/, t("validation.positiveInteger")),
      }),
    [t],
  );
  type Values = z.infer<typeof schema>;
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      pattern: sequence.pattern,
      reset_policy: sequence.reset_policy ?? "NEVER",
      next_value: String(sequence.next_value ?? 1),
    },
  });
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: Values) {
    setFormError(null);
    try {
      await save.mutateAsync({
        id: sequence.id,
        body: { ...values, next_value: Number(values.next_value) },
      });
      toast.success(t("numbering.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {t("numbering.editTitle")} — {sequence.object_label}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <Field
            id="sequence-pattern"
            label={t("numbering.pattern")}
            hint={t("numbering.tokens")}
            error={errors.pattern?.message}
          >
            <Input id="sequence-pattern" className="font-mono" {...register("pattern")} />
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field
              id="sequence-policy"
              label={t("numbering.resetPolicy")}
              error={errors.reset_policy?.message}
            >
              <NativeSelect id="sequence-policy" className="w-full" {...register("reset_policy")}>
                {resetPolicyEnumValues.map((policy) => (
                  <NativeSelectOption key={policy} value={policy}>
                    {t(`numbering.policies.${policy}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field
              id="sequence-next"
              label={t("numbering.nextValue")}
              error={errors.next_value?.message}
            >
              <Input id="sequence-next" inputMode="numeric" {...register("next_value")} />
            </Field>
          </div>
          {formError && (
            <p role="alert" className="text-sm text-destructive">
              {formError}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={isSubmitting}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
