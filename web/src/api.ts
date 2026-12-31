import { useCallback, useEffect, useState } from "react";

export type Category = "review" | "ready" | "failed" | "excluded";
export const LISTS: Record<Category, string> = { review: "To review", ready: "Ready", failed: "Failed", excluded: "Left out" };
export const LIST_HINTS: Record<Category, string> = {
  review: "The app has a doubt about these papers. Compare them with their PDFs.",
  ready: "The app has no doubts about these papers, or you accepted them. Drafts are written from them.",
  failed: "No introduction was found in these papers. If the PDF has one, open the paper, press Edit and paste it in.",
  excluded: "You left these papers out. They are not used for drafts.",
};
export type Place = "" | "archive" | "trash";
export type Mode = "auto" | "best" | "faster";

export interface Flag {
  code: string;
  message: string;
}

export interface PaperRow {
  id: number;
  file: string;
  title: string;
  category: Category;
  review: "" | "accepted" | "excluded";
  flags: Flag[];
  words: number;
  cited: number;
  unclear: number;
  chosen: number; // 1: the user has chosen references
  edited: number;
}

export interface ProjectSummary {
  id: string;
  name: string;
  folder: string; // empty for a combined project
  subjects: { name: string; folder: string }[]; // of a combined project; empty for others
  mode: Mode;
  unfinished: boolean;
  place: Place;
  changed: number; // seconds since 1970
  counts: Record<Category, number>;
}

export interface Project extends ProjectSummary {
  papers: PaperRow[];
  folder_found: boolean;
  waiting: number;
}

export interface Citation {
  marker: string;
  problem: string;
  id: number;
  chosen: boolean; // linked by the user
  note: string; // why the app linked a citation that was unclear at first
  entries: number[]; // IDs of references
  candidates: number[]; // references that may fit
}

export interface Sentence {
  id: number;
  paragraph: number;
  text: string;
  citations: Citation[];
}

export interface Work {
  id: number;
  source: string;
  text: string;
  record: {
    title?: string;
    authors?: [string, string][];
    year?: number | null;
    container?: string;
    volume?: string;
    issue?: string;
    pages?: string;
    doi?: string;
    arxiv?: string;
    check?: string;
  };
}

export interface Paper {
  id: number;
  file: string;
  title: string;
  category: Category;
  review: PaperRow["review"];
  flags: Flag[];
  removed: [string, string][];
  edited: boolean;
  text: string;
  sentences: Sentence[];
  works: Record<string, Work>;
  references: Entry[]; // the paper's whole reference list
}

export interface Entry {
  id: number;
  label: string | null;
  text: string;
  work: number | null;
  cited: boolean; // by the introduction
}

export interface DraftRow {
  id: number;
  family: number; // the ID of the first version
  version: number;
  parent: number | null; // the version that was changed
  change: string; // what the user asked for; empty in a first version
  model_name: string;
  created: number;
  state: "writing" | "done" | "stopped" | "failed";
  error: string;
  cost: number | null; // null: not known
  problems: number;
  words: number;
  checking: boolean; // written, and now compared with the papers
  helping: "" | "wordings" | "questions"; // what a model is looking for in this finished draft
  help_failed: string; // why it found nothing the last time
  edited: number; // when the user edited this version by hand, in seconds since 1970; 0: a model wrote it
}

export interface DraftList {
  drafts: DraftRow[]; // the newest first
  active: boolean; // drafts of this project are being written
  stopping: boolean;
  busy: boolean; // drafts of any project are being written
}

/** The text of a draft for editing, with the numbers of the works, such as [3] */
export interface Box {
  text: string;
  works: number[]; // in the order of their numbers
}

/** Another way to say a sentence that is too close to a paper */
export interface Wording {
  tone: "neutral" | "formal" | "friendly" | "plain" | "before";
  text: string; // cites works by ID
  level: number; // how close it is: 0 no longer, 1 a little, 2 close, 3 very close
}

export interface Problem {
  code: string;
  message: string;
  text: string; // the sentence without its citations, or empty
  kept?: boolean; // the user has looked at it and keeps the sentence
  level?: number | null; // null: not about closeness
  sentence?: number | null; // its number in the text
  wordings?: Wording[]; // missing: nobody has looked for them yet
  checking?: Partial<Record<Wording["tone"], string>>; // wordings whose meaning is still being compared
  asked?: Partial<Record<Wording["tone"], "close" | "meaning">>; // why a tone is missing although a model has looked for it
  before?: string;
  source?: { paper: number; title: string; text: string };
  works?: { work: number; verdict: "yes" | "partly" | "no"; reason: string }[];
}

/** A citation in a draft: one work and the sentence that cites it */
export interface Cited {
  at: number; // where its brackets begin in the text
  place: number; // which work in the brackets
  work: number;
  claim: string; // the sentence without its citations
  sentence: number | null; // null in a heading
  fits: boolean | null; // as marked by the user; null: not checked yet
}

export interface Draft extends Omit<DraftRow, "problems" | "words" | "checking" | "helping" | "help_failed"> {
  prompt: string;
  length: number;
  part: string; // the selected text that was changed; empty: the whole draft
  box: Box;
  sentences: [number, number][]; // where they begin and end in the text
  citations: Cited[]; // empty while it is being written
  text: string; // cites works by ID, such as [W12, W40]
  works: Record<string, Work>;
  problems: Problem[];
  questions: string[]; // about the draft, for the user to think about
}

export interface Job {
  project?: string;
  active?: boolean;
  step?: "reading" | "linking" | "lookup";
  message?: string;
  done?: number;
  total?: number;
  error?: string;
  stopping?: boolean;
  seconds?: number;
}

export interface Preferences {
  draft_limit: number; // dollars
  change_limit: number;
  contact_email: string;
  cpu_percent: number;
  gpus: string;
  updates: "ask" | "auto" | "off";
  citations: "auto" | "1" | "2" | "3" | "all"; // works behind one claim, unless a project has its own choice
}

export interface System {
  gpus: { number: number; name: string }[];
  usable_gpus: number[];
  threads: number;
  docling: boolean;
  paddle: boolean;
  setup: {
    // the installation of the reading tools
    active: boolean;
    stopped: boolean;
    error: string;
    seconds: number;
    gigabytes: number;
    parts: { name: string; title: string; state: "working" | "ready" | "failed"; message: string; error: string }[];
  };
  preferences: Preferences;
}

/** For the status bar */
export interface Computer {
  cpu: number; // percent
  threads: number;
  memory: number; // MB
  memory_used: number;
  gpus: { number: number; load: number; used: number; memory: number }[];
  drafts: { project: string; stopping: boolean; doing: "writing" | "checking" | "wordings" | "questions"; words: number; seconds: number } | null;
}

/** Ask the Python side. An error carries a message that can be shown to the user. */
export async function ask<T>(address: string, method = "GET", body?: unknown): Promise<T> {
  let answer: Response;
  try {
    answer = await fetch(`/api/${address}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("The app is not running any more. Close it and start it again.");
  }
  const data = await answer.json().catch(() => null);
  if (!answer.ok) {
    throw new Error(typeof data?.detail === "string" ? data.detail : "Something in this form is not valid.");
  }
  return data;
}

/** Data from the Python side, with a function that fetches it again. */
export function useData<T>(address: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    try {
      setData(await ask<T>(address));
      setError("");
    } catch (problem) {
      setError((problem as Error).message);
    }
  }, [address]);
  useEffect(() => {
    void refresh();
  }, [refresh]);
  return { data, setData, error, refresh };
}
