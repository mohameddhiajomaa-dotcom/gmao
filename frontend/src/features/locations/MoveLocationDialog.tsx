import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { isApiError } from "@/lib/api/errors";
import { useMoveLocation, useSiteLocations, type Location } from "./api";

type Props = { location: Location; onOpenChange: (open: boolean) => void };

/** Rattache un emplacement à un autre parent du même site (ou à la racine du site). */
export function MoveLocationDialog({ location, onOpenChange }: Props) {
  const { t } = useTranslation();
  const { data: rows = [], isPending } = useSiteLocations(location.site);
  const move = useMoveLocation(location.id);
  const [parent, setParent] = useState(location.parent ?? "");
  const [error, setError] = useState<string | null>(null);
  // Ni lui-même ni l'un de ses descendants : l'API refuserait la boucle.
  const candidates = rows.filter(
    (row) => row.id !== location.id && !row.ancestors.some((a) => a.id === location.id),
  );

  async function submit() {
    setError(null);
    try {
      await move.mutateAsync(parent || null);
      toast.success(t("locations.moved"));
      onOpenChange(false);
    } catch (failure) {
      const fieldError = isApiError(failure)
        ? Object.values(failure.errors ?? {}).flat()[0]
        : undefined;
      setError(
        fieldError
          ? String(fieldError)
          : isApiError(failure)
            ? failure.detail
            : t("common.unexpectedError"),
      );
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("locations.moveTitle", { name: location.name })}</DialogTitle>
        </DialogHeader>
        <Field id="move-parent" label={t("locations.newParent")} error={error ?? undefined}>
          <NativeSelect
            id="move-parent"
            className="w-full"
            value={parent}
            disabled={isPending}
            onChange={(event) => setParent(event.target.value)}
          >
            <NativeSelectOption value="">{t("locations.siteRoot")}</NativeSelectOption>
            {candidates.map((row) => (
              <NativeSelectOption key={row.id} value={row.id}>
                {`${row.code} · ${row.name}`}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            {t("common.cancel")}
          </Button>
          <Button type="button" disabled={move.isPending} onClick={() => void submit()}>
            {t("locations.move")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
