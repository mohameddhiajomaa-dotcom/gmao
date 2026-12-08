import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api/client";

const DEBOUNCE_MS = 250;
const MAX_OPTIONS = 10;

export type AssetOption = { id: string; code: string; name: string; context?: string };

type Props = {
  id: string;
  label?: string;
  value: AssetOption | null;
  onChange: (asset: AssetOption | null) => void;
  siteId?: string | null;
  disabled?: boolean;
  /** Bloc 3.3 : limiter la recherche aux machines. */
  nodeType?: "MACHINE";
};

async function findAssets(
  text: string,
  siteId?: string | null,
  nodeType?: "MACHINE",
): Promise<AssetOption[]> {
  const { data } = await api.GET("/api/v1/assets/", {
    params: {
      query: {
        search: text,
        page_size: MAX_OPTIONS,
        site: siteId ?? undefined,
        node_type: nodeType,
      },
    },
  });
  return (data?.results ?? []).map((row) => {
    const place = row.location_path?.at(-1)?.name;
    const machine = row.machine?.code;
    return {
      id: row.id,
      code: row.code,
      name: row.name,
      context: [machine, place].filter(Boolean).join(" · "),
    };
  });
}

/** Choix d'une machine ou d'un composant par son code, sa désignation ou son n° de série. */
export function AssetPicker({
  id,
  label,
  value,
  onChange,
  siteId,
  disabled = false,
  nodeType,
}: Props) {
  const { t } = useTranslation();
  const [text, setText] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(text.trim()), DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [text]);
  const { data: options = [], isFetching } = useQuery({
    queryKey: ["assets", "picker", debounced, siteId ?? "all", nodeType ?? "any"],
    enabled: debounced.length >= 2 && !value,
    queryFn: () => findAssets(debounced, siteId, nodeType),
  });
  const listId = `${id}-options`;
  const shownLabel = label ?? t("assets.picker.label");

  if (value) {
    return (
      <div className="grid gap-1.5">
        <Label htmlFor={id}>{shownLabel}</Label>
        <div className="flex items-center gap-2 rounded-md border px-3 py-2 text-sm">
          <span id={id} className="flex-1">
            <span className="font-mono">{value.code}</span> · {value.name}
          </span>
          {!disabled && (
            <Button type="button" variant="ghost" size="sm" onClick={() => onChange(null)}>
              {t("assets.picker.change")}
            </Button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="grid gap-1.5">
      <Label htmlFor={id}>{shownLabel}</Label>
      <Input
        id={id}
        role="combobox"
        aria-expanded={options.length > 0}
        aria-controls={listId}
        autoComplete="off"
        disabled={disabled}
        placeholder={t("assets.picker.placeholder")}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      {debounced.length >= 2 && (
        <ul id={listId} role="listbox" className="grid max-h-60 gap-0.5 overflow-y-auto text-sm">
          {options.map((option) => (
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
              {option.context && <span className="text-muted-foreground"> — {option.context}</span>}
            </li>
          ))}
          {!isFetching && options.length === 0 && (
            <li className="px-2 py-1.5 text-muted-foreground">{t("assets.picker.none")}</li>
          )}
        </ul>
      )}
    </div>
  );
}
