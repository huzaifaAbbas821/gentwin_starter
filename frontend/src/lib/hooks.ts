"use client";
import { useEffect, useSyncExternalStore } from "react";
import { useStore } from "./store";

const noop = () => () => {};
/** true only after hydration (avoids localStorage/SSR mismatch) */
export const useMounted = () => useSyncExternalStore(noop, () => true, () => false);
/** read ?name=value from the URL without needing a Suspense boundary */
export const useQueryParam = (name: string) =>
  useSyncExternalStore(noop, () => new URLSearchParams(window.location.search).get(name), () => null);
/** true until the first state has arrived from the backend (shows the skeletons) */
export function useSimulatedLoad() {
  return !useStore((s) => s.loaded);
}
/** Keep the page in step with the backend: load now, then every `ms` (other users' changes, AI alerts). */
export function useLiveSync(ms = 8000) {
  const token = useStore((s) => s.token);
  const refresh = useStore((s) => s.refresh);
  useEffect(() => {
    if (!token) return;
    refresh();
    const t = setInterval(() => { if (document.visibilityState === "visible") refresh(); }, ms);
    return () => clearInterval(t);
  }, [token, refresh, ms]);
}
