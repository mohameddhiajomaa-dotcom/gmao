import { useNavigate, useSearch } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { useTerrain } from "./offline/context";
import { newKey } from "./offline/outbox";

const URGENCIES = ["LOW", "NORMAL", "URGENT"] as const;

/** Nouvelle DI terrain (lot 26.3, SPEC 15) : machine, ce qui se passe, urgence, photos ;
 * créée sur le téléphone avec son identifiant, envoyée à la synchro. */
export function TerrainRequestPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const search = useSearch({ from: "/terrain/request" });
  const { view, record, addPhoto } = useTerrain();
  const machines = view?.machines ?? [];
  const [asset, setAsset] = useState(search.asset ?? "");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [urgency, setUrgency] = useState<(typeof URGENCIES)[number]>("NORMAL");
  const [stopped, setStopped] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!asset || !title.trim()) {
      setError(t("terrain.request.required"));
      return;
    }
    const id = newKey();
    await record("request.create", id, {
      id,
      asset,
      title: title.trim(),
      description: description.trim(),
      urgency,
      production_stopped: stopped,
    });
    for (const file of files) {
      await addPhoto({ target: "work_request", targetId: id, phase: null, file });
    }
    toast.success(t("terrain.request.saved"));
    void navigate({ to: "/terrain" });
  }

  return (
    <form className="grid gap-4" onSubmit={(event) => void submit(event)} noValidate>
      <h1 className="text-xl font-semibold">{t("terrain.request.title")}</h1>
      <div className="grid gap-1">
        <Label htmlFor="request-machine">{t("terrain.request.machine")}</Label>
        <NativeSelect
          id="request-machine"
          value={asset}
          onChange={(event) => setAsset(event.target.value)}
        >
          <NativeSelectOption value="">{t("terrain.request.chooseMachine")}</NativeSelectOption>
          {machines.map((machine) => (
            <NativeSelectOption key={machine.id} value={machine.id}>
              {machine.code} — {machine.name}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </div>
      <div className="grid gap-1">
        <Label htmlFor="request-title">{t("terrain.request.titleField")}</Label>
        <Input
          id="request-title"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
        />
      </div>
      <div className="grid gap-1">
        <Label htmlFor="request-description">{t("terrain.request.description")}</Label>
        <Textarea
          id="request-description"
          value={description}
          onChange={(event) => setDescription(event.target.value)}
        />
      </div>
      <div className="grid gap-1">
        <Label htmlFor="request-urgency">{t("terrain.request.urgency")}</Label>
        <NativeSelect
          id="request-urgency"
          value={urgency}
          onChange={(event) => setUrgency(event.target.value as (typeof URGENCIES)[number])}
        >
          {URGENCIES.map((value) => (
            <NativeSelectOption key={value} value={value}>
              {t(`terrain.request.urgencies.${value}`)}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </div>
      <label className="flex items-center gap-2 text-sm">
        <Checkbox checked={stopped} onCheckedChange={(value) => setStopped(value === true)} />
        {t("terrain.request.stopped")}
      </label>
      <div className="grid gap-1">
        <Label htmlFor="request-photos">{t("terrain.request.photos")}</Label>
        <Input
          id="request-photos"
          type="file"
          accept="image/*"
          capture="environment"
          multiple
          onChange={(event) => setFiles(Array.from(event.target.files ?? []))}
        />
      </div>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <Button type="submit" size="lg">
        {t("terrain.request.submit")}
      </Button>
    </form>
  );
}
