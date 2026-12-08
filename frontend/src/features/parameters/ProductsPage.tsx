import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { PageHeader } from "@/components/page/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorMessage } from "@/features/purchasing/messages";
import { useOrgPermission } from "@/lib/auth/permissions";
import { useProducts, useSaveProduct } from "./api";

/** Produits fabriqués (références) : leurs recettes donnent les réglages des machines (lot 18). */
export function ProductsPage() {
  const { t } = useTranslation();
  const { data: rows = [], isPending } = useProducts();
  const canAdd = useOrgPermission("assets.add_product");
  const save = useSaveProduct();
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault();
    try {
      await save.mutateAsync({ code: code.trim(), name: name.trim() });
      setCode("");
      setName("");
      toast.success(t("products.saved"));
    } catch (failure) {
      toast.error(errorMessage(failure, t("common.unexpectedError")));
    }
  }
  return (
    <div className="grid gap-4">
      <PageHeader title={t("products.title")} description={t("products.hint")} />
      {canAdd && (
        <form
          onSubmit={submit}
          className="flex flex-wrap items-end gap-2 rounded-lg border bg-card p-3"
        >
          <Input
            aria-label={t("products.code")}
            placeholder={t("products.code")}
            className="w-40"
            value={code}
            onChange={(event) => setCode(event.target.value)}
          />
          <Input
            aria-label={t("products.name")}
            placeholder={t("products.name")}
            className="w-72"
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <Button type="submit" disabled={!code.trim() || !name.trim() || save.isPending}>
            {t("products.add")}
          </Button>
        </form>
      )}
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : (
        <ul className="grid gap-1 text-sm" aria-label={t("products.title")}>
          {rows.map((row) => (
            <li key={row.id} className="flex items-center gap-2 rounded-md border px-3 py-2">
              <span className="font-mono font-medium">{row.code}</span>
              <span>{row.name}</span>
              {!row.is_active && <Badge variant="outline">{t("products.inactive")}</Badge>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
