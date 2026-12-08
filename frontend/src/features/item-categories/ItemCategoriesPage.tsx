import { Link } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Field } from "@/components/form/Field";
import { PageHeader } from "@/components/page/PageHeader";
import { SearchTree } from "@/components/tree/SearchTree";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  AttributesEditor,
  AttributesTable,
  type CodeRule,
} from "@/features/asset-classes/AttributesEditor";
import { HistoryList } from "@/features/audit/HistoryList";
import { encodeTree } from "@/features/filters/url";
import { useItems } from "@/features/items/api";
import { isApiError } from "@/lib/api/errors";
import { useOrgPermission } from "@/lib/auth/permissions";
import {
  previewDesignation,
  useCategoryAttributeActions,
  useDeleteItemCategory,
  useItemCategories,
  useItemCategory,
  type ItemCategory,
} from "./api";
import { ItemCategoryFormDialog } from "./ItemCategoryFormDialog";

/** Familles et sous-familles d'articles : caractéristiques et gabarit de désignation. Bloc 5.3
 * (E66) : arbre repliable avec recherche et nombre d'articles, fiche en onglets. */
export function ItemCategoriesPage() {
  const { t } = useTranslation();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const canAdd = useOrgPermission("inventory.add_itemcategory");
  const [creating, setCreating] = useState(false);
  return (
    <div className="grid gap-4">
      <PageHeader
        title={t("itemCategories.title")}
        description={t("itemCategories.subtitle")}
        actions={
          canAdd && (
            <Button onClick={() => setCreating(true)}>{t("itemCategories.newFamily")}</Button>
          )
        }
      />
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(18rem,1fr)_2fr]">
        <CategoryList selectedId={selectedId} onSelect={setSelectedId} />
        {selectedId ? (
          <CategoryDetail key={selectedId} id={selectedId} onSelect={setSelectedId} />
        ) : (
          <p className="rounded-lg border border-dashed p-6 text-sm text-muted-foreground">
            {t("itemCategories.selectHint")}
          </p>
        )}
      </div>
      {creating && (
        <ItemCategoryFormDialog
          onOpenChange={setCreating}
          onSaved={(saved) => setSelectedId(saved.id)}
        />
      )}
    </div>
  );
}

function CategoryList({
  selectedId,
  onSelect,
}: {
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const { t } = useTranslation();
  const { data = [], isPending } = useItemCategories();
  return (
    <Card>
      <CardContent className="grid gap-3 pt-4">
        {isPending ? (
          <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
        ) : data.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("itemCategories.empty")}</p>
        ) : (
          <SearchTree
            label={t("itemCategories.title")}
            searchLabel={t("itemCategories.search")}
            selectedId={selectedId}
            onSelect={(node) => onSelect(node.id)}
            initialDepth={1}
            nodes={data.map((category) => ({
              id: category.id,
              parent: category.parent ?? null,
              name: `${category.full_code} · ${category.name}`,
              text: `${category.full_code} ${category.name}`,
              label: (
                <span className={category.parent ? undefined : "font-medium"}>
                  {`${category.full_code} · ${category.name}`}
                </span>
              ),
              count: category.items_count ?? 0,
              data: category,
            }))}
          />
        )}
      </CardContent>
    </Card>
  );
}

type Dialog = "edit" | "child" | "delete" | null;

function CategoryDetail({ id, onSelect }: { id: string; onSelect: (id: string | null) => void }) {
  const { t } = useTranslation();
  const { data: category } = useItemCategory(id);
  const canAdd = useOrgPermission("inventory.add_itemcategory");
  const canEdit = useOrgPermission("inventory.change_itemcategory");
  const canDelete = useOrgPermission("inventory.delete_itemcategory");
  const remove = useDeleteItemCategory();
  const attributeActions = useCategoryAttributeActions(id);
  const [dialog, setDialog] = useState<Dialog>(null);
  if (!category) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  const isFamily = !category.parent;
  const close = (open: boolean) => {
    if (!open) setDialog(null);
  };
  const codeRule: CodeRule = {
    pattern: /^[A-Za-z][A-Za-z0-9_]{0,39}$/,
    hint: t("itemCategories.attributeCodeHint"),
    format: t("itemCategories.attributeCodeFormat"),
  };
  const attributesCount = category.inherited_attributes.length + category.attributes.length;

  async function handleDelete() {
    try {
      await remove.mutateAsync(id);
      toast.success(t("itemCategories.deleted"));
      onSelect(null);
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <Card>
      <CardContent className="grid gap-4 pt-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="grid gap-1">
            <h2 className="text-xl font-semibold">{category.name}</h2>
            <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              <span className="font-mono">{category.full_code}</span>
              <Badge variant="outline">
                {isFamily ? t("itemCategories.family") : t("itemCategories.subFamily")}
              </Badge>
              {category.technical_family && (
                <span>{t(`itemCategories.technicalFamilies.${category.technical_family}`)}</span>
              )}
              <span>{t("itemCategories.itemsCount", { count: category.items_count ?? 0 })}</span>
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {canAdd && isFamily && (
              <Button variant="outline" onClick={() => setDialog("child")}>
                {t("itemCategories.addSubFamily")}
              </Button>
            )}
            {canEdit && (
              <Button variant="outline" onClick={() => setDialog("edit")}>
                {t("common.edit")}
              </Button>
            )}
            {canDelete && (
              <Button variant="ghost" onClick={() => setDialog("delete")}>
                {t("common.delete")}
              </Button>
            )}
          </div>
        </div>
        <Tabs defaultValue="general">
          <TabsList className="flex-wrap">
            <TabsTrigger value="general">{t("itemCategories.tabs.general")}</TabsTrigger>
            <TabsTrigger value="attributes">
              {t("itemCategories.tabs.attributes", { count: attributesCount })}
            </TabsTrigger>
            <TabsTrigger value="items">
              {t("itemCategories.tabs.items", { count: category.items_count ?? 0 })}
            </TabsTrigger>
            <TabsTrigger value="history">{t("itemCategories.tabs.history")}</TabsTrigger>
          </TabsList>
          <TabsContent value="general" className="pt-4">
            <TemplatePreview category={category} />
          </TabsContent>
          <TabsContent value="attributes" className="grid gap-4 pt-4">
            {category.inherited_attributes.length > 0 && (
              <section className="grid gap-2" aria-labelledby="inherited-attributes">
                <h3 id="inherited-attributes" className="font-medium">
                  {t("itemCategories.inheritedAttributes")}
                </h3>
                <AttributesTable attributes={category.inherited_attributes} withDesignation />
              </section>
            )}
            <AttributesEditor
              attributes={category.attributes}
              canEdit={canEdit}
              actions={attributeActions}
              withDesignation
              codeRule={codeRule}
              deleteDescription={t("itemCategories.deleteAttributeDescription")}
            />
          </TabsContent>
          <TabsContent value="items" className="pt-4">
            <CategoryItems category={category} />
          </TabsContent>
          <TabsContent value="history" className="pt-4">
            <HistoryList resource="item-categories" id={category.id} />
          </TabsContent>
        </Tabs>
      </CardContent>
      {dialog === "edit" && <ItemCategoryFormDialog category={category} onOpenChange={close} />}
      {dialog === "child" && (
        <ItemCategoryFormDialog
          parent={category}
          onOpenChange={close}
          onSaved={(saved) => onSelect(saved.id)}
        />
      )}
      <ConfirmDialog
        open={dialog === "delete"}
        onOpenChange={close}
        title={t("itemCategories.deleteTitle", { name: category.name })}
        description={t("itemCategories.deleteDescription")}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </Card>
  );
}

/** Les 20 premiers articles de la famille et un lien vers la liste filtrée (bloc 5.3). */
function CategoryItems({ category }: { category: ItemCategory }) {
  const { t } = useTranslation();
  const tree = {
    op: "and" as const,
    rules: [{ field: "category", operator: "in", value: [category.id] }],
  };
  const where = JSON.stringify(tree);
  const { data, isPending } = useItems({ page: 1, search: "", where });
  const rows = data?.results ?? [];
  if (isPending) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  if (rows.length === 0)
    return <p className="text-sm text-muted-foreground">{t("itemCategories.noItem")}</p>;
  return (
    <div className="grid gap-2">
      <ul className="grid gap-1 text-sm">
        {rows.slice(0, 20).map((item) => (
          <li key={item.id} className="flex flex-wrap items-center gap-2">
            <Link
              to="/items/$itemId"
              params={{ itemId: item.id }}
              className="underline-offset-4 hover:underline"
            >
              {item.name}
            </Link>
            <span className="font-mono text-xs text-muted-foreground">{item.code}</span>
          </li>
        ))}
      </ul>
      <a
        href={`/items?f=${encodeTree(tree)}`}
        className="text-sm text-primary underline-offset-4 hover:underline"
      >
        {t("itemCategories.seeAllItems", { count: data?.count ?? rows.length })}
      </a>
    </div>
  );
}

/** Gabarit de désignation et aperçu : des valeurs d'exemple, la désignation calculée par l'API. */
function TemplatePreview({ category }: { category: ItemCategory }) {
  const { t } = useTranslation();
  const attributes = [...category.inherited_attributes, ...category.attributes];
  const [values, setValues] = useState<Record<string, string>>({});
  const [designation, setDesignation] = useState<string | null>(null);

  async function onPreview(event: FormEvent) {
    event.preventDefault();
    const filled = Object.fromEntries(Object.entries(values).filter(([, value]) => value.trim()));
    try {
      setDesignation(await previewDesignation(category.id, filled));
    } catch {
      toast.error(t("common.unexpectedError"));
    }
  }

  return (
    <section className="grid gap-2 rounded-md border p-3" aria-labelledby="designation-template">
      <h3 id="designation-template" className="font-medium">
        {t("itemCategories.template")}
      </h3>
      <p className="font-mono text-sm">
        {category.designation_template || t("itemCategories.noTemplate")}
      </p>
      {attributes.length > 0 && (
        <form onSubmit={onPreview} className="grid gap-3">
          <div className="grid gap-3 sm:grid-cols-2">
            {attributes.map((attribute) => (
              <Field key={attribute.id} id={`preview-${attribute.code}`} label={attribute.label}>
                <Input
                  id={`preview-${attribute.code}`}
                  value={values[attribute.code] ?? ""}
                  onChange={(event) =>
                    setValues((current) => ({ ...current, [attribute.code]: event.target.value }))
                  }
                />
              </Field>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" variant="outline" size="sm">
              {t("itemCategories.preview")}
            </Button>
            {designation !== null && (
              <output className="text-sm font-medium" aria-live="polite">
                {designation}
              </output>
            )}
          </div>
        </form>
      )}
    </section>
  );
}
