import { type RefObject, useLayoutEffect } from "react";
import { ask, type Category, type PaperRow, type ProjectSummary } from "./api";

/** OpenRouter asks for US dollars everywhere. The number looks as it is usual in the user's region. */
export const money = (cost: number) => `${cost < 0.01 ? "< " : ""}US$\u00a0${Math.max(cost, 0.01).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export const SUBTITLE = "Cited introductions from your research papers";

/** The app runs in its own window, and not in a browser. */
export const inWindow = document.documentElement.classList.contains("window");

/**
 * What the app shows, so that it can open again in the same way. It is kept by the Python side and not
 * by the browser, because the address of the app is a new one at each start.
 */
let view: Record<string, unknown> = {};
let timer: number | undefined;

export async function loadView() {
  view = await ask<Record<string, unknown>>("view").catch(() => ({}));
  applyTheme(recall<Theme>("theme") ?? "");
}

export type Theme = "" | "light" | "dark"; // "": the same as the computer

export function applyTheme(theme: Theme) {
  document.documentElement.style.colorScheme = theme;
}

/** After a project was deleted: a new one may get the same ID, and must not show the old one's drafts. */
export function forgetProject(id: string) {
  for (const [name, value] of Object.entries(view)) {
    const about = [name.split(":")[1], value, (value as { name?: string })?.name, (value as { shown?: string })?.shown];
    if (about.some((text) => typeof text === "string" && (text === id || text.startsWith(`${id}/`) || text.startsWith(`#/project/${id}`)))) delete view[name];
  }
  remember("last", recall("last"));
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

export const titleOf = (paper: PaperRow) => paper.title || paper.file;

/** From A to Z, with numbers and signs first, as the letters beside the list have it. */
export const sorted = (papers: PaperRow[]) => {
  const plain = new Intl.Collator("en", { ignorePunctuation: true, numeric: true, sensitivity: "base" });
  return [...papers].sort((a, b) => plain.compare(titleOf(a), titleOf(b)) || a.id - b.id);
};

/** Previous and Next go through the papers that are in the list now, also after some have been settled. */
export function startRound(project: string, list: Category, papers: PaperRow[]) {
  remember(`round:${project}/${list}`, papers.filter((paper) => paper.category === list).map((paper) => paper.id));
}

/** Go back to the earlier scroll position of a page once it is ready, and remember the new ones. With a box, the box scrolls and not the page. */
export function useKeptScroll(name: string, ready: boolean, box?: RefObject<HTMLElement | null>) {
  useLayoutEffect(() => {
    if (!ready) return;
    const place = box?.current ?? window;
    place.scrollTo(0, recall<number>(name) ?? 0);
    const scrolled = () => remember(name, Math.round(box?.current?.scrollTop ?? window.scrollY));
    place.addEventListener("scroll", scrolled);
    return () => place.removeEventListener("scroll", scrolled);
  }, [name, ready, box]);
}

/** The folder of a project, or the subjects that it was combined from */
export const whereFrom = ({ folder, subjects }: ProjectSummary) => subjects.length ? `Combined from: ${subjects.map(({ name }) => name).join("; ")}` : folder;
