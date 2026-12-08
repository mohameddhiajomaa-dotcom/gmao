import { useTranslation } from "react-i18next";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { companyTypeEnumValues } from "@/lib/api/schema";
import type { CompanyType } from "./api";

type Props = {
  idPrefix: string;
  value: CompanyType[];
  onChange: (types: CompanyType[]) => void;
  disabled?: boolean;
};

/** Cases à cocher des types d'un tiers (au moins un est exigé par l'API). */
export function TypeCheckboxes({ idPrefix, value, onChange, disabled }: Props) {
  const { t } = useTranslation();
  return (
    <div className="grid grid-cols-2 gap-2">
      {companyTypeEnumValues.map((type) => {
        const id = `${idPrefix}-${type}`;
        return (
          <div key={type} className="flex items-center gap-2">
            <Checkbox
              id={id}
              checked={value.includes(type)}
              disabled={disabled}
              onCheckedChange={(checked) =>
                onChange(checked === true ? [...value, type] : value.filter((v) => v !== type))
              }
            />
            <Label htmlFor={id} className="font-normal">
              {t(`companies.types.${type}`)}
            </Label>
          </div>
        );
      })}
    </div>
  );
}
