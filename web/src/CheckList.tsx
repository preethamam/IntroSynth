import type { ReactNode } from "react";
import type { Problem } from "./api";
import { Icon } from "./Icon";

/** For each code: a short label, and what the user can do. Without an entry, the message of the app is shown. */
const KINDS: Record<string, [string, string?]> = {
  marked: ["Marked wrong by you", "Correct the sentence, or take the citation out."],
  copied: ["Copied words", "Say this in your own way."],
  close: ["Close to a paper", "Choose another wording, or write it in your own way."],
  support: ["Doubtful citation", "Compare it with its source. If it does not fit, change the sentence or the citation."],
  unsourced: ["No source", "Its citation did not fit, and no other paper here says this. Add a source, or keep it as your own observation."],
  count: ["Too few citations", "It speaks of several papers but cites fewer. Add the missing ones, or change the words."],
  uncited: ["Lost its citation"],
  invented: ["Invented citation, taken out", "The model cited a work that was not in its list. Add a real source if the sentence needs one."],
  form: ["Unclear citation"],
  "left out": ["Left out of the change"],
  corrected: ["Corrected", "A source did not fully support this sentence, so the app changed it. Check that it still says what you want."],
  rewritten: ["Reworded", "This sentence was too close to a paper. Check that both wordings say the same."],
  moved: ["Other source", "The draft leaned too much on one paper, so the app cites another one here."],
};
const DONE = ["corrected", "rewritten", "moved"]; // the app has already dealt with them
const FIRM = ["marked", "copied"]; // must be corrected and can't be kept

/** Whether the user still has to do something about it */
export const isOpen = (one: Problem) => !DONE.includes(one.code) && !one.kept;

interface Row {
  text: string;
  problems: Problem[];
}

/** One row for each sentence, in the order of the text, with all that was found about it. Notes on the whole text come first. */
export function rowsOf(problems: Problem[]): Row[] {
  const rows: Row[] = [];
  for (const one of problems) {
    const row = one.text && rows.find((other) => other.text === one.text);
    if (row) row.problems.push(one);
    else rows.push({ text: one.text, problems: [one] });
  }
  const place = ({ text, problems: [one] }: Row) => (text ? one.sentence ?? Infinity : -1);
  return rows.sort((a, b) => (place(a) === place(b) ? 0 : place(a) - place(b)));
}

export interface Opened {
  row?: string; // only one row is open, so that the list stays short
  done?: boolean;
}

interface Props {
  problems: Problem[];
  opened: Opened; // also after a look at the text
  setOpened: (opened: Opened) => void;
  cite: (work: number, claim: string) => ReactNode; // the button of a citation; nothing if the draft no longer cites the work
  withNumbers: (reason: string) => string;
  openPaper: (paper: number) => void;
  // Missing while the text is edited
  find?: (problem: Problem, words?: boolean) => void; // shows the sentence in the text; words: with its other wordings
  edit?: (problem: Problem) => void;
  keep?: (problems: Problem[], kept: boolean) => void;
}

/** What the app found in a draft: first what the user should fix, then what is settled. */
export function CheckList({ problems, opened, setOpened, cite, withNumbers, openPaper, find, edit, keep }: Props) {
  const show = ({ text, problems: found }: Row, part: string) => {
    const [first] = found;
    if (!text) return <p key={first.message} className="whole">{withNumbers(first.message)}</p>;
    const key = `${part}/${text}`;
    const settled = found.filter((one) => one.kept);
    const inText = typeof first.sentence === "number";
    return (
      <details key={key} open={opened.row === key}>
        <summary data-tip="Show or hide the details of this sentence" onClick={(event) => { event.preventDefault(); setOpened({ ...opened, row: opened.row === key ? undefined : key }); }}>
          <span className="kinds">{found.map((one) => <span key={one.code} className={one.kept ? "settled" : DONE.includes(one.code) ? "done" : FIRM.includes(one.code) ? "firm" : undefined}>{KINDS[one.code]?.[0] ?? "To check"}{one.kept && ", kept by you"}</span>)}</span>
          <span className="sentence">{text}</span>
          <Icon name="down" />
        </summary>
        {found.map((one) => (
          <div key={one.code}>
            <p>{KINDS[one.code]?.[1] ?? withNumbers(one.message)}</p>
            {one.works?.map(({ work, verdict, reason }) => {
              const button = cite(work, text);
              return button && <p key={work} className="quiet">{button} {one.code === "marked" || verdict === "yes" ? "" : verdict === "no" ? "Does not seem to fit." : "Fits only partly."} {withNumbers(reason)}</p>;
            })}
            {one.before && <p className="quiet">Before: “{one.before}”</p>}
            {one.source && (
              <p className="quiet">
                Your paper says: “{one.source.text}”{" "}
                <button className="link" data-tip="Show the PDF of this paper" onClick={() => openPaper(one.source!.paper)}>{one.source.title}</button>
              </p>
            )}
          </div>
        ))}
        {(find || edit || keep) && (
          <div className="row">
            {find && inText && part === "fix" && found.some((one) => one.code === "close") && <button className="small" data-tip="Go to this sentence and see the wordings that the app offers" onClick={() => find(first, true)}>Choose other words</button>}
            {edit && inText && <button className="small" data-tip="Change this sentence yourself" onClick={() => edit(first)}>Edit</button>}
            {find && inText && <button className="small" data-tip="Go to this sentence in the draft" onClick={() => find(first)}>Show in the text</button>}
            {keep && part === "fix" && !found.some((one) => FIRM.includes(one.code)) && <button className="small" data-tip="You have looked at it and it is fine. It goes to the settled ones below, also in later versions." onClick={() => keep(found, true)}>Keep as it is</button>}
            {keep && settled.length > 0 && <button className="small" data-tip="List it under To fix again" onClick={() => keep(settled, false)}>Put back</button>}
          </div>
        )}
      </details>
    );
  };
  const fix = rowsOf(problems.filter(isOpen)), done = rowsOf(problems.filter((one) => !isOpen(one)));
  return (
    <div className="issues">
      <h2>To fix <span className="count">{fix.length}</span></h2>
      {fix.length > 0 ? <div className="list">{fix.map((row) => show(row, "fix"))}</div> : <p className="quiet">Nothing is left to fix.</p>}
      {done.length > 0 && (
        <details className="settled-ones" open={opened.done ?? false}>
          <summary data-tip="What the app has corrected by itself, and what you have kept" onClick={(event) => { event.preventDefault(); setOpened({ ...opened, done: !opened.done }); }}><h2>Already settled <span className="count">{done.length}</span></h2><Icon name="down" /></summary>
          <p className="quiet">You don't have to do anything here. Open a sentence to see what the app changed.</p>
          <div className="list">{done.map((row) => show(row, "done"))}</div>
        </details>
      )}
    </div>
  );
}
