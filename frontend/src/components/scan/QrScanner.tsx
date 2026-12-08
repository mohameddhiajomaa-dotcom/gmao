import jsQR from "jsqr";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type Problem = "unavailable" | "denied" | "notFound" | "failed" | null;

/** API du navigateur (Chrome, Android) ; absente sur iPhone et Firefox : jsQR prend le relais. */
type Detector = { detect: (source: CanvasImageSource) => Promise<{ rawValue: string }[]> };
type DetectorClass = new (options: { formats: string[] }) => Detector;

function nativeDetector(): Detector | null {
  const Native = (window as unknown as { BarcodeDetector?: DetectorClass }).BarcodeDetector;
  try {
    return Native ? new Native({ formats: ["qr_code"] }) : null;
  } catch {
    return null;
  }
}

const INTERVAL_MS = 160;

/** Lecture d'un QR code par l'appareil photo arrière (bloc 7.1, E69), avec une saisie de secours
 * (code tapé ou douchette). Le flux de la caméra s'arrête dès qu'un code est lu ou à la fermeture. */
export function QrScanner({
  open,
  title,
  onResult,
  onClose,
}: {
  open: boolean;
  title: string;
  onResult: (text: string) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const video = useRef<HTMLVideoElement | null>(null);
  const [problem, setProblem] = useState<Problem>(null);
  const [manual, setManual] = useState("");
  const done = useRef(false);
  const report = useRef(onResult);
  useEffect(() => {
    report.current = onResult;
  }, [onResult]);

  useEffect(() => {
    if (!open) return;
    done.current = false;
    let stream: MediaStream | null = null;
    let timer: number | undefined;
    let cancelled = false;
    const canvas = document.createElement("canvas");
    const detector = nativeDetector();

    const finish = (text: string) => {
      if (done.current) return; // un même QR vu sur plusieurs images : une seule lecture
      done.current = true;
      if (timer) window.clearInterval(timer);
      stream?.getTracks().forEach((track) => track.stop());
      try {
        navigator.vibrate?.(80);
      } catch {
        // vibration indisponible
      }
      report.current(text);
    };

    const scan = async () => {
      const element = video.current;
      if (!element || element.readyState < 2 || done.current) return;
      if (detector) {
        const found = await detector.detect(element).catch(() => []);
        if (found[0]?.rawValue) finish(found[0].rawValue);
        return;
      }
      canvas.width = element.videoWidth;
      canvas.height = element.videoHeight;
      const context = canvas.getContext("2d", { willReadFrequently: true });
      if (!context || !canvas.width) return;
      context.drawImage(element, 0, 0, canvas.width, canvas.height);
      const image = context.getImageData(0, 0, canvas.width, canvas.height);
      const code = jsQR(image.data, image.width, image.height, { inversionAttempts: "dontInvert" });
      if (code?.data) finish(code.data);
    };

    (async () => {
      if (!navigator.mediaDevices?.getUserMedia) {
        setProblem("unavailable");
        return;
      }
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: "environment" } },
          audio: false,
        });
      } catch (error) {
        const name = (error as { name?: string }).name;
        setProblem(
          name === "NotAllowedError" || name === "SecurityError"
            ? "denied"
            : name === "NotFoundError" || name === "OverconstrainedError"
              ? "notFound"
              : "failed",
        );
        return;
      }
      if (cancelled) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      setProblem(null);
      const element = video.current;
      if (element) {
        element.srcObject = stream;
        // play() rend une promesse dans les navigateurs (rien dans certains environnements).
        void Promise.resolve(element.play?.()).catch(() => undefined);
      }
      timer = window.setInterval(() => void scan(), INTERVAL_MS);
    })();

    return () => {
      cancelled = true;
      if (timer) window.clearInterval(timer);
      stream?.getTracks().forEach((track) => track.stop());
    };
  }, [open]);

  const submit = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    const text = manual.trim();
    if (text) {
      setManual("");
      onResult(text);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
        </DialogHeader>
        <div className="grid gap-3">
          {problem ? (
            <p
              role="alert"
              className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
            >
              {t(`scan.problems.${problem}`)}
            </p>
          ) : (
            <div className="relative overflow-hidden rounded-lg bg-black">
              <video
                ref={video}
                className="aspect-square w-full object-cover"
                muted
                playsInline
                aria-label={t("scan.camera")}
              />
              <span
                aria-hidden
                className="pointer-events-none absolute inset-[18%] rounded-lg border-2 border-white/80"
              />
            </div>
          )}
          <p className="text-sm text-muted-foreground">{t("scan.hint")}</p>
          <div className="grid gap-1">
            <Label htmlFor="qr-manual">{t("scan.manual")}</Label>
            <Input
              id="qr-manual"
              value={manual}
              placeholder={t("scan.manualPlaceholder")}
              onChange={(event) => setManual(event.target.value)}
              onKeyDown={submit}
            />
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
