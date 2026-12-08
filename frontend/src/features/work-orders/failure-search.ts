import type { FailureNode } from "./closure-api";

/** Texte sans accents ni casse, pour chercher « degagement » dans « Dégagement d'huile ». */
export function fold(value: string): string {
  return value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

export type ModeMatch = { cls: FailureNode; mode: FailureNode; synonym: string | null };

/** Modes (niveau Problème) dont le code, le libellé ou un synonyme contient la recherche. */
export function searchModes(tree: FailureNode[], query: string): ModeMatch[] {
  const needle = fold(query.trim());
  if (needle.length < 2) return [];
  const rows: ModeMatch[] = [];
  for (const cls of tree) {
    for (const mode of cls.children) {
      if (fold(`${mode.code} ${mode.label}`).includes(needle)) {
        rows.push({ cls, mode, synonym: null });
        continue;
      }
      const synonym = (mode.synonyms ?? []).find((value) => fold(value).includes(needle));
      if (synonym) rows.push({ cls, mode, synonym });
    }
  }
  return rows.slice(0, 8);
}
