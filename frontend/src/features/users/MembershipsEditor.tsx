import { X } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { isApiError } from "@/lib/api/errors";
import { useMe } from "@/lib/auth/session";
import { useGrantRole, useRevokeRole, useRoleOptions, type Membership } from "./api";

const ALL_SITES = "";

type Props = { userId: string; memberships: Membership[]; canEdit: boolean };

/** Rôles d'un utilisateur par site (ou sur tous les sites). */
export function MembershipsEditor({ userId, memberships, canEdit }: Props) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const { data: roles } = useRoleOptions();
  const grant = useGrantRole();
  const revoke = useRevokeRole();
  const [site, setSite] = useState(ALL_SITES);
  const [role, setRole] = useState("");

  function siteLabel(membership: Membership) {
    return membership.site ? membership.site.code : t("users.allSites");
  }

  function reportError(error: unknown) {
    toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
  }

  async function add() {
    try {
      await grant.mutateAsync({ user: userId, site: site || null, role });
      setRole("");
    } catch (error) {
      const fieldError = isApiError(error) ? Object.values(error.errors ?? {}).flat()[0] : null;
      if (fieldError) toast.error(String(fieldError));
      else reportError(error);
    }
  }

  return (
    <section className="grid gap-3 border-t pt-4">
      <h3 className="text-sm font-semibold">{t("users.access")}</h3>
      {memberships.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("users.noAccess")}</p>
      ) : (
        <ul className="grid gap-1">
          {memberships.map((membership) => (
            <li key={membership.id} className="flex items-center justify-between gap-2 text-sm">
              <span>
                {membership.role.name} — {siteLabel(membership)}
              </span>
              {canEdit && (
                <Button
                  type="button"
                  size="icon"
                  variant="ghost"
                  aria-label={t("users.removeAccess", {
                    role: membership.role.name,
                    site: siteLabel(membership),
                  })}
                  onClick={() => void revoke.mutateAsync(membership.id).catch(reportError)}
                >
                  <X className="size-4" aria-hidden />
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {canEdit && (
        <div className="grid grid-cols-[1fr_1fr_auto] items-end gap-2">
          <Field id="membership-site" label={t("users.accessSite")}>
            <NativeSelect
              id="membership-site"
              className="w-full"
              value={site}
              onChange={(event) => setSite(event.target.value)}
            >
              <NativeSelectOption value={ALL_SITES}>{t("users.allSites")}</NativeSelectOption>
              {(me?.sites ?? []).map((option) => (
                <NativeSelectOption key={option.id} value={option.id}>
                  {option.code} — {option.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="membership-role" label={t("users.accessRole")}>
            <NativeSelect
              id="membership-role"
              className="w-full"
              value={role}
              onChange={(event) => setRole(event.target.value)}
            >
              <NativeSelectOption value="">{t("users.chooseRole")}</NativeSelectOption>
              {(roles ?? []).map((option) => (
                <NativeSelectOption key={option.id} value={option.id}>
                  {option.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Button type="button" disabled={!role || grant.isPending} onClick={() => void add()}>
            {t("users.addAccess")}
          </Button>
        </div>
      )}
    </section>
  );
}
