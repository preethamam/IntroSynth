import type { ReactNode } from "react";
import type { Problem } from "./api";

const TITLES: Record<string, string> = {
  marked: "Marked as wrong by you",
  invented: "Invented citations, taken out",
  form: "Citations that the app can't check",
  uncited: "Sentences that lost their citation",
  support: "Doubtful citations",
  copied: "Copied words",
  close: "Too close to a paper",
  "left out": "Left out of the change",
  corrected: "Corrected by the app",
  rewritten: "Rewritten by the app",
};
export const DONE = ["corrected", "rewritten"]; // the app has already dealt with them, so they begin closed

interface Props {
  problems: Problem[];
  opened: Record<string, boolean>; // what the user has opened or closed, also after a look at the text
  setOpened: (change: (old: Record<string, boolean>) => Record<string, boolean>) => void;
  cite: (work: number, claim: string) => ReactNode; // the button of a citation; nothing if the draft no longer cites the work
  withNumbers: (reason: string) => string;
  openPaper: (paper: number) => void;
  find?: (problem: Problem) => void; // shows the sentence in the text; missing while the text is edited
}

/** What the app found in a draft: short groups of sentences, whose details open with a click. */
export function CheckList({ problems, opened, setOpened, cite, withNumbers, openPaper, find }: Props) {
  const toggle = (key: string, open: boolean) => setOpened((old) => (old[key] === open ? old : { ...old, [key]: open }));
  return (
    <div className="problems">
      {[...new Set(problems.map((one) => one.code))].map((code) => {
        const group = problems.filter((one) => one.code === code);
        const messages = [...new Set(group.map((one) => one.message))];
        const sentences = group.filter((one) => one.text);
        if (sentences.length === 0) return messages.map((message) => <p key={message} className="flag">{message}</p>);
        return (
          <details key={code} className="group" open={opened[code] ?? !DONE.includes(code)} onToggle={(event) => { if (event.target === event.currentTarget) toggle(code, event.currentTarget.open); }}>
            <summary data-tip="Show or hide these sentences">{TITLES[code] ?? "Other points"} <span className="count">{sentences.length}</span></summary>
            {messages.length === 1 && <p className="quiet">{messages[0]}</p>}
            {sentences.map((one, i) => {
              const key = `${code}/${i}/${one.text}`;
              return (
                <details key={key} className="found" open={opened[key] ?? false} onToggle={(event) => toggle(key, event.currentTarget.open)}>
                  <summary data-tip="Show or hide the whole sentence and its details"><span>{one.text}</span></summary>
                  {messages.length > 1 && <p className="quiet">{one.message}</p>}
                  {one.before && <p className="quiet">Before: “{one.before}”</p>}
                  {one.works?.map(({ work, verdict, reason }) => {
                    const button = cite(work, one.text);
                    return button && <p key={work} className="quiet">{button} {code === "marked" ? "" : verdict === "no" ? "Does not seem to fit." : "Fits only partly."} {withNumbers(reason)}</p>;
                  })}
                  {one.source && (
                    <p className="quiet">
                      Your paper says: “{one.source.text}”{" "}
                      <button className="link" data-tip="Show the PDF of this paper" onClick={() => openPaper(one.source!.paper)}>{one.source.title}</button>
                    </p>
                  )}
                  {find && typeof one.sentence === "number" && <p><button className="small" data-tip="Go to this sentence in the draft" onClick={() => find(one)}>Show in the text</button></p>}
                </details>
              );
            })}
          </details>
        );
      })}
    </div>
  );
}
