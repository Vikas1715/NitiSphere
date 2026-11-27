/** Downloads page chunks in the background once the browser is idle, so navigation feels instant. Safe to call repeatedly. */
let started = false;
export function prefetchPages() {
  if (started) return; started = true;
  const loaders = [() => import("../pages/workspace/Workspace"), () => import("../pages/ProjectsPage"), () => import("../pages/NewProject"), () => import("../pages/TasksPage"),
                   () => import("../pages/NotificationsPage"), () => import("../pages/TeamPage"), () => import("../pages/ReportsPage"), () => import("../pages/SettingsPage")];
  const idle: (cb: () => void) => void = (window as any).requestIdleCallback ? (cb) => (window as any).requestIdleCallback(cb, { timeout: 4000 }) : (cb) => setTimeout(cb, 1500);
  const next = (i: number) => { if (i >= loaders.length) return; idle(() => { loaders[i]().catch(() => {}).finally(() => next(i + 1)); }); };
  next(0);
}
