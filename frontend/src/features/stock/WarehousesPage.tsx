import { Link } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { PageHeader } from "@/components/page/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { ToggleChip } from "@/features/filters/ToggleChip";
import { formatAmount } from "@/features/kpis/format";
import { isApiError } from "@/lib/api/errors";
import { formatDay } from "@/lib/format";
import { usePermission } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { cn } from "@/lib/utils";
import {
  printBinLabels,
  useBinContents,
  useBins,
  useGenerateBins,
  useSaveWarehouse,
  useWarehouses,
  type Warehouse,
} from "./api";

/** Magasins par site et leurs emplacements codifiés (SPEC 10.3), étiquettes d'emplacements. */
export function WarehousesPage() {
  const { t } = useTranslation();
  const { data: warehouses = [], isPending } = useWarehouses();
  const canEdit = usePermission("inventory.change_warehouse");
  const canAdd = usePermission("inventory.add_warehouse");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const selected = warehouses.find((row) => row.id === selectedId) ?? warehouses[0];

  return (
    <div className="grid gap-4">
      <PageHeader
        title={t("stock.warehouses.title")}
        description={t("stock.warehouses.subtitle")}
        actions={
          canAdd && <Button onClick={() => setCreating(true)}>{t("stock.warehouses.new")}</Button>
        }
      ></PageHeader>
      {isPending ? (
        <p className="text-muted-foreground">{t("common.loading")}</p>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
          <ul aria-label={t("stock.warehouses.title")} className="grid content-start gap-1">
            {warehouses.map((row) => (
              <li key={row.id}>
                <button
                  type="button"
                  onClick={() => setSelectedId(row.id)}
                  className={cn(
                    "flex w-full flex-wrap items-center gap-2 rounded-md border p-2 text-left text-sm",
                    selected?.id === row.id && "border-primary bg-muted/40",
                  )}
                >
                  <span className="font-mono">{row.code}</span>
                  <span>{row.name}</span>
                  <span className="text-muted-foreground">· {row.site_code}</span>
                  {row.is_default && (
                    <Badge variant="outline">{t("stock.warehouses.default")}</Badge>
                  )}
                  {!row.is_active && (
                    <Badge variant="secondary">{t("stock.warehouses.inactive")}</Badge>
                  )}
                  <span className="ml-auto text-xs text-muted-foreground">
                    {t("stock.warehouses.binsCount", { count: row.bins_count })}
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {selected && <BinsPanel warehouse={selected} canEdit={canEdit} />}
        </div>
      )}
      {creating && <WarehouseDialog onClose={() => setCreating(false)} />}
    </div>
  );
}

function BinsPanel({ warehouse, canEdit }: { warehouse: Warehouse; canEdit: boolean }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data } = useBins(warehouse.id);
  const [checked, setChecked] = useState<string[]>([]);
  const [generating, setGenerating] = useState(false);
  const [search, setSearch] = useState("");
  const [onlyFilled, setOnlyFilled] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const bins = data?.results ?? [];
  const visible = bins
    .filter((row) => !search || row.code.toLowerCase().includes(search.trim().toLowerCase()))
    .filter((row) => !onlyFilled || (row.items_count ?? 0) > 0);
  const open = bins.find((row) => row.id === openId) ?? null;

  async function print() {
    try {
      await printBinLabels(checked.length ? checked : bins.map((row) => row.id).slice(0, 100));
    } catch {
      toast.error(t("common.unexpectedError"));
    }
  }

  return (
    <section className="grid content-start gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">
          {t("stock.warehouses.binsOf", { code: warehouse.code })}
        </h2>
        <div className="flex gap-2">
          {canEdit && (
            <Button variant="outline" onClick={() => setGenerating(true)}>
              {t("stock.warehouses.generate")}
            </Button>
          )}
          <Button variant="outline" disabled={bins.length === 0} onClick={print}>
            {t("stock.warehouses.printLabels")}
          </Button>
        </div>
      </div>
      {bins.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("stock.warehouses.noBin")}</p>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-3">
            <Input
              type="search"
              className="h-9 w-48"
              aria-label={t("stock.warehouses.searchBin")}
              placeholder={t("stock.warehouses.searchBin")}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
            <ToggleChip
              label={t("stock.warehouses.onlyFilled")}
              pressed={onlyFilled}
              onChange={setOnlyFilled}
            />
            <span className="text-xs text-muted-foreground">{t("stock.warehouses.clickHint")}</span>
          </div>
          <ul className="grid grid-cols-2 gap-1 text-sm sm:grid-cols-4 lg:grid-cols-6">
            {visible.map((row) => {
              const count = row.items_count ?? 0;
              return (
                <li
                  key={row.id}
                  className={cn(
                    "flex items-center gap-2 rounded border px-2 py-1",
                    openId === row.id && "border-primary bg-primary/5",
                  )}
                >
                  <Checkbox
                    id={`bin-${row.id}`}
                    aria-label={t("stock.warehouses.labelOf", { code: row.code })}
                    checked={checked.includes(row.id)}
                    onCheckedChange={(value) =>
                      setChecked((rows) =>
                        value === true ? [...rows, row.id] : rows.filter((id) => id !== row.id),
                      )
                    }
                  />
                  <button
                    type="button"
                    className="flex flex-1 items-center justify-between gap-1 text-left"
                    aria-label={t("stock.warehouses.contentsOf", { code: row.code })}
                    aria-pressed={openId === row.id}
                    onClick={() => setOpenId(openId === row.id ? null : row.id)}
                  >
                    <span className="font-mono">{row.code}</span>
                    <span
                      className={cn(
                        "rounded-full px-1.5 text-xs tabular-nums",
                        count > 0 ? "bg-primary/10 text-primary" : "text-muted-foreground",
                      )}
                    >
                      {count}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </>
      )}
      {open && (
        <BinContents
          warehouse={warehouse.id}
          bin={open.id}
          code={open.code}
          language={language}
          onClose={() => setOpenId(null)}
        />
      )}
      {generating && <GenerateDialog warehouse={warehouse} onClose={() => setGenerating(false)} />}
    </section>
  );
}

/** Contenu d'un emplacement (bloc 5.2, E65) : articles rangés, quantités, lots. */
function BinContents({
  warehouse,
  bin,
  code,
  language,
  onClose,
}: {
  warehouse: string;
  bin: string;
  code: string;
  language: string;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const { data: rows, isPending } = useBinContents(warehouse, bin);
  const qty = (value: string) => formatAmount(value, language).replace(/,000$/, "");
  const title = t("stock.warehouses.contentsTitle", { code });
  return (
    <section className="grid gap-2 rounded-lg border bg-card p-3" aria-label={title}>
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-medium">{title}</h3>
        <Button size="sm" variant="ghost" onClick={onClose}>
          {t("common.close")}
        </Button>
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : !rows || rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("stock.warehouses.emptyBin")}</p>
      ) : (
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-1 pr-3 font-medium">{t("stock.item")}</th>
              <th className="py-1 pr-3 text-right font-medium">{t("stock.onHand")}</th>
              <th className="py-1 pr-3 text-right font-medium">{t("stock.available")}</th>
              <th className="py-1 font-medium">{t("stock.lots")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.item} className="border-b last:border-0">
                <td className="py-1 pr-3">
                  <Link
                    to="/items/$itemId"
                    params={{ itemId: row.item }}
                    className="underline-offset-4 hover:underline"
                  >
                    {row.item_name}
                  </Link>
                  <span className="block font-mono text-xs text-muted-foreground">
                    {row.item_code}
                  </span>
                </td>
                <td className="py-1 pr-3 text-right tabular-nums">
                  {qty(row.qty_on_hand)} {row.stock_unit}
                </td>
                <td className="py-1 pr-3 text-right tabular-nums">{qty(row.qty_available)}</td>
                <td className="py-1 text-xs text-muted-foreground">
                  {row.lots
                    .map(
                      (lot) =>
                        `${lot.number} (${qty(lot.quantity)}${lot.expires_on ? ` · ${formatDay(lot.expires_on, language)}` : ""})`,
                    )
                    .join(", ")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function GenerateDialog({ warehouse, onClose }: { warehouse: Warehouse; onClose: () => void }) {
  const { t } = useTranslation();
  const generate = useGenerateBins(warehouse.id);
  const [aisles, setAisles] = useState("A-C");
  const [racks, setRacks] = useState("4");
  const [levels, setLevels] = useState("3");
  const [slots, setSlots] = useState("0");
  const [errors, setErrors] = useState<Record<string, string>>({});

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    try {
      const result = await generate.mutateAsync({
        aisles,
        racks: Number(racks),
        levels: Number(levels),
        slots: Number(slots),
      });
      toast.success(t("stock.warehouses.generated", { count: result.created }));
      onClose();
    } catch (error) {
      if (isApiError(error)) {
        setErrors(
          Object.fromEntries(
            Object.entries(error.errors ?? {}).map(([field, messages]) => [
              field,
              String((messages as string[])[0]),
            ]),
          ),
        );
      }
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("stock.warehouses.generate")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <Field id="bins-aisles" label={t("stock.warehouses.aisles")} error={errors.aisles}>
            <Input
              id="bins-aisles"
              value={aisles}
              onChange={(event) => setAisles(event.target.value)}
            />
          </Field>
          <Field id="bins-racks" label={t("stock.warehouses.racks")} error={errors.racks}>
            <Input
              id="bins-racks"
              type="number"
              value={racks}
              onChange={(event) => setRacks(event.target.value)}
            />
          </Field>
          <Field id="bins-levels" label={t("stock.warehouses.levels")} error={errors.levels}>
            <Input
              id="bins-levels"
              type="number"
              value={levels}
              onChange={(event) => setLevels(event.target.value)}
            />
          </Field>
          <Field id="bins-slots" label={t("stock.warehouses.slots")} error={errors.slots}>
            <Input
              id="bins-slots"
              type="number"
              value={slots}
              onChange={(event) => setSlots(event.target.value)}
            />
          </Field>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={generate.isPending}>
              {t("stock.warehouses.generate")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function WarehouseDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const save = useSaveWarehouse();
  const [site, setSite] = useState(me?.sites[0]?.id ?? "");
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [isDefault, setIsDefault] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    try {
      await save.mutateAsync({ body: { site, code, name, is_default: isDefault } });
      toast.success(t("stock.saved"));
      onClose();
    } catch (error) {
      if (isApiError(error)) {
        setErrors(
          Object.fromEntries(
            Object.entries(error.errors ?? {}).map(([field, messages]) => [
              field,
              String((messages as string[])[0]),
            ]),
          ),
        );
      }
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("stock.warehouses.new")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <Field id="warehouse-site" label={t("stock.site")} error={errors.site}>
            <NativeSelect
              id="warehouse-site"
              value={site}
              onChange={(event) => setSite(event.target.value)}
            >
              {(me?.sites ?? []).map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {row.code} · {row.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="warehouse-code" label={t("stock.warehouses.code")} error={errors.code}>
            <Input
              id="warehouse-code"
              value={code}
              onChange={(event) => setCode(event.target.value)}
            />
          </Field>
          <Field id="warehouse-name" label={t("stock.warehouses.name")} error={errors.name}>
            <Input
              id="warehouse-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </Field>
          <div className="flex items-center gap-2">
            <Checkbox
              id="warehouse-default"
              checked={isDefault}
              onCheckedChange={(value) => setIsDefault(value === true)}
            />
            <Label htmlFor="warehouse-default">{t("stock.warehouses.default")}</Label>
          </div>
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
