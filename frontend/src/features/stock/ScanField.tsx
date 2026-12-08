import { useState, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { scanCode, type ScanResult } from "./api";

/** Champ qui reçoit un code scanné (douchette en clavier, ou saisie) et le résout à « Entrée ». */
export function ScanField({
  id,
  onResolved,
}: {
  id: string;
  onResolved: (result: ScanResult) => void;
}) {
  const { t } = useTranslation();
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);

  async function resolve(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key !== "Enter") return;
    event.preventDefault();
    const text = code.trim();
    if (!text) return;
    setBusy(true);
    try {
      const result = await scanCode(text);
      if (result) {
        onResolved(result);
        setCode("");
      } else {
        toast.error(t("stock.scan.unknown"));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-1">
      <Label htmlFor={id}>{t("stock.scan.label")}</Label>
      <Input
        id={id}
        value={code}
        disabled={busy}
        placeholder={t("stock.scan.placeholder")}
        onChange={(event) => setCode(event.target.value)}
        onKeyDown={resolve}
      />
    </div>
  );
}
