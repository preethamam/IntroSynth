import { useLayoutEffect } from "react";
import { ask } from "./api";

/**
 * What the app shows, so that it can open again in the same way. It is kept by the Python side and not
 * by the browser, because the address of the app is a new one at each start.
 */
let view: Record<string, unknown> = {};
let timer: number | undefined;

export async function loadView() {
  view = await ask<Record<string, unknown>>("view").catch(() => ({}));
}

export function recall<T>(name: string) {
  return view[name] as T | undefined;
}

/** Undefined forgets the value. */
export function remember(name: string, value: unknown) {
  view[name] = value;
  clearTimeout(timer);
  timer = setTimeout(save, 400);
}

function save(closing = false) {
  clearTimeout(timer);
  timer = undefined;
  const body = JSON.stringify(view);
  // A page that is being closed can send only about 60 KB
  void fetch("/api/view", { method: "PUT", headers: { "Content-Type": "application/json" }, body, keepalive: closing && body.length < 50_000 }).catch(() => {});
}

window.addEventListener("pagehide", () => {
  if (timer !== undefined) save(true);
});

/** Go back to the earlier scroll position of a page once it is ready, and remember the new ones. */
export function useKeptScroll(name: string, ready: boolean) {
  useLayoutEffect(() => {
    if (!ready) return;
    window.scrollTo(0, recall<number>(name) ?? 0);
    const scrolled = () => remember(name, Math.round(window.scrollY));
    window.addEventListener("scroll", scrolled);
    return () => window.removeEventListener("scroll", scrolled);
  }, [name, ready]);
}
