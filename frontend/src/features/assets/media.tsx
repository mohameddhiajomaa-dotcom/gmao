import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useDocuments } from "@/features/attachments/api";
import { api } from "@/lib/api/client";
import { isApiError } from "@/lib/api/errors";
import { downloadLabels, type Asset } from "./api";

/** Adresse locale d'un fichier protégé chargé en blob ; libérée quand elle n'est plus affichée. */
function useBlobUrl(key: unknown[], load: () => Promise<Blob>, enabled = true) {
  // gcTime 0 : l'adresse n'est jamais reprise du cache après avoir été libérée.
  const { data: url } = useQuery({
    queryKey: key,
    queryFn: async () => URL.createObjectURL(await load()),
    enabled,
    gcTime: 0,
  });
  useEffect(
    () => () => {
      if (url) URL.revokeObjectURL(url);
    },
    [url],
  );
  return url ?? null;
}

/** Dernière photo (ou plaque signalétique) attachée à la machine. */
export function AssetPhoto({ asset }: { asset: Asset }) {
  return <TargetPhoto target={`assets.asset:${asset.id}`} alt={asset.name} />;
}

/** Dernière photo (ou plaque signalétique) attachée à un objet (machine, article…). */
export function TargetPhoto({ target, alt }: { target: string; alt: string }) {
  const { data: documents = [] } = useDocuments(target);
  const photo =
    documents.find((doc) => doc.kind === "PHOTO" && doc.mime_type.startsWith("image/")) ??
    documents.find((doc) => doc.kind === "NAMEPLATE" && doc.mime_type.startsWith("image/"));
  const url = useBlobUrl(
    ["documents", "image", photo?.id],
    async () => {
      const { data, error } = await api.GET("/api/v1/documents/{id}/download/", {
        params: { path: { id: photo?.id as string } },
        parseAs: "blob",
      });
      if (error || !(data instanceof Blob)) throw error ?? new Error("Photo indisponible");
      return data;
    },
    Boolean(photo),
  );
  if (!url) return null;
  return (
    <img
      src={url}
      alt={photo?.title ?? alt}
      className="size-20 shrink-0 rounded-md border object-cover"
    />
  );
}

/** QR code de la fiche : affichage, téléchargement (SVG) et impression d'une étiquette. */
export function QrDialog({
  asset,
  onOpenChange,
}: {
  asset: Asset;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const url = useBlobUrl(["assets", "qr", asset.id], async () => {
    const { data, error } = await api.GET("/api/v1/assets/{id}/qr-code/", {
      params: { path: { id: asset.id } },
      parseAs: "blob",
    });
    if (error || !(data instanceof Blob)) throw error ?? new Error("QR code indisponible");
    return data;
  });

  async function print() {
    try {
      await downloadLabels([asset.id]);
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-sm">
        <DialogHeader>
          <DialogTitle>{t("assets.qrTitle", { code: asset.code })}</DialogTitle>
        </DialogHeader>
        <div className="grid justify-items-center gap-2">
          {url ? (
            <img src={url} alt={t("assets.qrAlt", { code: asset.code })} className="size-56" />
          ) : (
            <p className="text-muted-foreground">{t("common.loading")}</p>
          )}
          <p className="text-center text-sm text-muted-foreground">{t("assets.qrHint")}</p>
        </div>
        <DialogFooter>
          {url && (
            <Button variant="outline" asChild>
              <a href={url} download={`qr-${asset.code}.svg`}>
                {t("assets.qrDownload")}
              </a>
            </Button>
          )}
          <Button onClick={() => void print()}>{t("assets.printLabel")}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
