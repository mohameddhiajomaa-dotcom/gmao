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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useAllUnits } from "@/features/asset-classes/api";
import { useItemCategories } from "@/features/item-categories/api";
import { ItemPicker, type ItemOption } from "@/features/items/ItemPicker";
import { isApiError } from "@/lib/api/errors";
import { useOrgPermission } from "@/lib/auth/permissions";
import { cn } from "@/lib/utils";
import type { Asset } from "./api";
import {
  useConfirmBomImport,
  usePreviewBomImport,
  type BomImportLine,
  type BomImportPreview,
  type BomImportResult,
  type BomImportRow,
} from "./bom-api";

/** Décision sur une ligne : `item:<id>`, `pick` (choisir), `create`, `ignore` ou "" (à décider). */
type Decision = {
  choice: string;
  picked: ItemOption | null;
  category: string;
  unit: string;
  name: string;
};

const STATUS_CLASSES: Record<BomImportRow["status"], string> = {
  MATCHED: "bg-green-600 text-white",
  AMBIGUOUS: "bg-amber-500 text-white",
  UNKNOWN: "bg-gray-500 text-white",
  ERROR: "bg-red-600 text-white",
};

function initialDecision(row: BomImportRow): Decision {
  const choice = row.status === "MATCHED" && row.item ? `item:${row.item.id}` : "";
  return { choice, picked: null, category: "", unit: "", name: row.designation };
}

function isResolved(row: BomImportRow, decision: Decision): boolean {
  if (row.status === "ERROR") return true;
  const { choice } = decision;
  if (choice.startsWith("item:") || choice === "ignore") return true;
  if (choice === "pick") return decision.picked !== null;
  if (choice === "create") {
    return Boolean(decision.category && decision.unit && decision.name.trim());
  }
  return false;
}

function toLine(row: BomImportRow, decision: Decision): BomImportLine | null {
  if (row.status === "ERROR" || decision.choice === "ignore") return null;
  const base = {
    position_ref: row.position_ref,
    reference: row.reference,
    quantity: String(row.quantity),
  };
  if (decision.choice.startsWith("item:")) return { ...base, item: decision.choice.slice(5) };
  if (decision.choice === "pick" && decision.picked) return { ...base, item: decision.picked.id };
  return {
    ...base,
    create: { category: decision.category, stock_unit: decision.unit, name: decision.name.trim() },
  };
}

/** Liste du constructeur : fichier → aperçu des correspondances → validation (tout ou rien). */
export function BomImportDialog({
  asset,
  onOpenChange,
}: {
  asset: Asset;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const previewImport = usePreviewBomImport(asset.id);
  const confirmImport = useConfirmBomImport(asset.id);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<BomImportPreview | null>(null);
  const [decisions, setDecisions] = useState<Record<number, Decision>>({});
  const [result, setResult] = useState<BomImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function analyse(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    setError(null);
    try {
      const found = await previewImport.mutateAsync(file);
      setPreview(found);
      setDecisions(Object.fromEntries(found.rows.map((row) => [row.row, initialDecision(row)])));
    } catch (failure) {
      setError(isApiError(failure) ? failure.detail : t("common.unexpectedError"));
    }
  }

  const rows = preview?.rows ?? [];
  const ready = rows.length > 0 && rows.every((row) => isResolved(row, decisions[row.row]));
  const update = (number: number, changes: Partial<Decision>) =>
    setDecisions((current) => ({ ...current, [number]: { ...current[number], ...changes } }));

  async function confirm() {
    setError(null);
    const lines = rows
      .map((row) => toLine(row, decisions[row.row]))
      .filter((line): line is BomImportLine => line !== null);
    if (lines.length === 0) {
      setError(t("bom.import.nothing"));
      return;
    }
    try {
      setResult(await confirmImport.mutateAsync(lines));
      toast.success(t("bom.import.done"));
    } catch (failure) {
      setError(isApiError(failure) ? failure.detail : t("common.unexpectedError"));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-5xl">
        <DialogHeader>
          <DialogTitle>{t("bom.import.title")}</DialogTitle>
        </DialogHeader>
        {result ? (
          <div className="grid gap-4">
            <p role="status" className="text-sm font-medium">
              {[
                t("bom.import.createdItems", { count: result.created_items }),
                t("bom.import.addedLines", { count: result.added_lines }),
                t("bom.import.updatedLines", { count: result.updated_lines }),
              ].join(", ")}
              .
            </p>
            <DialogFooter>
              <Button onClick={() => onOpenChange(false)}>{t("common.close")}</Button>
            </DialogFooter>
          </div>
        ) : (
          <div className="grid gap-4">
            <form onSubmit={analyse} className="flex flex-wrap items-end gap-3">
              <Field
                id="bom-import-file"
                label={t("bom.import.file")}
                hint={t("bom.import.columns")}
              >
                <Input
                  id="bom-import-file"
                  type="file"
                  accept=".xlsx,.csv"
                  onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                />
              </Field>
              <Button type="submit" variant="outline" disabled={!file || previewImport.isPending}>
                {t("bom.import.analyse")}
              </Button>
            </form>
            {preview && (
              <>
                <p className="text-sm text-muted-foreground">
                  {t("bom.import.summary", {
                    matched: preview.summary.matched,
                    ambiguous: preview.summary.ambiguous,
                    unknown: preview.summary.unknown,
                    errors: preview.summary.errors,
                  })}
                </p>
                <div className="rounded-md border">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>{t("bom.import.line")}</TableHead>
                        <TableHead>{t("bom.position")}</TableHead>
                        <TableHead>{t("bom.import.reference")}</TableHead>
                        <TableHead>{t("bom.designation")}</TableHead>
                        <TableHead>{t("bom.import.quantity")}</TableHead>
                        <TableHead>{t("bom.import.state")}</TableHead>
                        <TableHead className="min-w-64">{t("bom.import.decision")}</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {rows.map((row) => (
                        <ImportRow
                          key={row.row}
                          row={row}
                          decision={decisions[row.row]}
                          onChange={(changes) => update(row.row, changes)}
                        />
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </>
            )}
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
                {t("common.cancel")}
              </Button>
              <Button
                type="button"
                disabled={!ready || confirmImport.isPending}
                onClick={() => void confirm()}
              >
                {t("bom.import.confirm")}
              </Button>
            </DialogFooter>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

function ImportRow({
  row,
  decision,
  onChange,
}: {
  row: BomImportRow;
  decision: Decision;
  onChange: (changes: Partial<Decision>) => void;
}) {
  const { t } = useTranslation();
  const canCreate = useOrgPermission("inventory.add_item");
  const { data: categories = [] } = useItemCategories();
  const { data: units = [] } = useAllUnits();
  const subfamilies = categories.filter((category) => category.parent);
  const number = row.row;

  return (
    <TableRow className={cn(row.status === "ERROR" && "text-muted-foreground")}>
      <TableCell>{number}</TableCell>
      <TableCell className="font-mono">{row.position_ref}</TableCell>
      <TableCell className="font-mono">{row.reference}</TableCell>
      <TableCell>{row.designation}</TableCell>
      <TableCell>{row.quantity === null ? "—" : Number(row.quantity)}</TableCell>
      <TableCell>
        <Badge className={cn("border-transparent", STATUS_CLASSES[row.status])}>
          {t(`bom.import.statuses.${row.status}`)}
        </Badge>
        {row.in_bom && (
          <span className="block text-xs text-muted-foreground">{t("bom.import.inBom")}</span>
        )}
      </TableCell>
      <TableCell>
        {row.status === "ERROR" ? (
          <span className="text-sm text-destructive">{row.errors.join(" ")}</span>
        ) : (
          <div className="grid gap-2">
            <NativeSelect
              aria-label={t("bom.import.decisionFor", { row: number })}
              className="w-full"
              value={decision.choice}
              onChange={(event) => onChange({ choice: event.target.value })}
            >
              {row.status === "MATCHED" && row.item && (
                <NativeSelectOption value={`item:${row.item.id}`}>
                  {t("bom.import.take", { code: row.item.code })}
                </NativeSelectOption>
              )}
              {row.status !== "MATCHED" && (
                <NativeSelectOption value="">{t("bom.import.toDecide")}</NativeSelectOption>
              )}
              {row.candidates.map((candidate) => (
                <NativeSelectOption key={candidate.id} value={`item:${candidate.id}`}>
                  {t("bom.import.take", { code: `${candidate.code} · ${candidate.name}` })}
                </NativeSelectOption>
              ))}
              {row.status === "UNKNOWN" && (
                <NativeSelectOption value="pick">{t("bom.import.pick")}</NativeSelectOption>
              )}
              {row.status === "UNKNOWN" && canCreate && (
                <NativeSelectOption value="create">{t("bom.import.create")}</NativeSelectOption>
              )}
              <NativeSelectOption value="ignore">{t("bom.import.ignore")}</NativeSelectOption>
            </NativeSelect>
            {decision.choice === "pick" && (
              <ItemPicker
                id={`bom-import-pick-${number}`}
                value={decision.picked}
                onChange={(picked) => onChange({ picked })}
              />
            )}
            {decision.choice === "create" && (
              <div className="grid gap-2">
                <NativeSelect
                  aria-label={t("bom.import.subfamilyFor", { row: number })}
                  className="w-full"
                  value={decision.category}
                  onChange={(event) => onChange({ category: event.target.value })}
                >
                  <NativeSelectOption value="">{t("items.subfamily")}</NativeSelectOption>
                  {subfamilies.map((category) => (
                    <NativeSelectOption key={category.id} value={category.id}>
                      {`${category.full_code} · ${category.name}`}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
                <NativeSelect
                  aria-label={t("bom.import.unitFor", { row: number })}
                  className="w-full"
                  value={decision.unit}
                  onChange={(event) => onChange({ unit: event.target.value })}
                >
                  <NativeSelectOption value="">{t("items.stockUnit")}</NativeSelectOption>
                  {units.map((unit) => (
                    <NativeSelectOption key={unit.id} value={unit.id}>
                      {unit.code}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
                <Input
                  aria-label={t("bom.import.nameFor", { row: number })}
                  value={decision.name}
                  onChange={(event) => onChange({ name: event.target.value })}
                />
              </div>
            )}
          </div>
        )}
      </TableCell>
    </TableRow>
  );
}
