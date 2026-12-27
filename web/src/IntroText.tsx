import katex from "katex";
import { type ReactNode, useState } from "react";
import type { Citation, Entry, Paper, Sentence, Work } from "./api";

/** Text with formulas between dollar signs, shown as MathML, which browsers can draw without extra fonts. */
export function Formulas({ text }: { text: string }) {
  return text.split(/(\$[^$]+\$)/).map((part, i) => {
    const raised = part.match(/^\$\s*\^\{?([^{}\\$]+)\}?\s*\$$/); // citation numbers such as $ ^{12} $
    if (raised) return <sup key={i}>{raised[1].replace(/-/g, "–")}</sup>;
    return /^\$[^$]+\$$/.test(part) ? (
      <span key={i} dangerouslySetInnerHTML={{ __html: katex.renderToString(part.slice(1, -1), { output: "mathml", throwOnError: false }) }} />
    ) : (
      part
    );
  });
}

interface Props {
  sentences: Sentence[];
  chosen: Citation | null;
  choose: (citation: Citation) => void;
}

/** The introduction with its citations as buttons. */
export function IntroText({ sentences, chosen, choose }: Props) {
  const paragraphs = new Map<number, Sentence[]>();
  for (const sentence of sentences) {
    paragraphs.set(sentence.paragraph, [...(paragraphs.get(sentence.paragraph) ?? []), sentence]);
  }
  return [...paragraphs].map(([number, parts]) => {
    const heading = parts[0].text.match(/^#+\s+/);
    const content = parts.map((sentence, i) => (
      <span key={sentence.id}>
        {i > 0 && " "}
        {withCitations(sentence, i === 0 && heading ? heading[0].length : 0, chosen, choose)}
      </span>
    ));
    return heading ? <h3 key={number}>{content}</h3> : <p key={number}>{content}</p>;
  });
}

function withCitations({ text, citations }: Sentence, start: number, chosen: Citation | null, choose: Props["choose"]) {
  const parts: ReactNode[] = [];
  let at = start;
  citations.forEach((citation, i) => {
    const found = text.indexOf(citation.marker, at);
    if (found < 0) return;
    parts.push(<Formulas key={`t${i}`} text={text.slice(at, found)} />);
    parts.push(
      <button key={i} className={`cite ${citation.problem ? "unclear" : ""}`} aria-pressed={citation === chosen} onClick={() => choose(citation)}>
        <Formulas text={citation.marker} />
      </button>,
    );
    at = found + citation.marker.length;
  });
  parts.push(<Formulas key="end" text={text.slice(at)} />);
  return parts;
}

interface DetailsProps {
  citation: Citation;
  paper: Paper;
  close: () => void;
  choose: (entries: number[] | null) => void;
}

/** The references behind a citation. The user can choose others. */
export function CitationDetails({ citation, paper, close, choose }: DetailsProps) {
  const [changing, setChanging] = useState(Boolean(citation.problem));
  const cited = paper.references.filter((entry) => citation.entries.includes(entry.id));
  return (
    <aside className="details" aria-label="Cited references">
      <div className="row">
        <strong>
          <Formulas text={citation.marker} />
        </strong>
        {citation.chosen && <span className="tag good">Chosen by you</span>}
        <button className="push" onClick={close}>
          Close
        </button>
      </div>
      {citation.problem && <p className="flag">{citation.problem}</p>}
      {citation.note && <p className="quiet">Settled by the app. {citation.note}.</p>}
      {changing ? (
        <Chooser citation={citation} paper={paper} choose={choose} cancel={citation.problem ? undefined : () => setChanging(false)} />
      ) : (
        <>
          {cited.length === 0 && <p>No reference in the list fits this citation.</p>}
          <ul>
            {cited.map((entry) => (
              <li key={entry.id}>
                <EntryText entry={entry} paper={paper} />
              </li>
            ))}
          </ul>
          <div className="row">
            <button onClick={() => setChanging(true)}>Change</button>
            {citation.chosen && <button onClick={() => choose(null)}>Undo my choice</button>}
          </div>
        </>
      )}
    </aside>
  );
}

function Chooser({ citation, paper, choose, cancel }: { citation: Citation; paper: Paper; choose: DetailsProps["choose"]; cancel?: () => void }) {
  const [ticked, setTicked] = useState(citation.entries);
  const likely = new Set([...citation.entries, ...citation.candidates]);
  const [all, setAll] = useState(likely.size === 0);
  const [search, setSearch] = useState("");
  const words = search.toLowerCase().split(/\s+/);
  const options = paper.references.filter(
    (entry) => ticked.includes(entry.id) || (all ? words.every((word) => `[${entry.label}] ${entry.text}`.toLowerCase().includes(word)) : likely.has(entry.id)),
  );
  const toggle = (id: number) => setTicked(ticked.includes(id) ? ticked.filter((other) => other !== id) : [...ticked, id]);
  if (paper.references.length === 0) return <p>The reference list of this paper could not be read, so there is nothing to choose from.</p>;
  return (
    <>
      <p>Which references does the paper mean here?</p>
      {all && <input className="find" type="search" placeholder="Search the reference list" aria-label="Search the reference list" value={search} onChange={(event) => setSearch(event.target.value)} />}
      <div className="options">
        {options.map((entry) => (
          <label key={entry.id}>
            <input type="checkbox" checked={ticked.includes(entry.id)} onChange={() => toggle(entry.id)} />
            <span>
              <EntryText entry={entry} paper={paper} />
            </span>
          </label>
        ))}
      </div>
      <div className="row choose">
        <button className="main" disabled={ticked.length === 0} onClick={() => choose(ticked)}>
          Save choice
        </button>
        <button onClick={() => choose([])}>None of these</button>
        {!all && <button onClick={() => setAll(true)}>Show all {paper.references.length} references</button>}
        {cancel && <button onClick={cancel}>Cancel</button>}
      </div>
    </>
  );
}

function EntryText({ entry, paper }: { entry: Entry; paper: Paper }) {
  return (
    <>
      {entry.label && <strong>[{entry.label}] </strong>}
      <Reference work={(entry.work !== null && paper.works[entry.work]) || { text: entry.text, record: {} }} />
    </>
  );
}

/** Every reference that the introduction cites. show opens the text at a citation. */
export function AllReferences({ paper, show }: { paper: Paper; show: (citation: Citation) => void }) {
  const citations = paper.sentences.flatMap((sentence) => sentence.citations);
  const references = paper.references.filter((entry) => entry.cited);
  const unclear = citations.filter((citation) => citation.problem);
  const settled = citations.filter((citation) => citation.note && !citation.problem);
  const places = (list: Citation[]) =>
    list.map((citation, i) => (
      <button key={i} className={`cite ${citation.problem ? "unclear" : ""}`} title="Show in the introduction" onClick={() => show(citation)}>
        <Formulas text={citation.marker} />
      </button>
    ));
  return (
    <div className="references">
      {unclear.length > 0 && (
        <>
          <h2>Citations to check</h2>
          <ul>
            {unclear.map((citation, i) => (
              <li key={i}>
                {places([citation])} <span className="flag">{citation.problem}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      {settled.length > 0 && (
        <>
          <h2>Settled by the app</h2>
          <ul>
            {settled.map((citation, i) => (
              <li key={i}>
                {places([citation])} <span className="quiet">{citation.note}.</span>
              </li>
            ))}
          </ul>
        </>
      )}
      {unclear.length + settled.length > 0 && <h2>References</h2>}
      {references.length === 0 && <p className="quiet">No references have been linked to this introduction yet.</p>}
      <ul>
        {references.map((entry) => (
          <li key={entry.id}>
            <EntryText entry={entry} paper={paper} />
            <div className="quiet">Cited at {places(citations.filter((citation) => citation.entries.includes(entry.id)))}</div>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function Reference({ work }: { work: Pick<Work, "text" | "record"> }) {
  const { title, authors = [], year, container, volume, issue, pages, doi, arxiv, check } = work.record;
  if (!title) {
    return (
      <>
        {work.text} <span className="quiet">(as printed in the paper; not looked up or not found online)</span>
      </>
    );
  }
  const names = authors.slice(0, 6).map(([family, given]) => `${given.split(/[\s.]+/).filter(Boolean).map((part) => `${part[0]}. `).join("")}${family}`);
  const link = doi ? `https://doi.org/${doi}` : arxiv ? `https://arxiv.org/abs/${arxiv}` : "";
  const rest = [volume && `vol. ${volume}`, issue && `no. ${issue}`, pages && `pp. ${pages}`, year].filter(Boolean).join(", ");
  return (
    <>
      {names.join(", ")}
      {authors.length > 6 && " et al."}
      {names.length > 0 && ", "}“{title},” {container && <><i>{container}</i>, </>}
      {rest}.{" "}
      {link && (
        <a href={link} target="_blank" rel="noreferrer">
          {doi || `arXiv:${arxiv}`}
        </a>
      )}
      {check && <span className="flag">{check}</span>}
    </>
  );
}
