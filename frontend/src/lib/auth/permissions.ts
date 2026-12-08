import { useMe, type Me } from "./session";

/** Vrai si l'utilisateur détient `perm` sur `siteId` (ou sur au moins un site si `siteId` est absent). */
export function hasPerm(me: Me | undefined, perm: string, siteId?: string | null): boolean {
  if (!me) return false;
  if (me.is_superuser) return true;
  if ((me.permissions["*"] ?? []).includes(perm)) return true;
  if (siteId) return (me.permissions[siteId] ?? []).includes(perm);
  return Object.values(me.permissions).some((perms) => perms.includes(perm));
}

export function usePermission(perm: string, siteId?: string | null): boolean {
  const { data } = useMe();
  return hasPerm(data, perm, siteId);
}

/**
 * Vrai si `perm` vaut sur tous les sites (rôle sans site, ou super-administrateur).
 * L'API l'exige pour écrire dans les référentiels de l'organisation.
 */
export function hasOrgPerm(me: Me | undefined, perm: string): boolean {
  if (!me) return false;
  return me.is_superuser || (me.permissions["*"] ?? []).includes(perm);
}

export function useOrgPermission(perm: string): boolean {
  const { data } = useMe();
  return hasOrgPerm(data, perm);
}
