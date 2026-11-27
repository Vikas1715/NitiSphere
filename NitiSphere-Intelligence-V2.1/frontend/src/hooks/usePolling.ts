import { useEffect, useRef } from "react";

/**
 * Calls `fn` while `active` is true, starting at `ms` and slowing down gradually (up to `maxMs`) so long-running work
 * does not hammer the API. Pauses while the browser tab is hidden and refreshes once when it becomes visible again.
 */
export function usePolling(fn: () => void, active: boolean, ms = 2500, maxMs = 8000) {
  const saved = useRef(fn);
  saved.current = fn;
  useEffect(() => {
    if (!active) return;
    let stopped = false; let delay = ms; let timer: ReturnType<typeof setTimeout>;
    const tick = () => {
      if (stopped) return;
      if (!document.hidden) { saved.current(); delay = Math.min(Math.round(delay * 1.25), maxMs); }
      timer = setTimeout(tick, delay);
    };
    const onVisible = () => { if (!document.hidden && !stopped) { clearTimeout(timer); delay = ms; saved.current(); timer = setTimeout(tick, delay); } };
    document.addEventListener("visibilitychange", onVisible);
    timer = setTimeout(tick, delay);
    return () => { stopped = true; clearTimeout(timer); document.removeEventListener("visibilitychange", onVisible); };
  }, [active, ms, maxMs]);
}
