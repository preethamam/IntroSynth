import { type ReactNode, useEffect, useRef, useState } from "react";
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
  layout: Layout;
  stopping: boolean;
  refresh: () => Promise<void>;
}

/** One draft. A click on a citation shows what the papers say about that work, beside the PDF. */
export function DraftView({ project, row, layout, stopping, refresh }: Props) {
  const address = `projects/${project.id}/drafts/${row.id}`;
  const { data: draft, error, refresh: refreshDraft } = useData<Draft>(address);
  const [chosen, setChosen] = useState<Chosen | null>(null);
  const [listing, setListing] = useState(false);
  const [pdf, setPdf] = useState<number | null>(null);
  const [split, setSplit] = useState(recall<number>("split") ?? 50);
  const [note, setNote] = useState("");
  const box = useRef<HTMLDivElement>(null);
  useKeptScroll(`scroll:${project.id}/drafts/${row.id}/${listing}`, draft !== null, box);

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
  const paragraph = (text: string, number: number) => {
    const heading = text.match(/^#+\s+/)?.[0].length ?? 0;
    const parts: ReactNode[] = [];
    let at = heading;
    for (const match of text.matchAll(TAG)) {
      parts.push(<Formulas key={`t${at}`} text={text.slice(at, match.index)} />, <span key={match.index}>{cite(match[0], `${number}/${match.index}`, sentenceAt(text, match.index))}</span>);
      at = match.index + match[0].length;
    }
    parts.push(<Formulas key="end" text={text.slice(at)} />);
    return heading ? <h3 key={number}>{parts}</h3> : <p key={number}>{parts}</p>;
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
    if (await sure(`Delete draft ${row.id} forever?`, "Delete")) void act(async () => { await ask(address, "DELETE"); window.location.hash = `#/project/${project.id}/drafts`; });
  };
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
              <button className="plain" aria-pressed={!listing} data-tip="Show the text of the draft" onClick={() => setListing(false)}>
                Draft
              </button>
              <button className="plain" aria-pressed={listing} disabled={writing} data-tip={writing ? "Ready when the draft is finished" : "Show all works that the draft cites"} onClick={() => { setChosen(null); setListing(true); }}>
                References <span className="count">{numbers.size}</span>
              </button>
            </div>
            <span className="quiet" role="status">
              {writing ? (stopping ? "Stopping…" : row.checking ? "Checking citations and originality…" : row.words ? `Writing… ${row.words.toLocaleString()} words` : "The model is reading and thinking…") : `${row.words.toLocaleString()} words. ${draft.cost === 0 ? "Written on this computer, free" : `Cost: ${draft.cost === null ? "not known, see your OpenRouter account" : money(draft.cost)}`}`}
            </span>
            {writing ? (
              <button className="push" disabled={stopping} data-tip="Stop all drafts of this run. What is written so far is kept. An online model must be paid for it." onClick={() => act(() => ask("drafts/stop", "POST"))}>
                Stop
              </button>
            ) : (
              <button className="push" onClick={remove} data-tip="Delete this draft forever">Delete</button>
            )}
          </div>
          {note && <p className="notice bad" role="alert">{note}</p>}
          <div className="scroll" key={String(listing)} ref={box}>
            <h1>Draft {draft.id}</h1>
            <p className="quiet">{draft.model_name}</p>
            {!writing && <p className="quiet about">{listing ? "All works that this draft cites. Click a number to see what your papers say about the work." : "Models make mistakes. Click a citation to compare the sentence with its source."}</p>}
            {draft.error && <p className="notice warn">{draft.error}</p>}
            {listing ? (
              <ul className="references numbered">
                {[...numbers].map(([work, number]) => (
                  <li key={work}>
                    <button className="cite" aria-pressed={chosen?.work === work} data-tip="See what your papers say about this work" onClick={() => setChosen({ work, place: "", claim: "" })}>[{number}]</button> <WorkText work={draft.works[work]} />
                  </li>
                ))}
              </ul>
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
                <article>{draft.text.split(/\n{2,}/).filter(Boolean).map(paragraph)}</article>
                <details>
                  <summary data-tip="The text that you gave the model for this draft">Your request ({draft.length.toLocaleString()} words asked for)</summary>
                  <p className="request">{draft.prompt || "None"}</p>
                </details>
              </>
            )}
          </div>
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

/** The sentence around this place */
function sentenceAt(text: string, place: number) {
  const start = Math.max(0, ...[...text.slice(0, place).matchAll(/[.!?]\s+(?=\p{Lu})/gu)].map((match) => match.index + match[0].length));
  const end = text.slice(place).search(/[.!?](\s|$)/);
  return text.slice(start, end < 0 ? undefined : place + end);
}
