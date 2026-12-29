import { useState } from "react";
import { useData, type Work } from "./api";
import { Reference } from "./IntroText";

const MOST = 40; // works in the list, so that it stays quick

interface Props {
  project: string;
  works: number[]; // those that already have a number
  near: string; // the text at the cursor
  add: (work: number) => void;
  close: () => void;
}

const wordsOf = (text: string) => new Set(text.toLowerCase().match(/\p{L}{4,}/gu) ?? []);

/** Chooses a work to cite while the user edits a draft. */
export function AddCitation({ project, works, near, add, close }: Props) {
  const { data, error } = useData<Work[]>(`projects/${project}/citable`);
  const [search, setSearch] = useState("");
  const wanted = search.toLowerCase().split(/\s+/).filter(Boolean);
  const claim = wordsOf(near);
  const about = (work: Work) => [work.record.title, work.record.authors?.flat().join(" "), work.record.year, work.record.container, work.record.title ? "" : work.text].filter(Boolean).join(" ");
  const alike = (work: Work) => [...wordsOf(work.record.title ?? work.text)].filter((word) => claim.has(word)).length;
  const found = (data ?? [])
    .filter((work) => wanted.every((word) => about(work).toLowerCase().includes(word)))
    .map((work) => ({ work, score: alike(work) }))
    .sort((a, b) => b.score - a.score || (a.work.record.title ?? a.work.text).localeCompare(b.work.record.title ?? b.work.text));

  return (
    <aside className="details" aria-label="Add a citation">
      <div className="row">
        <strong>Add a citation</strong>
        <button className="push" onClick={close} data-tip="Close this list">Close</button>
      </div>
      <p className="quiet" id="cite-hint">Click in the text where the citation should stand, then press <b>Cite</b>. These are your papers and the works that they cite, those most like the text at the cursor first.</p>
      <input className="find" type="search" autoFocus placeholder="Search by author, title or year" aria-label="Search the works" aria-describedby="cite-hint" data-tip="Type a few words from the title, a name or a year" value={search} onChange={(event) => setSearch(event.target.value)} />
      {error && <p className="error">{error}</p>}
      <ul className="works">
        {found.slice(0, MOST).map(({ work }) => {
          const number = works.indexOf(work.id) + 1;
          return (
            <li key={work.id}>
              <button data-tip={number ? `Put [${number}] at the cursor` : "Put this work at the cursor. It gets a new number."} onClick={() => add(work.id)}>Cite{number > 0 && ` [${number}]`}</button>
              <span><Reference work={work} /></span>
            </li>
          );
        })}
      </ul>
      {data && found.length === 0 && <p className="quiet">{data.length === 0 ? "No paper is ready, so there is nothing to cite." : "No work fits. Try fewer words. Only works that one of your papers cites can be found here."}</p>}
      {found.length > MOST && <p className="quiet">{found.length - MOST} more. Type into the search box to find them.</p>}
    </aside>
  );
}
