import { type ReactNode, useEffect, useLayoutEffect, useState } from "react";
import { createPortal } from "react-dom";
import { ask, type Category, type Computer, type Job, LIST_HINTS, LISTS, type ProjectSummary } from "./api";
import { barOf } from "./ProjectPage";

const EVERY = 4000; // milliseconds between two looks at the computer
const gigabytes = (mb: number) => Math.round(mb / 1024).toLocaleString();

/** The line at the bottom of the app: what is running, the numbers of the open project and page, and how busy the computer is. */
export function StatusBar({ project, projects, job }: { project?: ProjectSummary; projects: ProjectSummary[]; job: Job }) {
  const [computer, setComputer] = useState<Computer | null>(null);
  useEffect(() => {
    let timer: number | undefined, current = true;
    const look = async () => {
      if (!document.hidden) {
        const answer = await ask<Computer>("computer").catch(() => null); // App.tsx says it if the app is not running
        if (current) setComputer(answer);
      }
      if (current) timer = window.setTimeout(look, EVERY); // never two at the same time
    };
    void look();
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, []);

  const { step, done, total } = barOf(job);
  const drafts = computer?.drafts;
  const doing = job.active ? `${job.stopping ? "Stopping" : step.replace(/^.*?: /, "")}${total > 0 ? `, ${done} of ${total}` : ""}`
    : drafts ? (drafts.stopping ? "Stopping" : drafts.doing === "wordings" ? "Looking for other wordings" : drafts.doing === "questions" ? "Looking for questions" : drafts.doing === "checking" ? "Checking a draft" : `Writing${drafts.words ? `, ${drafts.words.toLocaleString()} words` : ""}`)
    : "Idle";
  const seconds = job.active ? job.seconds : drafts?.seconds;
  const where = projects.find(({ id }) => id === (job.active ? job.project : drafts?.project))?.name;
  const cards = computer?.gpus ?? [];
  const lists = (Object.keys(LISTS) as Category[]).filter((name) => project && (project.counts[name] > 0 || name === "ready"));

  return (
    <footer className="status" aria-label="Status">
      <span className={doing === "Idle" ? "work" : "work on"} data-tip={doing === "Idle" ? "The app is not working on anything" : `${doing}${where ? `\n${where}` : ""}`}>{doing}</span>
      {seconds !== undefined && doing !== "Idle" && <span data-tip="Time since the start, in minutes and seconds">{Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}</span>}
      {project && lists.map((name) => <a key={name} href={`#/project/${project.id}/${name}`} data-tip={LIST_HINTS[name]}>{project.counts[name].toLocaleString()} {LISTS[name].toLowerCase()}</a>)}
      <span className="here" id="status-here" />
      {computer && (
        <span className="computer">
          <span data-tip={`How busy all programs together keep the processor. It has ${computer.threads} threads.`}>Processor {Math.round(computer.cpu)}%</span>
          <span data-tip="Memory used by all programs">Memory {gigabytes(computer.memory_used)} of {gigabytes(computer.memory)} GB</span>
          {cards.length > 0 && (
            <span data-tip={cards.map((card) => `Card ${card.number}: ${card.load}% busy, ${gigabytes(card.used)} of ${gigabytes(card.memory)} GB in use`).join("\n")}>
              {cards.length === 1 ? "Graphics card" : `${cards.length} graphics cards`} {Math.round(cards.reduce((sum, card) => sum + card.load, 0) / cards.length)}%
            </span>
          )}
        </span>
      )}
    </footer>
  );
}

/** Whether the changes of a text that is open for editing are saved. */
export const Saved = ({ yes }: { yes: boolean }) => <span className={yes ? undefined : "unsaved-text"} data-tip={yes ? "You have not changed anything yet" : "Press Save changes to keep them. Until then the app remembers them, even when you close it."}>{yes ? "No changes" : "Changes not saved"}</span>;

/** What the open page adds to the status bar. */
export function StatusHere({ children }: { children: ReactNode }) {
  const [place, setPlace] = useState<HTMLElement | null>(null);
  useLayoutEffect(() => setPlace(document.getElementById("status-here")), []);
  return place && createPortal(children, place);
}
