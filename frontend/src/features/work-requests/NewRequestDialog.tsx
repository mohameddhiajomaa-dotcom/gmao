import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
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
import { Textarea } from "@/components/ui/textarea";
import { AssetPicker, type AssetOption } from "@/features/assets/AssetPicker";
import { ScanAssetButton } from "@/features/assets/ScanAssetButton";
import { isApiError } from "@/lib/api/errors";
import { useLookupOptions } from "@/features/work-orders/api";
import { uploadRequestPhoto, useCreateRequest, useWorkRequests, type Urgency } from "./api";

type Props = {
  /** Machine préremplie (fiche machine, ouverte par son QR code). */
  asset?: AssetOption;
  source?: "WEB" | "QR";
  onOpenChange: (open: boolean) => void;
};

const URGENCIES: Urgency[] = ["LOW", "NORMAL", "URGENT"];

/** Signaler un problème (SPEC 5) : machine, description, photo, urgence, arrêt de production. */
export function NewRequestDialog({ asset: initialAsset, source = "WEB", onOpenChange }: Props) {
  const { t, i18n } = useTranslation();
  const create = useCreateRequest();
  const [asset, setAsset] = useState<AssetOption | null>(initialAsset ?? null);
  // Bloc 7.1 : une machine lue par QR code donne la source « QR » ; choisie à la main, « Web ».
  const [origin, setOrigin] = useState<"WEB" | "QR">(source);
  const [scanned, setScanned] = useState<AssetOption | null>(null);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [urgency, setUrgency] = useState<Urgency>("NORMAL");
  const [stopped, setStopped] = useState(false);
  const [symptom, setSymptom] = useState("");
  const { data: symptoms = [] } = useLookupOptions("symptom");
  const [photo, setPhoto] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [sending, setSending] = useState(false);
  const { data: open } = useWorkRequests({ asset: asset?.id, open: true }, Boolean(asset));
  const alreadyOpen = open?.results[0];

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const missing: Record<string, string> = {};
    if (!asset) missing.asset = t("workRequests.assetRequired");
    if (!title.trim()) missing.title = t("validation.required");
    setErrors(missing);
    if (Object.keys(missing).length > 0 || !asset) return;
    setSending(true);
    try {
      const created = await create.mutateAsync({
        asset: asset.id,
        title: title.trim(),
        description: description.trim(),
        urgency,
        production_stopped: stopped,
        symptom: symptom || null,
        source: origin,
      });
      if (photo) await uploadRequestPhoto(created.id, photo);
      toast.success(t("workRequests.sent", { code: created.code }));
      const notice = created.on_call_notice;
      if (notice) {
        // Règle 16 (lot 13.2) : qui la DI urgente a prévenu.
        toast.info(t(`workRequests.onCallNotice.${notice.mode}`, notice), { duration: 15000 });
      }
      onOpenChange(false);
    } catch (error) {
      if (isApiError(error)) {
        const fieldErrors = Object.fromEntries(
          Object.entries(error.errors ?? {}).map(([field, messages]) => [
            field,
            String((messages as string[])[0]),
          ]),
        );
        setErrors(fieldErrors);
        if (Object.keys(fieldErrors).length === 0) toast.error(error.detail);
      } else {
        toast.error(t("common.unexpectedError"));
      }
    } finally {
      setSending(false);
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[100dvh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{t("workRequests.new")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <div className="grid gap-1">
            <div className="flex items-end gap-2">
              <div className="min-w-0 flex-1">
                <AssetPicker
                  id="request-asset"
                  value={asset}
                  onChange={(value) => {
                    setAsset(value);
                    setOrigin("WEB");
                    setScanned(null);
                  }}
                />
              </div>
              <ScanAssetButton
                onAsset={(value) => {
                  setAsset(value);
                  setOrigin("QR");
                  setScanned(value);
                }}
              />
            </div>
            {scanned && (
              <p
                role="status"
                className="text-sm font-medium text-emerald-700 dark:text-emerald-400"
              >
                {t("scan.recognized", { code: scanned.code, name: scanned.name })}
              </p>
            )}
            {errors.asset && <p className="text-sm text-destructive">{errors.asset}</p>}
          </div>
          {alreadyOpen && (
            <p
              role="status"
              className="rounded-md border border-amber-300 bg-amber-50 p-2 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
            >
              {t("workRequests.alreadyOpen", { code: alreadyOpen.code })}
            </p>
          )}
          <Field id="request-title" label={t("workRequests.titleField")} error={errors.title}>
            <Input
              id="request-title"
              maxLength={200}
              value={title}
              onChange={(event) => setTitle(event.target.value)}
            />
          </Field>
          <Field id="request-description" label={t("workRequests.description")}>
            <Textarea
              id="request-description"
              rows={3}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </Field>
          {symptoms.length > 0 && (
            <fieldset className="grid gap-2">
              <legend className="text-sm font-medium">{t("workRequests.symptom")}</legend>
              <div className="flex flex-wrap gap-x-4 gap-y-2 text-sm">
                {[
                  { id: "", label: t("workRequests.symptomUnknown") },
                  ...symptoms.map((row) => ({
                    id: row.id,
                    label: (i18n.language.startsWith("en") && row.label_en) || row.label_fr,
                  })),
                ].map((option) => (
                  <label key={option.id || "unknown"} className="flex items-center gap-1.5">
                    <input
                      type="radio"
                      name="request-symptom"
                      value={option.id}
                      checked={symptom === option.id}
                      onChange={() => setSymptom(option.id)}
                    />
                    {option.label}
                  </label>
                ))}
              </div>
            </fieldset>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="request-urgency" label={t("workRequests.urgency")}>
              <NativeSelect
                id="request-urgency"
                className="w-full"
                value={urgency}
                onChange={(event) => setUrgency(event.target.value as Urgency)}
              >
                {URGENCIES.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`workRequests.urgencies.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <div className="flex items-center gap-2 pt-6">
              <Checkbox
                id="request-stopped"
                checked={stopped}
                onCheckedChange={(checked) => setStopped(checked === true)}
              />
              <Label htmlFor="request-stopped">{t("workRequests.productionStopped")}</Label>
            </div>
          </div>
          <Field id="request-photo" label={t("workRequests.photo")}>
            <Input
              id="request-photo"
              type="file"
              accept="image/*"
              capture="environment"
              onChange={(event) => setPhoto(event.target.files?.[0] ?? null)}
            />
          </Field>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={sending}>
              {t("workRequests.send")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
