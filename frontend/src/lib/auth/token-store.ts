type Listener = () => void;

let accessToken: string | null = null;
const listeners = new Set<Listener>();

/** Jeton d'accès gardé en mémoire uniquement (jamais dans localStorage). */
export const tokenStore = {
  get: (): string | null => accessToken,
  set(token: string | null): void {
    accessToken = token;
    listeners.forEach((listener) => listener());
  },
  subscribe(listener: Listener): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
};
