import { XIcon } from "lucide-react";
import { useState, type ClipboardEvent, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { splitSerials } from "./api";

/** Saisie des n° de série : Entrée ou virgule ajoute (douchette comprise), un collage d'une
 *  liste ajoute chaque n° ; les doublons sont ignorés. `expected` affiche « 2 / 3 ». */
export function SerialNumbersInput({
  id,
  label,
  value,
  onChange,
  expected,
  error,
}: {
  id: string;
  label?: string;
  value: string[];
  onChange: (value: string[]) => void;
  expected?: number;
  error?: string;
}) {
  const { t } = useTranslation();
  const [text, setText] = useState("");

  function add(raw: string) {
    const fresh = splitSerials(raw).filter((number) => !value.includes(number));
    const unique = [...new Set(fresh)];
    if (unique.length) onChange([...value, ...unique]);
    setText("");
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter" || event.key === "," || event.key === ";") {
      event.preventDefault();
      add(text);
    } else if (event.key === "Backspace" && !text && value.length) {
      onChange(value.slice(0, -1));
    }
  }

  function onPaste(event: ClipboardEvent<HTMLInputElement>) {
    const pasted = event.clipboardData.getData("text");
    if (/[,;\s]/.test(pasted.trim())) {
      event.preventDefault();
      add(`${text} ${pasted}`);
    }
  }

  const counter = expected != null ? `${value.length} / ${expected}` : String(value.length);
  return (
    <div className="grid gap-1.5">
      <div className="flex items-center justify-between gap-2">
        <Label htmlFor={id}>{label ?? t("serials.numbers")}</Label>
        <span
          data-testid={`${id}-counter`}
          className={
            expected != null && value.length !== expected
              ? "text-xs text-amber-700"
              : "text-xs text-muted-foreground"
          }
        >
          {counter}
        </span>
      </div>
      {value.length > 0 && (
        <ul className="flex flex-wrap gap-1" aria-label={t("serials.entered")}>
          {value.map((number) => (
            <li key={number}>
              <Badge variant="secondary" className="gap-1 font-mono">
                {number}
                <button
                  type="button"
                  className="rounded-sm opacity-70 hover:opacity-100"
                  aria-label={t("serials.remove", { number })}
                  onClick={() => onChange(value.filter((row) => row !== number))}
                >
                  <XIcon className="size-3" />
                </button>
              </Badge>
            </li>
          ))}
        </ul>
      )}
      <Input
        id={id}
        value={text}
        placeholder={t("serials.placeholder")}
        aria-invalid={Boolean(error) || undefined}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKeyDown}
        onPaste={onPaste}
        onBlur={() => text.trim() && add(text)}
      />
      {error && <p className="text-sm text-destructive">{error}</p>}
    </div>
  );
}
