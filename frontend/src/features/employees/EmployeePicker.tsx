import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api/client";

const DEBOUNCE_MS = 250;

export type EmployeeOption = { id: string; employee_number: string; full_name: string };

type Props = {
  id: string;
  label?: string;
  value: EmployeeOption | null;
  onChange: (employee: EmployeeOption | null) => void;
  /** Limite au personnel d'un site (chef d'équipe, intervenants d'un OT). */
  site?: string | null;
  /** Personne à écarter (soi-même comme responsable). */
  excludeId?: string;
  disabled?: boolean;
};

/** Choix d'une personne active par son nom ou son matricule. */
export function EmployeePicker({
  id,
  label,
  value,
  onChange,
  site,
  excludeId,
  disabled = false,
}: Props) {
  const { t } = useTranslation();
  const [text, setText] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(text.trim()), DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [text]);
  const { data: options = [], isFetching } = useQuery({
    queryKey: ["employees", "picker", debounced, site ?? "all"],
    enabled: debounced.length >= 2 && !value,
    queryFn: async () => {
      const { data } = await api.GET("/api/v1/employees/", {
        params: {
          query: { search: debounced, status: "ACTIVE", site: site ?? undefined, page_size: 10 },
        },
      });
      return (data?.results ?? []).map((row) => ({
        id: row.id,
        employee_number: row.employee_number,
        full_name: row.full_name,
      }));
    },
  });
  const visible = options.filter((option) => option.id !== excludeId);
  const listId = `${id}-options`;

  if (value) {
    return (
      <div className="grid gap-1.5">
        {label && <Label htmlFor={id}>{label}</Label>}
        <div className="flex items-center gap-2 rounded-md border px-3 py-2 text-sm">
          <span id={id} className="flex-1">
            {value.full_name}{" "}
            <span className="font-mono text-muted-foreground">{value.employee_number}</span>
          </span>
          {!disabled && (
            <Button type="button" variant="ghost" size="sm" onClick={() => onChange(null)}>
              {t("employees.picker.change")}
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
        placeholder={t("employees.picker.placeholder")}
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
              {option.full_name}{" "}
              <span className="font-mono text-muted-foreground">{option.employee_number}</span>
            </li>
          ))}
          {!isFetching && visible.length === 0 && (
            <li className="px-2 py-1.5 text-muted-foreground">{t("employees.picker.none")}</li>
          )}
        </ul>
      )}
    </div>
  );
}
