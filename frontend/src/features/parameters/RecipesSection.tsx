import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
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
import { errorMessage } from "@/features/purchasing/messages";
import { usePermission } from "@/lib/auth/permissions";
import {
  useActivateRecipe,
  useCreateRecipe,
  useProducts,
  useRecipes,
  useSetRecipeValues,
  type MachineParameter,
  type Recipe,
} from "./api";
import { num, tolerance } from "./format";

/** Recettes : matrice produits × paramètres (révision active, et brouillons), lot 18. */
export function RecipesSection({
  assetId,
  siteId,
  parameters,
}: {
  assetId: string;
  siteId: string;
  parameters: MachineParameter[];
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: recipes = [] } = useRecipes(assetId);
  const canAdd = usePermission("assets.add_recipe", siteId);
  const canChange = usePermission("assets.change_recipe", siteId);
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<Recipe | null>(null);
  const [activating, setActivating] = useState<Recipe | null>(null);
  const shown = recipes.filter((row) => row.status !== "ARCHIVED");

  return (
    <section className="grid gap-3" aria-labelledby="recipes-title">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="grid gap-0.5">
          <h2 id="recipes-title" className="text-lg font-semibold">
            {t("recipes.title")}
          </h2>
          <p className="text-sm text-muted-foreground">{t("recipes.hint")}</p>
        </div>
        {canAdd && parameters.length > 0 && (
          <Button size="sm" variant="outline" onClick={() => setCreating(true)}>
            {t("recipes.add")}
          </Button>
        )}
      </div>
      {shown.length === 0 ? (
        <p className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
          {t("recipes.empty")}
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full text-sm" aria-label={t("recipes.title")}>
            <thead className="bg-muted/40">
              <tr className="text-left text-muted-foreground">
                <th className="px-3 py-2 font-medium">{t("recipes.product")}</th>
                {parameters.map((parameter) => (
                  <th key={parameter.id} className="px-3 py-2 text-right font-medium">
                    {parameter.name}
                    {parameter.unit_code && (
                      <span className="block text-xs font-normal">{parameter.unit_code}</span>
                    )}
                  </th>
                ))}
                <th className="px-3 py-2" />
              </tr>
              <tr className="border-t text-xs text-muted-foreground">
                <td className="px-3 py-1 italic">{t("recipes.base")}</td>
                {parameters.map((parameter) => (
                  <td key={parameter.id} className="px-3 py-1 text-right tabular-nums">
                    {num(parameter.nominal_value, language)}
                  </td>
                ))}
                <td />
              </tr>
            </thead>
            <tbody>
              {shown.map((recipe) => {
                const values = new Map(recipe.values.map((row) => [row.parameter, row]));
                return (
                  <tr key={recipe.id} className="border-t">
                    <td className="px-3 py-2">
                      <span className="flex flex-wrap items-center gap-1.5">
                        <span className="font-medium">{recipe.product_name}</span>
                        <Badge variant={recipe.status === "ACTIVE" ? "default" : "outline"}>
                          {t(`recipes.status.${recipe.status}`)} ·{" "}
                          {t("recipes.revision", { n: recipe.revision })}
                        </Badge>
                      </span>
                      <span className="font-mono text-xs text-muted-foreground">
                        {recipe.product_code}
                      </span>
                    </td>
                    {parameters.map((parameter) => {
                      const value = values.get(parameter.id);
                      const differs =
                        value && Number(value.nominal_value) !== Number(parameter.nominal_value);
                      return (
                        <td key={parameter.id} className="px-3 py-2 text-right tabular-nums">
                          {value ? (
                            <span className="grid leading-tight">
                              <span className={differs ? "font-semibold" : undefined}>
                                {num(value.nominal_value, language)}
                              </span>
                              <span className="text-xs text-muted-foreground">
                                {tolerance(value, language)}
                              </span>
                            </span>
                          ) : (
                            "—"
                          )}
                        </td>
                      );
                    })}
                    <td className="px-3 py-2 text-right whitespace-nowrap">
                      {recipe.status === "DRAFT" && canChange && (
                        <span className="flex justify-end gap-1">
                          <Button size="sm" variant="ghost" onClick={() => setEditing(recipe)}>
                            {t("common.edit")}
                          </Button>
                          <Button size="sm" onClick={() => setActivating(recipe)}>
                            {t("recipes.activate")}
                          </Button>
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {creating && (
        <CreateDialog assetId={assetId} recipes={recipes} onClose={() => setCreating(false)} />
      )}
      {editing && (
        <ValuesDialog recipe={editing} parameters={parameters} onClose={() => setEditing(null)} />
      )}
      {activating && (
        <ActivateDialog
          recipe={activating}
          parameters={parameters}
          onClose={() => setActivating(null)}
        />
      )}
    </section>
  );
}

function CreateDialog({
  assetId,
  recipes,
  onClose,
}: {
  assetId: string;
  recipes: Recipe[];
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const { data: products = [] } = useProducts();
  const create = useCreateRecipe();
  const drafts = new Set(recipes.filter((row) => row.status === "DRAFT").map((row) => row.product));
  const [product, setProduct] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault();
    try {
      await create.mutateAsync({ asset: assetId, product });
      toast.success(t("recipes.created"));
      onClose();
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    }
  }
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("recipes.add")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={submit} className="grid gap-3">
          <p className="text-sm text-muted-foreground">{t("recipes.createHint")}</p>
          <Field id="recipe-product" label={t("recipes.product")}>
            <NativeSelect
              id="recipe-product"
              className="w-full"
              value={product}
              onChange={(event) => setProduct(event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {products
                .filter((row) => row.is_active && !drafts.has(row.id))
                .map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {row.code} · {row.name}
                  </NativeSelectOption>
                ))}
            </NativeSelect>
          </Field>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={!product || create.isPending}>
              {t("common.create")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ValuesDialog({
  recipe,
  parameters,
  onClose,
}: {
  recipe: Recipe;
  parameters: MachineParameter[];
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const save = useSetRecipeValues();
  const initial = new Map(recipe.values.map((row) => [row.parameter, row]));
  const [rows, setRows] = useState(
    parameters.map((parameter) => {
      const value = initial.get(parameter.id);
      return {
        parameter,
        nominal: String(Number(value?.nominal_value ?? parameter.nominal_value)),
        min: value?.min_value != null ? String(Number(value.min_value)) : "",
        max: value?.max_value != null ? String(Number(value.max_value)) : "",
      };
    }),
  );
  const [error, setError] = useState<string | null>(null);
  const decimal = (value: string) => (value.trim() ? value.trim().replace(",", ".") : null);
  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await save.mutateAsync({
        id: recipe.id,
        values: rows.map((row) => ({
          parameter: row.parameter.id,
          nominal_value: decimal(row.nominal) ?? "0",
          min_value: decimal(row.min),
          max_value: decimal(row.max),
        })),
      });
      toast.success(t("recipes.saved"));
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }
  const update = (index: number, patch: Partial<(typeof rows)[number]>) =>
    setRows((current) => current.map((row, at) => (at === index ? { ...row, ...patch } : row)));
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>
            {t("recipes.editTitle", { product: recipe.product_name, n: recipe.revision })}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={submit} className="grid gap-3">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="py-1 pr-2 font-medium">{t("parameters.parameter")}</th>
                <th className="py-1 pr-2 font-medium">{t("parameters.nominal")}</th>
                <th className="py-1 pr-2 font-medium">{t("parameters.min")}</th>
                <th className="py-1 font-medium">{t("parameters.max")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={row.parameter.id} className="border-b">
                  <td className="py-1 pr-2">
                    {row.parameter.name}
                    {row.parameter.is_critical && (
                      <Badge variant="destructive" className="ml-1">
                        {t("parameters.critical")}
                      </Badge>
                    )}
                  </td>
                  {(["nominal", "min", "max"] as const).map((name) => (
                    <td key={name} className="py-1 pr-2">
                      <Input
                        aria-label={`${t(`parameters.${name === "nominal" ? "nominal" : name}`)} · ${row.parameter.code}`}
                        inputMode="decimal"
                        className="h-8 w-24"
                        value={row[name]}
                        onChange={(event) => update(index, { [name]: event.target.value })}
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={save.isPending}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ActivateDialog({
  recipe,
  parameters,
  onClose,
}: {
  recipe: Recipe;
  parameters: MachineParameter[];
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const activate = useActivateRecipe();
  const [reason, setReason] = useState("");
  const critical = parameters.some((row) => row.is_critical);
  async function submit(event: FormEvent) {
    event.preventDefault();
    try {
      await activate.mutateAsync({ id: recipe.id, reason });
      toast.success(t("recipes.activated"));
      onClose();
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    }
  }
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {t("recipes.activateTitle", { product: recipe.product_name, n: recipe.revision })}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={submit} className="grid gap-3">
          <p className="text-sm text-muted-foreground">
            {critical ? t("recipes.activateCritical") : t("recipes.activateHint")}
          </p>
          <Field id="recipe-reason" label={t("parameters.reason")}>
            <Textarea
              id="recipe-reason"
              rows={3}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </Field>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={activate.isPending}>
              {t("recipes.activate")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
