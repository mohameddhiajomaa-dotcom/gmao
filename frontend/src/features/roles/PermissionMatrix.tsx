import { useTranslation } from "react-i18next";
import { Checkbox } from "@/components/ui/checkbox";
import type { PermissionCatalog } from "./api";

const STANDARD = ["view", "add", "change", "delete"] as const;

type Props = {
  catalog: PermissionCatalog;
  value: string[];
  readOnly: boolean;
  onChange: (codes: string[]) => void;
};

/** Matrice des permissions d'un rôle : un bloc par module, une ligne par objet. */
export function PermissionMatrix({ catalog, value, readOnly, onChange }: Props) {
  const { t } = useTranslation();
  const selected = new Set(value);

  function toggle(code: string, checked: boolean) {
    const next = new Set(selected);
    if (checked) next.add(code);
    else next.delete(code);
    onChange([...next]);
  }

  function box(code: string, label: string) {
    return (
      <Checkbox
        aria-label={label}
        checked={selected.has(code)}
        disabled={readOnly}
        onCheckedChange={(checked) => toggle(code, checked === true)}
      />
    );
  }

  return (
    <div className="grid gap-6">
      {catalog.map((module) => (
        <section key={module.app_label} className="grid gap-2">
          <h2 className="text-lg font-semibold">{module.app_name}</h2>
          <div className="overflow-x-auto rounded-md border">
            <table className="w-full text-sm">
              <thead className="bg-muted/50 text-left">
                <tr>
                  <th className="p-2 font-medium">{t("roles.object")}</th>
                  {STANDARD.map((action) => (
                    <th key={action} className="p-2 text-center font-medium">
                      {t(`roles.actions.${action}`)}
                    </th>
                  ))}
                  <th className="p-2 font-medium">{t("roles.otherPermissions")}</th>
                </tr>
              </thead>
              <tbody>
                {module.models.map((model) => {
                  const byAction = new Map(model.permissions.map((p) => [p.action, p]));
                  const others = model.permissions.filter(
                    (p) => !(STANDARD as readonly string[]).includes(p.action),
                  );
                  return (
                    <tr key={model.model} className="border-t">
                      <td className="p-2 capitalize">{model.name}</td>
                      {STANDARD.map((action) => {
                        const permission = byAction.get(action);
                        return (
                          <td key={action} className="p-2 text-center">
                            {permission &&
                              box(
                                permission.code,
                                `${t(`roles.actions.${action}`)} — ${model.name}`,
                              )}
                          </td>
                        );
                      })}
                      <td className="p-2">
                        <div className="flex flex-wrap gap-3">
                          {others.map((permission) => (
                            <label key={permission.code} className="flex items-center gap-1">
                              {box(permission.code, `${permission.name} — ${model.name}`)}
                              <span>{permission.name}</span>
                            </label>
                          ))}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      ))}
    </div>
  );
}
