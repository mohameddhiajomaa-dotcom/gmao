import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useTerrain } from "./offline/context";
import { newKey } from "./offline/outbox";
import type { ViewPart, ViewWorkOrder } from "./offline/overlay";
import { number } from "./format";
import type { Entry } from "./types";

function remaining(part: ViewPart): string {
  const left = Number(part.quantity_planned) - Number(part.quantity_used);
  return left > 0 ? number(String(left)) : "1";
}

function PartRow({ part, wo, entry }: { part: ViewPart; wo: ViewWorkOrder; entry: Entry }) {
  const { t } = useTranslation();
  const [quantity, setQuantity] = useState(remaining(part));
  const finished = wo.base_state === "COMPLETED";
  return (
    <li className="grid gap-2 rounded-md border p-2" aria-label={part.item_code || part.item_name}>
      <p className="text-sm font-medium">
        {part.item_code} — {part.item_name}
      </p>
      <p className="text-xs text-muted-foreground">
        {t("terrain.parts.line", {
          planned: number(part.quantity_planned),
          used: number(part.quantity_used),
          available: part.available == null ? "—" : number(part.available),
          unit: part.unit,
        })}
      </p>
      {part.serialized ? (
        <p className="text-xs text-amber-700">
          {t("terrain.parts.serialized")}{" "}
          <Link
            to="/work-orders/$workOrderId"
            params={{ workOrderId: wo.id }}
            className="underline"
          >
            {t("terrain.workOrder.fullSheet")}
          </Link>
        </p>
      ) : !part.stocked ? (
        <p className="text-xs text-muted-foreground">{t("terrain.parts.notStocked")}</p>
      ) : (
        <div className="flex gap-2">
          <Input
            type="number"
            inputMode="decimal"
            min="0"
            step="any"
            aria-label={t("terrain.parts.quantity", { item: part.item_code })}
            value={quantity}
            disabled={finished || !wo.can_execute}
            onChange={(event) => setQuantity(event.target.value)}
          />
          <Button
            disabled={finished || !wo.can_execute || !(Number(quantity) > 0)}
            onClick={() =>
              entry("part.issue", {
                part: part.id,
                warehouse: part.warehouse_id,
                quantity: quantity.trim(),
              })
            }
          >
            {t("terrain.parts.issue")}
          </Button>
        </div>
      )}
    </li>
  );
}

function AddPart({ wo, entry }: { wo: ViewWorkOrder; entry: Entry }) {
  const { t } = useTranslation();
  const { view } = useTerrain();
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [itemId, setItemId] = useState("");
  const [warehouse, setWarehouse] = useState("");
  const [quantity, setQuantity] = useState("1");
  const items = (view?.items ?? []).filter(
    (item) =>
      !item.serialized &&
      item.warehouses.some((line) => line.site_id === wo.site_id) &&
      `${item.code} ${item.name}`.toLowerCase().includes(search.trim().toLowerCase()),
  );
  const item = items.find((row) => row.id === itemId);
  const lines = item?.warehouses.filter((line) => line.site_id === wo.site_id) ?? [];
  if (!open) {
    return (
      <Button
        variant="outline"
        disabled={wo.base_state === "COMPLETED" || !wo.can_execute}
        onClick={() => setOpen(true)}
      >
        {t("terrain.parts.add")}
      </Button>
    );
  }
  return (
    <div className="grid gap-2 rounded-md border p-2" aria-label={t("terrain.parts.add")}>
      <Input
        aria-label={t("terrain.parts.search")}
        placeholder={t("terrain.parts.search")}
        value={search}
        onChange={(event) => setSearch(event.target.value)}
      />
      {items.length === 0 ? (
        <p className="text-xs text-muted-foreground">{t("terrain.parts.noItem")}</p>
      ) : (
        <NativeSelect
          aria-label={t("terrain.parts.item")}
          value={itemId}
          onChange={(event) => {
            setItemId(event.target.value);
            const chosen = items.find((row) => row.id === event.target.value);
            setWarehouse(chosen?.warehouses.find((line) => line.site_id === wo.site_id)?.id ?? "");
          }}
        >
          <NativeSelectOption value="">{t("terrain.closure.choose")}</NativeSelectOption>
          {items.map((row) => (
            <NativeSelectOption key={row.id} value={row.id}>
              {row.code} — {row.name}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      )}
      {item && (
        <NativeSelect
          aria-label={t("terrain.parts.warehouse")}
          value={warehouse}
          onChange={(event) => setWarehouse(event.target.value)}
        >
          {lines.map((line) => (
            <NativeSelectOption key={line.id} value={line.id}>
              {line.code} ({number(line.available)} {item.unit})
            </NativeSelectOption>
          ))}
        </NativeSelect>
      )}
      <Input
        type="number"
        inputMode="decimal"
        min="0"
        step="any"
        aria-label={t("terrain.parts.addQuantity")}
        value={quantity}
        onChange={(event) => setQuantity(event.target.value)}
      />
      <Button
        disabled={!item || !warehouse || !(Number(quantity) > 0)}
        onClick={() => {
          entry("part.issue", {
            new_part: newKey(),
            item: itemId,
            warehouse,
            quantity: quantity.trim(),
          });
          setOpen(false);
          setItemId("");
          setSearch("");
          setQuantity("1");
        }}
      >
        {t("terrain.parts.addConfirm")}
      </Button>
    </div>
  );
}

/** Pièces : sortie des pièces prévues, ajout d'une pièce du stock du site ; sérialisées en ligne. */
export function PartsSection({ wo, entry }: { wo: ViewWorkOrder; entry: Entry }) {
  const { t } = useTranslation();
  return (
    <section aria-label={t("terrain.parts.title")} className="grid gap-2">
      <h2 className="font-semibold">{t("terrain.parts.title")}</h2>
      {wo.parts.length === 0 && (
        <p className="text-sm text-muted-foreground">{t("terrain.parts.none")}</p>
      )}
      <ul className="grid gap-2">
        {wo.parts.map((part) => (
          <PartRow key={`${part.id}-${part.quantity_used}`} part={part} wo={wo} entry={entry} />
        ))}
      </ul>
      <AddPart wo={wo} entry={entry} />
    </section>
  );
}
