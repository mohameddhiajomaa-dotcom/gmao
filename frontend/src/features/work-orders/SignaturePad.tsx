import { useEffect, useRef, type PointerEvent } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";

type Props = {
  /** Image PNG (data URL) après chaque trait, `null` après « Effacer ». */
  onChange: (image: string | null) => void;
  disabled?: boolean;
};

/** Zone de signature au doigt ou à la souris (canvas, événements « pointer »), sans bibliothèque. */
export function SignaturePad({ onChange, disabled = false }: Props) {
  const { t } = useTranslation();
  const canvas = useRef<HTMLCanvasElement>(null);
  const drawing = useRef(false);

  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (!context || !canvas.current) return;
    context.fillStyle = "#ffffff";
    context.fillRect(0, 0, canvas.current.width, canvas.current.height);
  }, []);

  function point(event: PointerEvent<HTMLCanvasElement>) {
    const element = canvas.current;
    if (!element) return { x: 0, y: 0 };
    const box = element.getBoundingClientRect();
    const scaleX = box.width ? element.width / box.width : 1;
    const scaleY = box.height ? element.height / box.height : 1;
    return { x: (event.clientX - box.left) * scaleX, y: (event.clientY - box.top) * scaleY };
  }

  function start(event: PointerEvent<HTMLCanvasElement>) {
    if (disabled) return;
    const context = canvas.current?.getContext("2d");
    if (!context) return;
    drawing.current = true;
    canvas.current?.setPointerCapture?.(event.pointerId);
    const { x, y } = point(event);
    context.lineWidth = 2.5;
    context.lineCap = "round";
    context.strokeStyle = "#111827";
    context.beginPath();
    context.moveTo(x, y);
  }

  function move(event: PointerEvent<HTMLCanvasElement>) {
    if (!drawing.current) return;
    const context = canvas.current?.getContext("2d");
    if (!context) return;
    const { x, y } = point(event);
    context.lineTo(x, y);
    context.stroke();
  }

  function end() {
    if (!drawing.current) return;
    drawing.current = false;
    onChange(canvas.current?.toDataURL("image/png") ?? null);
  }

  function clear() {
    const element = canvas.current;
    const context = element?.getContext("2d");
    if (element && context) {
      context.fillStyle = "#ffffff";
      context.fillRect(0, 0, element.width, element.height);
    }
    onChange(null);
  }

  return (
    <div className="grid gap-2">
      <canvas
        ref={canvas}
        width={600}
        height={180}
        aria-label={t("workOrders.closure.pad")}
        className="h-36 w-full max-w-xl touch-none rounded-md border bg-white"
        onPointerDown={start}
        onPointerMove={move}
        onPointerUp={end}
        onPointerLeave={end}
      />
      <div>
        <Button type="button" variant="ghost" size="sm" onClick={clear} disabled={disabled}>
          {t("workOrders.closure.clearPad")}
        </Button>
      </div>
    </div>
  );
}
