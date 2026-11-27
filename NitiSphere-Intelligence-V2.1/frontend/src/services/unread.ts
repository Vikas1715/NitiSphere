import { useEffect, useSyncExternalStore } from "react";
import { api } from "./api";

/**
 * One shared unread-notification counter for the whole app (top-bar bell, sidebar badge, notification page).
 * Everything reads the same number, so marking a notification as read updates every red badge immediately.
 * Changes are applied optimistically first and then confirmed with the server.
 */
let count = 0;
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());
const subscribe = (l: () => void) => { listeners.add(l); return () => { listeners.delete(l); }; };
const snapshot = () => count;

export const unreadStore = {
  set(n: number) { const v = Math.max(0, n); if (v !== count) { count = v; emit(); } },
  adjust(delta: number) { unreadStore.set(count + delta); },
  async refresh() {
    try { unreadStore.set((await api.get<{ unread: number }>("/api/notifications/unread-count")).unread); } catch { /* keep last value */ }
  },
};

export function useUnread() {
  const unread = useSyncExternalStore(subscribe, snapshot, snapshot);
  return { unread, reload: unreadStore.refresh };
}

/** Mount once (in the app layout): loads the count, polls, and refreshes when the tab regains focus. */
export function useUnreadSync(active: boolean, ms = 15000) {
  useEffect(() => {
    if (!active) return;
    unreadStore.refresh();
    const id = setInterval(() => { if (!document.hidden) unreadStore.refresh(); }, ms);
    const onVis = () => { if (!document.hidden) unreadStore.refresh(); };
    window.addEventListener("focus", onVis); document.addEventListener("visibilitychange", onVis);
    return () => { clearInterval(id); window.removeEventListener("focus", onVis); document.removeEventListener("visibilitychange", onVis); };
  }, [active, ms]);
}
