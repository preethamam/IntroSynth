import { Fragment, type ReactNode, useEffect, useRef, useState } from "react";
import { FollowUp, type Picked } from "./FollowUp";
import { ask, type Draft, type DraftRow, type Project, useData, type Work } from "./api";
import { Divider } from "./Divider";
import { Formulas, inShort, Reference } from "./IntroText";
import { sure } from "./sure";
import { money, recall, remember, useKeptScroll } from "./view";
import type { Layout } from "./Workspace";

const TAG = /\[\s*W\d+(?:\s*[,;]\s*W\d+)*\s*\]/g;
const worksIn = (tag: string) => [...tag.matchAll(/W(\d+)/g)].map((match) => Number(match[1]));

interface Chosen {
  work: number;
  place: string; // which of the citations was clicked
  claim: string; // the sentence of the draft
}

interface Evidence {
  papers: { id: number; file: string; title: string }[]; // the user's papers that are this work
  sentences: { id: number; paper: number; file: string; title: string; text: string }[];
}

interface Props {
  project: Project;
  row: DraftRow; // how far it is, fetched again while it is being written
  versions: DraftRow[]; // all versions of this draft, the oldest first
  busy: boolean; // drafts of any project are being written
  layout: Layout;
  stopping: boolean;
  refresh: () => Promise<void>;
}

/** One draft. A click on a citation shows what the papers say about that work, beside the PDF. */
export function DraftView({ project, row, versions, busy, layout, stopping, refresh }: Props) {
  const address = `projects/${project.id}/drafts/${row.id}`;
  const { data: draft, error, refresh: refreshDraft } = useData<Draft>(address);
  const [chosen, setChosen] = useState<Chosen | null>(null);
  const [view, setView] = useState<"text" | "changes" | "references">("text");
  const [other, setOther] = useState(row.parent); // the version to compare with
  const [picked, setPicked] = useState<Picked | null>(null);
  const article = useRef<HTMLElement>(null);
  const [pdf, setPdf] = useState<number | null>(null);
  const [split, setSplit] = useState(recall<number>("split") ?? 50);
  const [note, setNote] = useState("");
  const box = useRef<HTMLDivElement>(null);
  useKeptScroll(`scroll:${project.id}/drafts/${row.id}/${view}`, draft !== null, box);

  // Selected text is what a follow-up request is about
  useEffect(() => {
    const look = () => {
      const found = article.current && draft && selected(article.current);
      if (found) setPicked({ ...found, text: draft.text.slice(draft.sentences[found.first][0], draft.sentences[found.last][1]).replace(TAG, "").replace(/ +([.,;:])/g, "$1") });
    };
    document.addEventListener("mouseup", look);
    document.addEventListener("keyup", look);
    return () => {
      document.removeEventListener("mouseup", look);
      document.removeEventListener("keyup", look);
    };
  }, [draft]);

  // The text grows while it is being written
  useEffect(() => void refreshDraft(), [refreshDraft, row.state, row.words]);

  if (error) return <main className="notice bad">{error}</main>;
  if (!draft) return <main />;

  const writing = draft.state === "writing";
  const numbers = new Map<number, number>(); // in the order of the text, as journals print them
  for (const [tag] of draft.text.matchAll(TAG)) for (const work of worksIn(tag)) if (!numbers.has(work)) numbers.set(work, numbers.size + 1);

  const cite = (tag: string, place: string, claim: string) =>
    worksIn(tag).map((work, i) => (
      <span key={i}>
        {i > 0 && ", "}
        <button className="cite" disabled={writing} data-tip={`${inShort(draft.works[work])}\n${writing ? "You can open the source when the draft is finished." : "Click to see what your papers say about it."}`} aria-pressed={chosen?.place === `${place}/${i}`} onClick={() => setChosen(chosen?.place === `${place}/${i}` ? null : { work, place: `${place}/${i}`, claim })}>
          [{numbers.get(work)}]
        </button>
      </span>
    ));
  /** A piece of the text with its citations. at: where it begins. */
  const piece = (at: number, end: number, claim: string) => {
    const text = draft.text.slice(at, end);
    const parts: ReactNode[] = [];
    let done = 0;
    for (const match of text.matchAll(TAG)) {
      parts.push(<Formulas key={`t${done}`} text={text.slice(done, match.index)} />, <span key={match.index}>{cite(match[0], String(at + match.index), claim)}</span>);
      done = match.index + match[0].length;
    }
    parts.push(<Formulas key="end" text={text.slice(done)} />);
    return parts;
  };
  const paragraph = (match: RegExpMatchArray) => {
    const begin = match.index!, end = begin + match[0].length;
    const heading = match[0].match(/^#+\s+/)?.[0].length;
    if (heading) return <h3 key={begin}>{piece(begin + heading, end, match[0])}</h3>;
    const parts: ReactNode[] = [];
    let at = begin;
    draft.sentences.forEach(([first, last], number) => {
      if (first < begin || first >= end) return;
      parts.push(
        <Fragment key={number}>
          {draft.text.slice(at, first)}
          <span data-sentence={number} className={picked && number >= picked.first && number <= picked.last ? "picked" : undefined}>{piece(first, last, draft.text.slice(first, last))}</span>
        </Fragment>,
      );
      at = last;
    });
    return <p key={begin}>{parts}{piece(at, end, "")}</p>;
  };
  const act = async (work: () => Promise<unknown>) => {
    setNote("");
    try {
      await work();
    } catch (problem) {
      setNote((problem as Error).message);
    }
    await refresh();
  };
  const remove = async () => {
    const next = versions.findLast((one) => one.id === row.parent) ?? versions.findLast((one) => one.id !== row.id);
    if (await sure(next ? `Delete version ${row.version} of draft ${row.family} forever? The other versions stay.` : `Delete draft ${row.family} forever?`, "Delete")) void act(async () => { await ask(address, "DELETE"); window.location.hash = `#/project/${project.id}/drafts${next ? `/${next.id}` : ""}`; });
  };
  const removeAll = async () => {
    if (await sure(`Delete draft ${row.family} with all its ${versions.length} versions forever?`, "Delete all")) void act(async () => { await ask(`${address}?versions=true`, "DELETE"); window.location.hash = `#/project/${project.id}/drafts`; });
  };
  const others = versions.filter((one) => one.id !== row.id && one.words > 0);
  const against = others.find((one) => one.id === other) ?? others.findLast((one) => one.version < row.version) ?? others[0];
  const parent = versions.find((one) => one.id === row.parent);
  const listing = view === "references";
  const source = project.papers.find((paper) => paper.id === pdf);

  return (
    <main className={`review ${layout}`}>
      <div className="sides" style={{ "--split": `${split}%` } as React.CSSProperties}>
        <section className="source" aria-label="Source">
          {source ? (
            <>
              <p className="row">
                <span className="name" data-tip={source.title || source.file}>{source.title || source.file}</span>
                <a className="button push" data-tip="Go to the introduction of this paper" href={`#/project/${project.id}/${source.category}/${source.id}`}>Open this paper</a>
              </p>
              <iframe key={source.id} title="The PDF" src={`/api/projects/${project.id}/papers/${source.id}/pdf#navpanes=0&view=FitH`} />
            </>
          ) : (
            <p className="quiet hint">{writing ? "When the draft is finished, click a citation in it to see its source here." : "Click a citation in the draft to see its source here."}</p>
          )}
        </section>
        {layout === "both" && <Divider label="Width of the PDF" value={split} least={25} most={75} step={5} from={(x, place) => ((x - place.left) / place.width) * 100} change={(value) => { setSplit(value); remember("split", value); }} />}
        <section className="intro">
          <div className="row tools">
            <div className="switch" role="group" aria-label="What to show">
              <button className="plain" aria-pressed={view === "text"} data-tip="Show the text of the draft" onClick={() => setView("text")}>
                Draft
              </button>
              {!writing && against && row.words > 0 && (
                <button className="plain" aria-pressed={view === "changes"} data-tip="Show what is different from another version" onClick={() => { setChosen(null); setView("changes"); }}>
                  Changes
                </button>
              )}
              <button className="plain" aria-pressed={listing} disabled={writing} data-tip={writing ? "Ready when the draft is finished" : "Show all works that the draft cites"} onClick={() => { setChosen(null); setView("references"); }}>
                References <span className="count">{numbers.size}</span>
              </button>
            </div>
            {versions.length > 1 && (
              <select value={row.id} aria-label="Version" data-tip="Open another version of this draft. A change starts from the version that is open." onChange={(event) => { window.location.hash = `#/project/${project.id}/drafts/${event.target.value}`; }}>
                {versions.map((one) => <option key={one.id} value={one.id}>Version {one.version}{one.change && `: ${short(one.change)}`}</option>)}
              </select>
            )}
            <span className="quiet" role="status">
              {writing ? (stopping ? "Stopping…" : row.checking ? "Checking citations and originality…" : row.change && !row.words ? "The model is reading your request…" : row.words ? `Writing… ${row.words.toLocaleString()} words` : "The model is reading and thinking…") : `${row.words ? `${row.words.toLocaleString()} words` : "No text"}. ${draft.cost === 0 ? "Written on this computer, free" : `Cost: ${draft.cost === null ? "not known, see your OpenRouter account" : money(draft.cost)}`}`}
            </span>
            {writing ? (
              <button className="push" disabled={stopping} data-tip="Stop all drafts of this run. What is written so far is kept. An online model must be paid for it." onClick={() => act(() => ask("drafts/stop", "POST"))}>
                Stop
              </button>
            ) : (
              <button className="push" onClick={remove} data-tip={versions.length > 1 ? "Delete this version forever" : "Delete this draft forever"}>Delete</button>
            )}
          </div>
          {note && <p className="notice bad" role="alert">{note}</p>}
          <div className="scroll" key={view} ref={box}>
            <h1>Draft {row.family}{versions.length > 1 || row.version > 1 ? `, version ${row.version}` : ""}</h1>
            <p className="quiet">{draft.model_name}</p>
            {!writing && draft.text && <p className="quiet about">{listing ? "All works that this draft cites. Click a number to see what your papers say about the work." : "Models make mistakes. Click a citation to compare the sentence with its source."}</p>}
            {row.change && <p className="request">You asked{parent && ` for this change of version ${parent.version}`}: “{row.change}”{draft.part && <span className="quiet"> Only for: “{draft.part}”</span>}</p>}
            {draft.error && <p className="notice warn">{draft.error}</p>}
            {!writing && row.change && !draft.text && parent && (
              <a className="button back" href={`#/project/${project.id}/drafts/${parent.id}`} data-tip="Open the version that you wanted to change, with your request in the box" onClick={() => remember(`follow:${project.id}/${parent.id}`, row.change)}>Back to version {parent.version}</a>
            )}
            {listing ? (
              <ul className="references numbered">
                {[...numbers].map(([work, number]) => (
                  <li key={work}>
                    <button className="cite" aria-pressed={chosen?.work === work} data-tip="See what your papers say about this work" onClick={() => setChosen({ work, place: "", claim: "" })}>[{number}]</button> <WorkText work={draft.works[work]} />
                  </li>
                ))}
              </ul>
            ) : view === "changes" && against ? (
              <Changes key={against.id} project={project.id} draft={draft} numbers={numbers} others={others} against={against} choose={setOther} />
            ) : (
              <>
                {draft.problems.length > 0 && (
                  <details className="problems" open>
                    <summary data-tip="What the app found by itself, such as doubtful citations and sentences that are too close to a paper">To check in this draft ({draft.problems.length})</summary>
                    <ul>
                      {[...new Set(draft.problems.map((problem) => problem.message))].map((message) => (
                        <li key={message}>
                          <span className="flag">{message}</span>
                          {draft.problems.map((problem, i) => problem.message === message && problem.text && (
                            <div key={i} className="found">
                              <q>{problem.text}</q>
                              {problem.works?.map(({ work, verdict, reason }) => numbers.has(work) && (
                                <p key={work} className="quiet">
                                  <button className="cite" data-tip={`${inShort(draft.works[work])}\nClick to see what your papers say about it.`} aria-pressed={chosen?.place === `p${i}/${work}`} onClick={() => setChosen({ work, place: `p${i}/${work}`, claim: problem.text })}>[{numbers.get(work)}]</button>{" "}
                                  {verdict === "no" ? "Does not seem to fit." : "Fits only partly."} {reason.replace(/\[?\bW(\d+)\b\]?/g, (_, id) => (numbers.has(Number(id)) ? `[${numbers.get(Number(id))}]` : "another work"))}
                                </p>
                              ))}
                              {problem.source && (
                                <p className="quiet">
                                  Your paper says: “{problem.source.text}”{" "}
                                  <button className="link" data-tip="Show the PDF of this paper" onClick={() => setPdf(problem.source!.paper)}>{problem.source.title}</button>
                                </p>
                              )}
                            </div>
                          ))}
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
                <article ref={article}>{[...draft.text.matchAll(/[^\n]+(?:\n[^\n]+)*/g)].map(paragraph)}</article>
                <details>
                  <summary data-tip="The text that you gave the model for this draft">Your {row.change && "first "}request ({draft.length.toLocaleString()} words asked for)</summary>
                  <p className="request">{draft.prompt || "None"}</p>
                </details>
                {versions.length > 1 && !versions.some((one) => one.state === "writing") && (
                  <p><button onClick={removeAll} data-tip="Delete this draft with every version of it">Delete all {versions.length} versions</button></p>
                )}
              </>
            )}
          </div>
          {!writing && draft.text && !chosen && !listing && <FollowUp project={project.id} draft={draft} picked={picked} clear={() => { setPicked(null); window.getSelection()?.removeAllRanges(); }} busy={busy} refresh={refresh} />}
          {chosen && <Source key={chosen.place + chosen.work} project={project.id} chosen={chosen} number={numbers.get(chosen.work)!} work={draft.works[chosen.work]} pdf={pdf} setPdf={setPdf} close={() => setChosen(null)} />}
        </section>
      </div>
    </main>
  );
}

function WorkText({ work }: { work?: Work }) {
  return work ? <Reference work={work} /> : <span className="quiet">The details of this work are missing.</span>;
}

/** What the user's papers say about a cited work: the sentences most like the claim first. */
function Source({ project, chosen, number, work, pdf, setPdf, close }: { project: string; chosen: Chosen; number: number; work?: Work; pdf: number | null; setPdf: (paper: number) => void; close: () => void }) {
  const { data, error } = useData<Evidence>(`projects/${project}/works/${chosen.work}`);
  const claim = wordsOf(chosen.claim);
  const alike = (text: string) => [...wordsOf(text)].filter((word) => claim.has(word)).length;
  const sentences = [...(data?.sentences ?? [])].sort((a, b) => alike(b.text) - alike(a.text));
  const own = data?.papers[0];
  const first = own?.id ?? sentences[0]?.paper;
  useEffect(() => {
    if (first !== undefined) setPdf(first);
  }, [first, setPdf]);

  return (
    <aside className="details" aria-label="Source of this citation">
      <div className="row">
        <strong>[{number}]</strong>
        {own && <span className="tag good" data-tip="The cited work is itself in this project">One of your papers</span>}
        <button className="push" onClick={close} data-tip="Close these details">
          Close
        </button>
      </div>
      <p><WorkText work={work} /></p>
      {error && <p className="error">{error}</p>}
      {own && <p>Compare the draft with <button className="link" disabled={pdf === own.id} data-tip={pdf === own.id ? "The PDF is already open" : "Show the PDF of the cited work"} onClick={() => setPdf(own.id)}>its PDF</button>.</p>}
      {sentences.length > 0 && (
        <>
          <strong>What your papers say about it</strong>
          <p className="quiet">The sentences most like the draft come first. Click a title to see that PDF.</p>
          <ul className="says">
            {sentences.map((sentence) => (
              <li key={sentence.id}>
                <Formulas text={sentence.text} />{" "}
                <button className="link" data-tip="Show this PDF" onClick={() => setPdf(sentence.paper)}>
                  {sentence.title || sentence.file}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      {data && !own && sentences.length === 0 && <p className="flag">No paper in the project cites this work any more.</p>}
    </aside>
  );
}

const wordsOf = (text: string) => new Set(text.replace(TAG, " ").toLowerCase().match(/\p{L}{4,}/gu) ?? []);

const short = (text: string) => (text.length > 60 ? `${text.slice(0, 57)}…` : text);

/** The first and the last sentence that the user has selected in the text, or nothing. */
function selected(article: HTMLElement) {
  const selection = window.getSelection();
  if (!selection || selection.isCollapsed || !article.contains(selection.anchorNode) || !article.contains(selection.focusNode)) return null;
  const range = selection.getRangeAt(0);
  const numbers = [...article.querySelectorAll<HTMLElement>("[data-sentence]")].filter((sentence) => {
    if (!range.intersectsNode(sentence)) return false;
    const inside = document.createRange(); // the selected part of this sentence
    inside.selectNodeContents(sentence);
    if (range.compareBoundaryPoints(Range.START_TO_START, inside) > 0) inside.setStart(range.startContainer, range.startOffset);
    if (range.compareBoundaryPoints(Range.END_TO_END, inside) < 0) inside.setEnd(range.endContainer, range.endOffset);
    return inside.toString().trim() !== "";
  }).map((sentence) => Number(sentence.dataset.sentence));
  return numbers.length > 0 ? { first: numbers[0], last: numbers[numbers.length - 1] } : null;
}

interface ChangesProps {
  project: string;
  draft: Draft;
  numbers: Map<number, number>;
  others: DraftRow[];
  against: DraftRow;
  choose: (id: number) => void;
}

/** What is different from another version. */
function Changes({ project, draft, numbers, others, against, choose }: ChangesProps) {
  const { data: parts, error } = useData<{ kind: "same" | "added" | "removed"; text: string }[]>(`projects/${project}/drafts/${draft.id}/compare/${against.id}`);
  const { data: old } = useData<Draft>(`projects/${project}/drafts/${against.id}`);
  const show = (text: string) => {
    const pieces: ReactNode[] = [];
    let at = 0;
    for (const match of text.matchAll(TAG)) {
      pieces.push(<Formulas key={`t${at}`} text={text.slice(at, match.index)} />);
      worksIn(match[0]).forEach((work, i) => pieces.push(<span key={`${match.index}/${i}`} className="cite" data-tip={inShort(draft.works[work] ?? old?.works[work])}>[{numbers.get(work) ?? "not cited now"}]</span>));
      at = match.index + match[0].length;
    }
    return [...pieces, <Formulas key="end" text={text.slice(at)} />];
  };
  return (
    <>
      <div className="row compare">
        <label>
          Compared with{" "}
          <select value={against.id} data-tip="Choose the version to compare with" onChange={(event) => choose(Number(event.target.value))}>
            {others.map((one) => <option key={one.id} value={one.id}>version {one.version}{one.change && `: ${short(one.change)}`}</option>)}
          </select>
        </label>
        <span className="quiet"><ins>Underlined</ins> text is only in this version, <del>crossed out</del> text only in version {against.version}.</span>
      </div>
      {error && <p className="notice bad">{error}</p>}
      {parts?.every((part) => part.kind === "same") && <p className="quiet">Both versions have the same text.</p>}
      <article>
        <p>{parts?.map(({ kind, text }, i) => (kind === "same" ? <Fragment key={i}>{show(text)}</Fragment> : kind === "added" ? <ins key={i}>{show(text)}</ins> : <del key={i}>{show(text)}</del>))}</p>
      </article>
    </>
  );
}
