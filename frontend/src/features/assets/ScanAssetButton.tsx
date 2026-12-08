import { QrCode } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { QrScanner } from "@/components/scan/QrScanner";
import { Button } from "@/components/ui/button";
import { scanCode } from "@/features/stock/api";
import type { AssetOption } from "./AssetPicker";

/** « Scanner le QR code » à côté d'un champ Machine (bloc 7.1, E69) : lit le QR de l'étiquette
 * (ou un code tapé), le fait reconnaître par le serveur et rend la machine. */
export function ScanAssetButton({ onAsset }: { onAsset: (asset: AssetOption) => void }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  async function resolve(text: string) {
    setBusy(true);
    try {
      const result = await scanCode(text);
      if (!result) {
        toast.error(t("scan.unknown"));
        return;
      }
      if (result.kind !== "asset") {
        toast.error(t("scan.notMachine"));
        return;
      }
      setOpen(false);
      onAsset({ id: result.id, code: result.code, name: result.label });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button
        type="button"
        variant="outline"
        className="shrink-0"
        disabled={busy}
        onClick={() => setOpen(true)}
      >
        <QrCode className="size-4" aria-hidden />
        {t("scan.button")}
      </Button>
      <QrScanner
        open={open}
        title={t("scan.title")}
        onResult={(text) => void resolve(text)}
        onClose={() => setOpen(false)}
      />
    </>
  );
}
