import { useCallback, useEffect, useRef, useState } from "react";

/** Small stale-while-revalidate cache shared by pages that pass a `cacheKey`. Cleared on sign-out. */
const cache = new Map<string, unknown>();
export const clearAsyncCache = () => cache.clear();

/**
 * Loads data and re-loads when `deps` change.
 * - `loading` is true only while there is nothing to show yet; later reloads (after an edit, polling) are silent, so
 *   the page no longer flashes a spinner and jumps to the top after every action.
 * - With `cacheKey`, the last result is shown instantly on the next visit while fresh data loads in the background.
 * - `keepPrevious` (for filters/search) keeps showing the old list while the new one loads instead of blanking the page.
 * - A response that arrives after a newer request was started (or after unmount) is ignored.
 */
export function useAsync<T>(fn: () => Promise<T>, deps: any[] = [], cacheKey?: string, keepPrevious = false) {
  const cached = cacheKey ? (cache.get(cacheKey) as T | undefined) : undefined;
  const [data, setDataState] = useState<T | null>(cached ?? null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(cached === undefined);
  const dataRef = useRef<T | null>(cached ?? null);
  const seq = useRef(0);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  const setData = useCallback((v: T | null | ((prev: T | null) => T | null)) => {
    const next = typeof v === "function" ? (v as (p: T | null) => T | null)(dataRef.current) : v;
    dataRef.current = next; setDataState(next);
    if (cacheKey && next !== null) cache.set(cacheKey, next);
  }, [cacheKey]);

  const reload = useCallback(async (silent: unknown = false) => {
    const mine = ++seq.current;
    if (silent !== true && dataRef.current === null) setLoading(true);
    try {
      const r = await fn();
      if (!alive.current || mine !== seq.current) return;
      setData(r); setError(null);
    } catch (e: any) {
      if (!alive.current || mine !== seq.current) return;
      setError(e.message || "Failed to load");
    } finally {
      if (alive.current && mine === seq.current) setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  const first = useRef(true);
  useEffect(() => {
    // Changed parameters (not the first mount) start from a clean slate so data of the previous query is never shown.
    if (!first.current && !keepPrevious && !(cacheKey && cache.has(cacheKey))) { dataRef.current = null; setDataState(null); setLoading(true); }
    first.current = false;
    reload(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reload]);
  return { data, error, loading, reload, setData };
}
