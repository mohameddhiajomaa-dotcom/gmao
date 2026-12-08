import { api } from "./client";

type LooseRequest = (
  path: string,
  init: Record<string, unknown>,
) => Promise<{ data?: unknown; error?: unknown; response: Response }>;

// Chemins dynamiques (export de n'importe quelle liste) : appel non typé du client API,
// qui garde l'authentification et le rafraîchissement du jeton.
const looseGet = api.GET as unknown as LooseRequest;
const loosePost = api.POST as unknown as LooseRequest;

function filenameFrom(response: Response, fallback: string): string {
  const header = response.headers.get("Content-Disposition") ?? "";
  const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(header);
  return match ? decodeURIComponent(match[1]) : fallback;
}

/** Télécharge un fichier protégé (requête authentifiée) et l'enregistre sous son nom. */
export async function downloadFile(
  path: string,
  fallbackName: string,
  query: Record<string, string | undefined> = {},
): Promise<void> {
  const { data, error, response } = await looseGet(path, {
    params: { query },
    parseAs: "blob",
  });
  if (error || !(data instanceof Blob)) throw error ?? new Error("Téléchargement impossible");
  save(data, filenameFrom(response, fallbackName));
}

function save(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

/** Envoie un corps JSON et enregistre le fichier renvoyé (ex. planche d'étiquettes PDF). */
export async function postForFile(path: string, body: object, fallbackName: string): Promise<void> {
  const { data, error, response } = await loosePost(path, { body, parseAs: "blob" });
  if (error || !(data instanceof Blob)) throw error ?? new Error("Téléchargement impossible");
  save(data, filenameFrom(response, fallbackName));
}

/** Envoie un formulaire multipart (fichiers compris) ; renvoie la réponse JSON. */
export async function uploadForm<T>(
  path: string,
  fields: Record<string, string | Blob | undefined>,
): Promise<T> {
  const { data, error } = await loosePost(path, {
    body: fields,
    bodySerializer: (body: Record<string, string | Blob | undefined>) => {
      const form = new FormData();
      for (const [key, value] of Object.entries(body)) {
        if (value !== undefined) form.append(key, value);
      }
      return form;
    },
  });
  if (error || !data) throw error ?? new Error("Envoi impossible");
  return data as T;
}
