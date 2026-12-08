/** Redirection après connexion : seulement un chemin interne de l'application (audit, défaut 1). */
export function safeRedirect(value: string | undefined): string {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.includes("\\")) {
    return "/";
  }
  return value;
}
