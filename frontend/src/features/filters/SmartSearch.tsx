import { Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import type { Suggestion } from "./types";

/** Recherche intelligente : on tape « p3 », elle propose la machine, l'OT, la zone… ; chaque
 * choix devient une règle. « / » place le curseur dans la zone. */
export function SmartSearch({
  suggest,
  onPick,
  onText,
}: {
  suggest?: (text: string) => Promise<Suggestion[]>;
  onPick: (suggestion: Suggestion) => void;
  /** Recherche plein texte de la liste (facultatif). */
  onText?: (text: string) => void;
}) {
  const { t } = useTranslation();
  const [text, setText] = useState("");
  const [rows, setRows] = useState<Suggestion[]>([]);
  const [open, setOpen] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      const typing = target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
      if (event.key === "/" && !typing) {
        event.preventDefault();
        input.current?.focus();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    const query = text.trim();
    if (!suggest || query.length < 2) return;
    let alive = true;
    const timer = window.setTimeout(() => {
      void suggest(query).then((result) => alive && setRows(result));
    }, 250);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [text, suggest]);

  function pick(row: Suggestion) {
    onPick(row);
    setText("");
    setOpen(false);
  }

  const query = text.trim();
  return (
    <div className="relative min-w-56 flex-1">
      <Search
        className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
        aria-hidden
      />
      <input
        ref={input}
        type="search"
        role="combobox"
        aria-expanded={open && query.length >= 2}
        aria-label={t("filters.search")}
        placeholder={t("filters.search")}
        className="h-9 w-full rounded-md border border-input bg-background pr-3 pl-8 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => window.setTimeout(() => setOpen(false), 150)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && rows[0]) {
            event.preventDefault();
            pick(rows[0]);
          }
          if (event.key === "Escape") setOpen(false);
        }}
      />
      {open && query.length >= 2 && (
        <ul
          role="listbox"
          aria-label={t("filters.suggestions")}
          className="absolute z-40 mt-1 grid w-full max-w-md gap-0.5 rounded-md border bg-popover p-1 text-sm shadow-lg"
        >
          {rows.length === 0 && !onText && (
            <li className="px-2 py-1 text-muted-foreground">{t("filters.noSuggestion")}</li>
          )}
          {rows.map((row) => (
            <li
              key={`${row.field}:${row.value}`}
              role="option"
              aria-selected={false}
              className="cursor-pointer rounded px-2 py-1 hover:bg-muted"
              onMouseDown={(event) => {
                event.preventDefault();
                pick(row);
              }}
            >
              <span className="text-muted-foreground">{row.field_label} : </span>
              <span className="font-medium">{row.label}</span>
            </li>
          ))}
          {onText && (
            <li
              role="option"
              aria-selected={false}
              className="cursor-pointer rounded px-2 py-1 text-muted-foreground hover:bg-muted"
              onMouseDown={(event) => {
                event.preventDefault();
                onText(query);
                setText("");
                setOpen(false);
              }}
            >
              {t("filters.searchEverywhere", { text: query })}
            </li>
          )}
        </ul>
      )}
    </div>
  );
}
