import { useState } from "react";
import { useTranslation } from "react-i18next";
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
import { useAssetClasses } from "@/features/asset-classes/api";
import { AssetPicker, type AssetOption } from "@/features/assets/AssetPicker";
import { errorMessage } from "@/features/purchasing/messages";
import { useCreateFmea, type Fmea } from "./api";

/** Nouvelle AMDEC : d'un équipement (machine ou composant) ou générique d'un type. */
export function NewFmeaDialog({
  asset,
  onClose,
  onCreated,
}: {
  asset?: AssetOption;
  onClose: () => void;
  onCreated: (fmea: Fmea) => void;
}) {
  const { t } = useTranslation();
  const create = useCreateFmea();
  const { data: classes = [] } = useAssetClasses();
  const [kind, setKind] = useState<"asset" | "type">("asset");
  const [target, setTarget] = useState<AssetOption | null>(asset ?? null);
  const [assetClass, setAssetClass] = useState("");
  const [title, setTitle] = useState(asset ? asset.name : "");
  const [team, setTeam] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setError(null);
    const generic = kind === "type";
    if ((!generic && !target) || (generic && !assetClass) || !title.trim()) {
      setError(t("validation.required"));
      return;
    }
    try {
      onCreated(
        await create.mutateAsync({
          asset: generic ? null : target?.id,
          asset_class: generic ? assetClass : null,
          title: title.trim(),
          team,
        }),
      );
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("reliability.newTitle")}</DialogTitle>
        </DialogHeader>
        {!asset && (
          <fieldset className="flex gap-4 text-sm">
            <legend className="sr-only">{t("reliability.target")}</legend>
            <label className="flex items-center gap-2">
              <input type="radio" checked={kind === "asset"} onChange={() => setKind("asset")} />
              {t("reliability.ofAsset")}
            </label>
            <label className="flex items-center gap-2">
              <input type="radio" checked={kind === "type"} onChange={() => setKind("type")} />
              {t("reliability.ofType")}
            </label>
          </fieldset>
        )}
        {kind === "asset" ? (
          asset ? (
            <p className="text-sm">
              <span className="font-mono">{asset.code}</span> {asset.name}
            </p>
          ) : (
            <AssetPicker
              id="fmea-asset"
              label={t("reliability.asset")}
              value={target}
              onChange={(value) => {
                setTarget(value);
                if (value && !title) setTitle(value.name);
              }}
            />
          )
        ) : (
          <Field id="fmea-type" label={t("reliability.type")}>
            <NativeSelect
              id="fmea-type"
              className="w-full"
              value={assetClass}
              onChange={(event) => setAssetClass(event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {classes.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {row.code} · {row.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
        )}
        <Field id="fmea-title" label={t("reliability.title")}>
          <Input id="fmea-title" value={title} onChange={(event) => setTitle(event.target.value)} />
        </Field>
        <Field id="fmea-team" label={t("reliability.team")}>
          <Input id="fmea-team" value={team} onChange={(event) => setTeam(event.target.value)} />
        </Field>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button disabled={create.isPending} onClick={() => void submit()}>
            {t("common.create")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
