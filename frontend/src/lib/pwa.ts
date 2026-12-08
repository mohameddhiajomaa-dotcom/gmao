import { toast } from "sonner";
import i18n from "@/lib/i18n";

/** Options de `registerSW` (vite-plugin-pwa) dont l'application se sert. */
type RegisterOptions = { onNeedRefresh?: () => void; onOfflineReady?: () => void };
type Register = (options: RegisterOptions) => (reloadPage?: boolean) => Promise<void>;

/**
 * Service worker de l'application installable (lot 26.2, E81). Une nouvelle version n'est pas
 * chargée d'office : un message propose « Recharger », pour ne pas interrompre une saisie (une
 * signature en cours, par exemple). Les saisies du terrain, elles, sont déjà en base locale.
 */
export function registerPwa(register: Register) {
  const update = register({
    onNeedRefresh() {
      toast(i18n.t("pwa.needRefresh"), {
        duration: Number.POSITIVE_INFINITY,
        action: { label: i18n.t("pwa.reload"), onClick: () => void update(true) },
      });
    },
    onOfflineReady() {
      toast.success(i18n.t("pwa.offlineReady"));
    },
  });
  return update;
}
