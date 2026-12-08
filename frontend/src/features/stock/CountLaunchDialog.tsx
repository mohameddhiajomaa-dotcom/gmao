import { useNavigate } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useItemCategories } from "@/features/item-categories/api";
import { ItemPicker, type ItemOption } from "@/features/items/ItemPicker";
import { isApiError } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useBins, useWarehouses } from "./api";
import {
  useCountPreview,
  useCreateCount,
  type CountSelection,
  type StockCountInput,
  type StockCountMode,
} from "./counts-api";

const MODES: StockCountMode[] = ["CYCLE", "ANNUAL", "ON_DEMAND"];
const CLASSES = ["A", "B", "C"] as const;
const FSN = ["F", "S", "N"] as const;

function toggle<T>(list: T[], value: T, on: boolean): T[] {
  return on ? [...list, value] : list.filter((entry) => entry !== value);
}

/** Lancer un inventaire : tournant (articles dus), annuel (tout le magasin) ou à la demande
 * (articles, famille, emplacement, classe, segment, FSN) ; aperçu du nombre de lignes. */
export function CountLaunchDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const { data: warehouses = [] } = useWarehouses();
  const { data: categories = [] } = useItemCategories();
  const [warehouse, setWarehouse] = useState("");
  const [plannedOn, setPlannedOn] = useState("");
  const [mode, setMode] = useState<StockCountMode>("CYCLE");
  const [items, setItems] = useState<ItemOption[]>([]);
  const [category, setCategory] = useState("");
  const [bin, setBin] = useState("");
  const [importance, setImportance] = useState<string[]>([]);
  const [segments, setSegments] = useState("");
  const [fsn, setFsn] = useState<string[]>([]);
  const { data: bins } = useBins(mode === "ON_DEMAND" ? warehouse : null);
  const create = useCreateCount();
  const allowed = warehouses.filter((row) => hasPerm(me, "inventory.add_stockcount", row.site));

  const body = useMemo<StockCountInput | null>(() => {
    if (!warehouse) return null;
    const selection: CountSelection = {};
    if (mode === "ON_DEMAND") {
      if (items.length) selection.items = items.map((item) => item.id);
      if (category) selection.categories = [category];
      if (bin) selection.bins = [bin];
      if (importance.length) selection.importance = importance as CountSelection["importance"];
      const codes = segments
        .split(/[\s,;]+/)
        .map((code) => code.trim().toUpperCase())
        .filter(Boolean);
      if (codes.length) selection.segments = codes;
      if (fsn.length) selection.fsn = fsn as CountSelection["fsn"];
    }
    return {
      warehouse,
      mode,
      ...(plannedOn ? { planned_on: plannedOn } : {}),
      ...(mode === "ON_DEMAND" ? { selection } : {}),
    };
  }, [warehouse, mode, plannedOn, items, category, bin, importance, segments, fsn]);
  const preview = useCountPreview(body);
  const previewError = isApiError(preview.error) ? preview.error.detail : null;

  async function launch() {
    if (!body) return;
    try {
      const count = await create.mutateAsync(body);
      toast.success(t("counts.created", { code: count.code }));
      onClose();
      void navigate({ to: "/stock/counts/$countId", params: { countId: count.id } });
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{t("counts.launch")}</DialogTitle>
          <DialogDescription>{t("counts.launchHelp")}</DialogDescription>
        </DialogHeader>
        <div className="grid gap-4">
          <div className="grid gap-1">
            <Label htmlFor="count-warehouse">{t("stock.warehouse")}</Label>
            <NativeSelect
              id="count-warehouse"
              value={warehouse}
              onChange={(event) => {
                setWarehouse(event.target.value);
                setBin("");
              }}
            >
              <NativeSelectOption value="">{t("counts.choose")}</NativeSelectOption>
              {allowed.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {row.code} · {row.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </div>
          <div className="grid gap-1">
            <Label htmlFor="count-mode">{t("counts.mode")}</Label>
            <NativeSelect
              id="count-mode"
              value={mode}
              onChange={(event) => setMode(event.target.value as StockCountMode)}
            >
              {MODES.map((value) => (
                <NativeSelectOption key={value} value={value}>
                  {t(`counts.modes.${value}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
            <p className="text-xs text-muted-foreground">{t(`counts.modeHelp.${mode}`)}</p>
          </div>
          <div className="grid gap-1">
            <Label htmlFor="count-planned">{t("counts.plannedOn")}</Label>
            <Input
              id="count-planned"
              type="date"
              value={plannedOn}
              onChange={(event) => setPlannedOn(event.target.value)}
            />
          </div>
          {mode === "ON_DEMAND" && (
            <fieldset className="grid gap-3 rounded-md border p-3">
              <legend className="px-1 text-sm font-medium">{t("counts.selection")}</legend>
              <div className="grid gap-1">
                <ItemPicker
                  id="count-item"
                  label={t("counts.items")}
                  value={null}
                  onChange={(item) => {
                    if (item && !items.some((entry) => entry.id === item.id)) {
                      setItems([...items, item]);
                    }
                  }}
                />
                {items.length > 0 && (
                  <ul className="flex flex-wrap gap-1 text-sm">
                    {items.map((item) => (
                      <li key={item.id} className="flex items-center gap-1 rounded border px-2">
                        <span className="font-mono">{item.code}</span>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          aria-label={t("counts.removeItem", { code: item.code })}
                          onClick={() => setItems(items.filter((entry) => entry.id !== item.id))}
                        >
                          ×
                        </Button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <div className="grid gap-1">
                <Label htmlFor="count-category">{t("counts.category")}</Label>
                <NativeSelect
                  id="count-category"
                  value={category}
                  onChange={(event) => setCategory(event.target.value)}
                >
                  <NativeSelectOption value="">{t("counts.any")}</NativeSelectOption>
                  {categories.map((row) => (
                    <NativeSelectOption key={row.id} value={row.id}>
                      {row.parent ? "— " : ""}
                      {row.full_code} · {row.name}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </div>
              <div className="grid gap-1">
                <Label htmlFor="count-bin">{t("counts.bin")}</Label>
                <NativeSelect
                  id="count-bin"
                  value={bin}
                  disabled={!warehouse}
                  onChange={(event) => setBin(event.target.value)}
                >
                  <NativeSelectOption value="">{t("counts.any")}</NativeSelectOption>
                  {(bins?.results ?? []).map((row) => (
                    <NativeSelectOption key={row.id} value={row.id}>
                      {row.code}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </div>
              <div className="grid gap-1">
                <span className="text-sm font-medium">{t("counts.importance")}</span>
                <div className="flex gap-4">
                  {CLASSES.map((value) => (
                    <div key={value} className="flex items-center gap-1">
                      <Checkbox
                        id={`count-class-${value}`}
                        checked={importance.includes(value)}
                        onCheckedChange={(on) =>
                          setImportance(toggle(importance, value, on === true))
                        }
                      />
                      <Label htmlFor={`count-class-${value}`}>{value}</Label>
                    </div>
                  ))}
                </div>
              </div>
              <div className="grid gap-1">
                <Label htmlFor="count-segments">{t("counts.segments")}</Label>
                <Input
                  id="count-segments"
                  placeholder="A-X-F, B-Y-S"
                  value={segments}
                  onChange={(event) => setSegments(event.target.value)}
                />
              </div>
              <div className="grid gap-1">
                <span className="text-sm font-medium">{t("counts.fsn")}</span>
                <div className="flex gap-4">
                  {FSN.map((value) => (
                    <div key={value} className="flex items-center gap-1">
                      <Checkbox
                        id={`count-fsn-${value}`}
                        checked={fsn.includes(value)}
                        onCheckedChange={(on) => setFsn(toggle(fsn, value, on === true))}
                      />
                      <Label htmlFor={`count-fsn-${value}`}>
                        {t(`classification.fsn.${value}`)}
                      </Label>
                    </div>
                  ))}
                </div>
              </div>
            </fieldset>
          )}
          <section aria-live="polite" className="rounded-md bg-muted p-3 text-sm">
            {!body ? (
              <p className="text-muted-foreground">{t("counts.chooseWarehouse")}</p>
            ) : previewError ? (
              <p className="text-destructive">{previewError}</p>
            ) : preview.data ? (
              <>
                <p className="font-medium">
                  {t("counts.previewLines", { count: preview.data.count })}
                </p>
                <ul className="mt-1 grid gap-0.5 text-muted-foreground">
                  {preview.data.lines.slice(0, 5).map((line) => (
                    <li key={`${line.item}-${line.lot_number ?? ""}`}>
                      <span className="font-mono">{line.item_code}</span> · {line.item_name}
                      {line.lot_number ? ` · ${line.lot_number}` : ""}
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <p className="text-muted-foreground">{t("common.loading")}</p>
            )}
          </section>
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button
            type="button"
            disabled={!preview.data || preview.data.count === 0 || create.isPending}
            onClick={() => void launch()}
          >
            {t("counts.launchAction")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
