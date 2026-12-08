import { useNavigate } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { allPages, visibleModules } from "@/components/layout/modules";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useMe } from "@/lib/auth/session";
import { cn } from "@/lib/utils";
import { useGlobalSearch } from "./api";
import { setPaletteOpen, usePaletteOpen } from "./palette-store";

type Entry = { key: string; group: string; label: string; sublabel?: string; link: string };

const DEBOUNCE_MS = 250;

function plain(text: string): string {
  return text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
}

/** Palette Ctrl+K : recherche dans tous les objets autorisés et accès rapide aux pages. */
export function CommandPalette() {
  const open = usePaletteOpen();

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen(true);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  return (
    <Dialog open={open} onOpenChange={setPaletteOpen}>
      <DialogContent className="top-24 translate-y-0 gap-0 p-0 sm:max-w-xl">
        {/* Contenu recréé à chaque ouverture : saisie et sélection repartent de zéro. */}
        {open && <PaletteBody />}
      </DialogContent>
    </Dialog>
  );
}

function PaletteBody() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  const [active, setActive] = useState(0);
  const { data: results = [] } = useGlobalSearch(debounced);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(query.trim()), DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [query]);

  const needle = plain(query.trim());
  const pages: Entry[] = needle
    ? allPages(visibleModules(me))
        .filter((item) => plain(t(item.labelKey)).includes(needle))
        .map((item) => ({
          key: `page:${item.to}`,
          group: t("search.pages"),
          label: t(item.labelKey),
          link: item.to,
        }))
    : [];
  const found: Entry[] = debounced
    ? results.map((result) => ({
        key: `${result.type}:${result.id}`,
        group: result.type_label,
        label: result.label,
        sublabel: [result.code, result.sublabel].filter(Boolean).join(" · "),
        link: result.link,
      }))
    : [];
  const entries = [...found, ...pages];
  const current = Math.min(active, Math.max(entries.length - 1, 0));

  async function choose(entry: Entry | undefined) {
    if (!entry) return;
    setPaletteOpen(false);
    await navigate({ to: entry.link });
  }

  function onKeyDown(event: React.KeyboardEvent) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive(Math.min(current + 1, entries.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive(Math.max(current - 1, 0));
    } else if (event.key === "Enter") {
      event.preventDefault();
      void choose(entries[current]);
    }
  }

  const groups = [...new Set(entries.map((entry) => entry.group))];

  return (
    <>
      <DialogTitle className="sr-only">{t("search.title")}</DialogTitle>
      <div className="border-b p-3">
        <label htmlFor="palette-input" className="sr-only">
          {t("search.inputLabel")}
        </label>
        <Input
          id="palette-input"
          autoFocus
          placeholder={`${t("search.placeholder")}…`}
          value={query}
          role="combobox"
          aria-expanded={entries.length > 0}
          aria-controls="palette-results"
          aria-activedescendant={entries[current] ? `palette-${current}` : undefined}
          onChange={(event) => {
            setQuery(event.target.value);
            setActive(0);
          }}
          onKeyDown={onKeyDown}
        />
      </div>
      <div id="palette-results" role="listbox" className="max-h-96 overflow-y-auto p-2">
        {query.trim().length > 0 && entries.length === 0 && (
          <p className="p-3 text-sm text-muted-foreground">
            {query.trim().length < 2 ? t("search.tooShort") : t("search.noResult")}
          </p>
        )}
        {groups.map((group) => (
          <div key={group} role="group" aria-label={group} className="grid gap-0.5 pb-2">
            <p className="px-2 py-1 text-xs font-semibold uppercase text-muted-foreground">
              {group}
            </p>
            {entries.map((entry, index) =>
              entry.group === group ? (
                <div
                  key={entry.key}
                  id={`palette-${index}`}
                  role="option"
                  aria-selected={index === current}
                  className={cn(
                    "cursor-pointer rounded-md px-2 py-1.5 text-sm",
                    index === current && "bg-accent",
                  )}
                  onMouseEnter={() => setActive(index)}
                  onClick={() => void choose(entry)}
                >
                  <span className="font-medium">{entry.label}</span>
                  {entry.sublabel && (
                    <span className="ml-2 text-xs text-muted-foreground">{entry.sublabel}</span>
                  )}
                </div>
              ) : null,
            )}
          </div>
        ))}
      </div>
    </>
  );
}
