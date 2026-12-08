import { useEffect, useState } from "react";

/** Valeur qui ne suit `value` qu'après `delay` ms sans changement (recherches : audit, défaut 4). */
export function useDebouncedValue<T>(value: T, delay = 300): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delay);
    return () => window.clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}
