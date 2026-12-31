import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ask, type Category, type Citation, type Job, LISTS, type Paper, type Project, useData } from "./api";
import { Divider } from "./Divider";
import { Icon } from "./Icon";
import { AllReferences, CitationDetails, IntroText, tipFor } from "./IntroText";
import { type Place, placeInBox, placeInText, showInBox, showInText } from "./place";
import { Saved, StatusHere } from "./StatusBar";
import { sure } from "./sure";
import { recall, remember, startRound } from "./view";
import type { Layout } from "./Workspace";

const REASONS: Record<string, string> = { caption: "Caption", image: "Picture", table: "Table", label: "Words from a figure" };

interface Props {
  project: Project;
  tab: Category; // the list that Previous and Next go through
  paper: number;
  job: Job;
  layout: Layout;
  outline: HTMLElement | null; // where to draw the outline
  changed: () => void;
}

/** One paper: the PDF, and beside it the introduction with its tools. */
export function Review({ project, tab, paper: paperId, job, layout, outline, changed }: Props) {
  const projectId = project.id;
  const name = `${projectId}/${paperId}`;
  const address = `projects/${projectId}/papers/${paperId}`;
  const { data, setData, error } = useData<Paper>(address);
  const [chosen, setChosen] = useState<Citation | null>(null);
  const [listing, setListing] = useState(false); // all references instead of the text
  const [draft, setDraft] = useState<string | null>(null);
  const [split, setSplit] = useState(recall<number>("split") ?? 50); // the share of the PDF, in percent
  const [note, setNote] = useState("");
  const paper = data?.id === paperId ? data : null; // not the previous one while the next is loading

  useEffect(() => {
    setListing(recall<string>("references") === name);
    setChosen(null);
    setDraft(recall<string>(`draft:${name}`) ?? null); // changes that were not saved yet
    setNote("");
  }, [name, paperId]);

  useEffect(() => {
    const key = `round:${projectId}/${tab}`;
    if (!recall(key)) startRound(projectId, tab, project.papers);
  }, [project, projectId, tab, paperId]);

  const openList = (on: boolean) => {
    setListing(on);
    remember("references", on ? name : undefined);
  };

  const show = (citation: Citation) => {
    openList(false);
    setChosen(citation);
    // after the text and the panel with the details have been drawn
    requestAnimationFrame(() => requestAnimationFrame(() => document.querySelector("article [aria-pressed=true]")?.scrollIntoView({ block: "center" })));
  };

  const jump = (paragraph: number) => {
    openList(false);
    requestAnimationFrame(() => requestAnimationFrame(() => text.current?.children[paragraph]?.scrollIntoView({ block: "start" })));
  };

  const text = useRef<HTMLElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const place = useRef<Place | null>(null);
  const editing = draft !== null;
  useLayoutEffect(() => {
    if (editing && box.current) {
      const kept = recall<{ name: string; at: number; top: number }>("box");
      if (place.current) {
        showInBox(box.current, place.current);
      } else {
        box.current.focus({ preventScroll: true });
        if (kept?.name === name) {
          box.current.setSelectionRange(kept.at, kept.at);
          box.current.scrollTop = kept.top;
        }
      }
    } else if (text.current && place.current) {
      showInText(text.current, place.current);
    }
    place.current = null;
  }, [editing, name, paper !== null]);
  const keepBox = () => box.current && remember("box", { name, at: box.current.selectionStart, top: box.current.scrollTop });

  // The scroll position of the text or the list of references
  const scroll = useRef<HTMLDivElement>(null);
  const shown = `${name} ${listing}`;
  useLayoutEffect(() => {
    const kept = recall<{ shown: string; top: number }>("reading");
    if (paper && !editing && scroll.current && kept?.shown === shown) scroll.current.scrollTop = kept.top;
  }, [shown, paper !== null]);
  const edit = (now: string) => {
    place.current = text.current && placeInText(text.current);
    setChosen(null);
    openList(false);
    setDraft(now);
  };
  const endEdit = () => {
    place.current = box.current && placeInBox(box.current);
    remember(`draft:${name}`, undefined);
    setDraft(null);
  };

  const list = `#/project/${projectId}/${tab}`;
  if (error) return <main className="notice bad">{error}</main>;

  // The papers of this list, with those that have left it since the user started, so that a mistake can be corrected
  const round = recall<number[]>(`round:${projectId}/${tab}`) ?? [];
  const papers = project.papers.filter((row) => row.category === tab || round.includes(row.id) || row.id === paperId);
  const here = papers.findIndex((row) => row.id === paperId);
  const before = papers[here - 1];
  const after = papers[here + 1];
  const open = [...papers.slice(here + 1), ...papers.slice(0, Math.max(here, 0))].filter((row) => row.category === tab);

  const change = async (body: object) => {
    setNote("");
    try {
      setData(await ask<Paper>(address, "PATCH", body));
      setChosen(null);
      changed();
      return true;
    } catch (problem) {
      setNote((problem as Error).message);
      return false;
    }
  };
  const citations = paper?.sentences.flatMap((sentence) => sentence.citations) ?? [];
  const unclear = citations.filter((citation) => citation.problem);
  const chooseReferences = async (entries: number[] | null) => {
    if (!chosen) return;
    const at = citations.indexOf(chosen);
    setNote("");
    try {
      const updated = await ask<Paper>(`${address}/citations/${chosen.id}`, "PUT", { entries });
      setData(updated);
      changed();
      const now = updated.sentences.flatMap((sentence) => sentence.citations);
      const next = entries === null ? now[at] : [...now.slice(at + 1), ...now.slice(0, at)].find((citation) => citation.problem);
      if (next) show(next);
      else setChosen(null);
    } catch (problem) {
      setNote((problem as Error).message);
    }
  };
  const decide = async (review: Paper["review"]) => {
    if (review === "accepted" && unclear.length > 0 && !(await sure(`Citations still to check: ${unclear.length}. Accept the paper anyway?`, "Accept"))) return;
    if (!(await change({ review }))) return;
    if (review !== "") window.location.hash = open.length ? `${list}/${open[0].id}` : list;
  };

  return (
    <main className={`review ${layout}`}>
      {paper && paper.review !== "accepted" && paper.flags.length > 0 && (
        <div className="doubts">
          {paper.flags.map((flag, i) => <span key={i} className="flag">{flag.message} {flag.code === "unclear" && draft === null && <button className="link" data-tip="Go to the next citation to check" onClick={() => show(unclear[(unclear.indexOf(chosen!) + 1) % unclear.length])}>Show</button>}</span>)}
        </div>
      )}
      <div className="sides" style={{ "--split": `${split}%` } as React.CSSProperties}>
      <iframe key={paperId} title="The PDF" src={`/api/${address}/pdf#navpanes=0&view=FitH`} />
      {layout === "both" && <Divider label="Width of the PDF" value={split} least={25} most={75} step={5} from={(x, box) => ((x - box.left) / box.width) * 100} change={(value) => { setSplit(value); remember("split", value); }} />}
      <section className="intro">
        {paper && (
          <>
            <StatusHere>
              {draft !== null && <Saved yes={draft === paper.text} />}
              <span data-tip="Words in this introduction">{(draft ?? paper.text).split(/\s+/).filter(Boolean).length.toLocaleString()} words</span>
              <span data-tip="Citations that the app could not link with certainty">{unclear.length} {unclear.length === 1 ? "citation" : "citations"} to check</span>
            </StatusHere>
            {outline && draft === null && createPortal(<Outline paper={paper} jump={jump} />, outline)}
            <div className="row tools">
              <div className="switch" role="group" aria-label="What to show">
                <button className="plain" aria-pressed={!listing && draft === null} disabled={draft !== null} data-tip={draft !== null ? "Save or cancel your changes first" : "Show the text of the introduction"} onClick={() => openList(false)}>
                  Introduction
                </button>
                <button className="plain" aria-pressed={listing} disabled={draft !== null} data-tip={draft !== null ? "Save or cancel your changes first" : "Show every reference that the introduction cites"} onClick={() => { setChosen(null); openList(true); }}>
                  References cited <span className="count">{paper.references.filter((entry) => entry.cited).length}</span>
                </button>
              </div>
              <span className="row push steps-in-list">
                <NextLink label="Previous paper" icon="left" href={before && `${list}/${before.id}`} />
                <span className="quiet" data-tip={`Place of this paper in the list “${LISTS[tab]}”`}>
                  {here + 1} of {papers.length}
                </span>
                <NextLink label="Next paper" icon="right" href={after && `${list}/${after.id}`} />
              </span>
            </div>
            <div className="row tools">
              {draft !== null ? (
                <>
                  <button className="main" data-tip="Keep your version of the text. The citations are linked again." onClick={async () => (await change({ text: draft })) && endEdit()}>
                    Save changes
                  </button>
                  <button onClick={endEdit} data-tip="Close without saving. Your changes will be lost.">Cancel</button>
                  <span className="quiet" id="edit-hint">Leave an empty line between paragraphs.</span>
                </>
              ) : (
                <>
                  {paper.review === "accepted" ? (
                    <button onClick={() => decide("")} data-tip="Take your approval back">Undo “Looks right”</button>
                  ) : (
                    <button className="main" onClick={() => decide("accepted")} disabled={!paper.text} data-tip={paper.text ? "Accept this introduction and open the next paper" : "There is no text to accept. Use Edit to paste it in."}>
                      Looks right
                    </button>
                  )}
                  <button onClick={() => edit(paper.text)} data-tip="Correct the text of the introduction">Edit</button>
                  {paper.review === "excluded" ? (
                    <button onClick={() => decide("")} data-tip="Take the paper out of the list “Left out”">Use this paper again</button>
                  ) : (
                    <button onClick={() => decide("excluded")} data-tip="Don't use this paper for drafts. You can bring it back later.">Leave out</button>
                  )}
                  {paper.edited && (
                    <button data-tip="Go back to the text that the app extracted" onClick={async () => { if (await sure("Replace your version with the text that the app extracted?", "Replace")) await change({ original: true }); }}>Undo my edits</button>
                  )}
                  {paper.category !== tab && <span className="tag good">Now in {LISTS[paper.category]}</span>}
                  {job.active && job.project === projectId && <span className="quiet">Still being processed</span>}
                </>
              )}
              {note && (
                <span className="error" role="alert">
                  {note}
                </span>
              )}
            </div>
            <div className="scroll" key={String(listing)} ref={scroll} onScroll={(event) => !editing && event.target === event.currentTarget && remember("reading", { shown, top: event.currentTarget.scrollTop })}>
              <h1>{paper.title || paper.file}</h1>
              {paper.review === "accepted" && <span className="tag good">Checked by you</span>}
              {paper.review === "excluded" && <span className="tag">Left out</span>}
              {paper.edited && <span className="tag">Edited</span>}
              {draft === null && paper.text && (
                <p className="quiet about">{listing ? "All references that this introduction cites. Click a citation to see it in the text." : "Compare this text with the PDF. Click a citation to see its reference; amber ones need your check."}</p>
              )}
              {draft !== null ? (
                <textarea ref={box} aria-label="Introduction" aria-describedby="edit-hint" value={draft} onScroll={keepBox} onSelect={keepBox} onChange={(event) => { setDraft(event.target.value); remember(`draft:${name}`, event.target.value === paper.text ? undefined : event.target.value); }} />
              ) : listing ? (
                <AllReferences paper={paper} show={show} />
              ) : (
                <article ref={text}>
                  {paper.sentences.length > 0 ? (
                    <IntroText sentences={paper.sentences} tip={(citation) => tipFor(citation, paper)} chosen={chosen} choose={(citation) => setChosen(citation === chosen ? null : citation)} />
                  ) : (
                    paper.text.split(/\n{2,}/).map((text, i) => <p key={i}>{text}</p>)
                  )}
                  {!paper.text && <p className="quiet">No introduction was found. If the PDF has one, use Edit and paste it here.</p>}
                </article>
              )}
              {draft === null && !listing && paper.removed.length > 0 && (
                <details className="removed">
                  <summary data-tip="Captions, page headers and similar lines that the app took out">Removed from the text ({paper.removed.length})</summary>
                  <ul>
                    {paper.removed.map(([reason, line], i) => (
                      <li key={i}>
                        <strong>{REASONS[reason] ?? reason.replace(/^./, (first) => first.toUpperCase())}:</strong> {line}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </div>
            {chosen && <CitationDetails key={chosen.id} citation={chosen} paper={paper} close={() => setChosen(null)} choose={chooseReferences} />}
          </>
        )}
      </section>
      </div>
    </main>
  );
}

/** The start of each paragraph. A click goes there. */
function Outline({ paper, jump }: { paper: Paper; jump: (paragraph: number) => void }) {
  const [open, setOpen] = useState(recall<boolean>("outline") ?? true);
  const parts = new Map<number, { words: string; unclear: boolean }>();
  for (const { paragraph, text, citations } of paper.sentences) {
    const part = parts.get(paragraph) ?? { words: text.replace(/^#+\s+/, "").replace(/\$[^$]*\$/g, "").slice(0, 90), unclear: false };
    part.unclear ||= citations.some((citation) => citation.problem);
    parts.set(paragraph, part);
  }
  if (parts.size === 0) return null;
  return (
    <>
      <h2>
        <button className="plain" aria-expanded={open} data-tip={"The start of each paragraph. Click one to go there.\nClick here to fold or open the list."} onClick={() => { setOpen(!open); remember("outline", !open); }}>
          <Icon name={open ? "down" : "right"} />
          Outline <span className="count">{parts.size}</span>
        </button>
      </h2>
      {open && (
        <div className="lists">
          {[...parts.values()].map(({ words, unclear }, i) => (
            <button key={i} className="plain paper" onClick={() => jump(i)} data-tip={`${words}…${unclear ? "\nThis paragraph has a citation to check." : ""}`}>
              <span className="name">{words}</span>
              {unclear && <span className="unsaved" aria-label="A citation to check">●</span>}
            </button>
          ))}
        </div>
      )}
    </>
  );
}

function NextLink({ label, icon, href }: { label: string; icon: "left" | "right"; href?: string }) {
  return href ? (
    <a className="button plain" href={href} data-tip={label} aria-label={label}>
      <Icon name={icon} />
    </a>
  ) : (
    <button className="plain" disabled aria-label={label} data-tip={label === "Next paper" ? "This is the last paper of the list" : "This is the first paper of the list"}>
      <Icon name={icon} />
    </button>
  );
}
