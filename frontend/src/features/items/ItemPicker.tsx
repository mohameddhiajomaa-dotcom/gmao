import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api/client";

const DEBOUNCE_MS = 250;
const MAX_OPTIONS = 10;

export type ItemOption = { id: string; code: string; name: string };

/** Une saisie avec un chiffre ressemble à une référence (« 6205-2RS », « 0815-4471 »). */
function looksLikeReference(text: string) {
  return text.length >= 3 && /\d/.test(text);
}

async function findItems(text: string): Promise<ItemOption[]> {
  const byText = api.GET("/api/v1/items/", {
    params: { query: { search: text, page_size: MAX_OPTIONS } },
  });
  const byReference = looksLikeReference(text)
    ? api.GET("/api/v1/items/by-reference/", { params: { query: { ref: text } } })
    : Promise.resolve({ data: [] });
  const [listed, referenced] = await Promise.all([byText, byReference]);
  const found = new Map<string, ItemOption>();
  for (const row of referenced.data ?? []) {
    const { id, code = "", name = "" } = row.item;
    found.set(id, { id, code, name });
  }
  for (const item of listed.data?.results ?? []) {
    const { id, code = "", name = "" } = item;
    found.set(id, { id, code, name });
  }
  return [...found.values()].slice(0, MAX_OPTIONS);
}

type Props = {
  id: string;
  label?: string;
  value: ItemOption | null;
  onChange: (item: ItemOption | null) => void;
  /** Article à écarter (l'article lui-même, pour une équivalence). */
  excludeId?: string;
  disabled?: boolean;
};

/** Choix d'un article par son code, sa désignation ou n'importe laquelle de ses références. */
export function ItemPicker({ id, label, value, onChange, excludeId, disabled = false }: Props) {
  const { t } = useTranslation();
  const [text, setText] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(text.trim()), DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [text]);
  const { data: options = [], isFetching } = useQuery({
    queryKey: ["items", "picker", debounced],
    enabled: debounced.length >= 2 && !value,
    queryFn: () => findItems(debounced),
  });
  const visible = options.filter((option) => option.id !== excludeId);
  const listId = `${id}-options`;

  if (value) {
    return (
      <div className="grid gap-1.5">
        {label && <Label htmlFor={id}>{label}</Label>}
        <div className="flex items-center gap-2 rounded-md border px-3 py-2 text-sm">
          <span id={id} className="flex-1">
            <span className="font-mono">{value.code}</span> · {value.name}
          </span>
          {!disabled && (
            <Button type="button" variant="ghost" size="sm" onClick={() => onChange(null)}>
              {t("items.picker.change")}
            </Button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="grid gap-1.5">
      {label && <Label htmlFor={id}>{label}</Label>}
      <Input
        id={id}
        role="combobox"
        aria-expanded={visible.length > 0}
        aria-controls={listId}
        autoComplete="off"
        disabled={disabled}
        placeholder={t("items.picker.placeholder")}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      {debounced.length >= 2 && (
        <ul id={listId} role="listbox" className="grid max-h-60 gap-0.5 overflow-y-auto text-sm">
          {visible.map((option) => (
            <li
              key={option.id}
              role="option"
              aria-selected={false}
              tabIndex={0}
              className="cursor-pointer rounded-md px-2 py-1.5 hover:bg-accent focus:bg-accent"
              onClick={() => onChange(option)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onChange(option);
                }
              }}
            >
              <span className="font-mono">{option.code}</span> · {option.name}
            </li>
          ))}
          {!isFetching && visible.length === 0 && (
            <li className="px-2 py-1.5 text-muted-foreground">{t("items.picker.none")}</li>
          )}
        </ul>
      )}
    </div>
  );
}
