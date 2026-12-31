import { Fragment, type ReactNode, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { AddCitation } from "./AddCitation";
import { ask, type Box, type Cited, type Draft, type DraftRow, type Problem, type Project, useData, type Work } from "./api";
import { CheckBar } from "./CheckBar";
import { CheckList, isOpen, type Opened, rowsOf } from "./CheckList";
import { Divider } from "./Divider";
import { ExportDialog } from "./ExportDialog";
import { FewerDialog } from "./FewerDialog";
import { FollowUp, type Picked } from "./FollowUp";
import { HelpButtons } from "./HelpButtons";
import { Formulas, inShort, Reference } from "./IntroText";
import { type Place, placeInBox, placeInText, selectInBox, showInBox, showInText } from "./place";
import { Similarity, Wordings } from "./Similarity";
import { Saved, StatusHere } from "./StatusBar";
import { sure } from "./sure";
import { VersionMenu } from "./VersionMenu";
import { money, recall, remember, useKeptScroll } from "./view";
import type { Layout } from "./Workspace";

const TAG = /\[\s*W\d+(?:\s*[,;]\s*W\d+)*\s*\]/g;
const worksIn = (tag: string) => [...tag.matchAll(/W(\d+)/g)].map((match) => Number(match[1]));

interface Chosen {
  work: number;
  place: string; // which of the citations was clicked
  claim: string; // the sentence of the draft, without its citations; empty in the list of references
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
  setLayout: (layout: Layout) => void;
  stopping: boolean;
  refresh: () => Promise<void>;
}

/** One draft. A click on a citation shows what the papers say about that work, beside the PDF. */
export function DraftView({ project, row, versions, busy, layout, setLayout, stopping, refresh }: Props) {
  const address = `projects/${project.id}/drafts/${row.id}`;
  const { data: draft, setData: setDraft, error, refresh: refreshDraft } = useData<Draft>(address);
  const [chosen, setChosen] = useState<Chosen | null>(null);
  const [reviewing, setReviewing] = useState(false); // going through the citations one by one
  const [allChecked, setAllChecked] = useState(false);
  const [view, setView] = useState<"text" | "check" | "changes" | "references">("text");
  const [opened, setOpened] = useState<Opened>({}); // in the list of what to check
  const target = useRef<string | null>(null); // the sentence to select in the box
  const seek = useRef<number | null>(null); // the sentence to show as soon as the text is there
  const [other, setOther] = useState(row.parent); // the version to compare with
  const [picked, setPicked] = useState<Picked | null>(null);
  const article = useRef<HTMLElement>(null);
  const [pdf, setPdf] = useState<number | null>(null);
  const [split, setSplit] = useState(recall<number>("split") ?? 50);
  const [note, setNote] = useState("");
  const kept = `edit:${project.id}/${row.id}`;
  const [editing, setEditing] = useState(recall<Box>(kept) ?? null); // with changes that were not saved yet
  const [adding, setAdding] = useState<string | null>(null); // the text at the cursor, for a new citation
  const [saving, setSaving] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [thinning, setThinning] = useState(false); // choosing how many citations stay
  const [colours, setColours] = useState(recall<boolean>("similarity") ?? true);
  const [near, setNear] = useState<{ sentence: number; pinned: boolean } | null>(null); // the sentence whose wordings are shown
  const wait = useRef<number | undefined>(undefined);
  const area = useRef<HTMLTextAreaElement>(null);
  const place = useRef<Place | null>(null);
  const box = useRef<HTMLDivElement>(null);
  useKeptScroll(`scroll:${project.id}/drafts/${row.id}/${view}`, draft !== null && !editing, box);
  useLayoutEffect(() => {
    if (editing && area.current) {
      if (target.current) selectInBox(area.current, target.current);
      else if (place.current) showInBox(area.current, place.current);
      else area.current.focus({ preventScroll: true });
    } else if (article.current && place.current) {
      showInText(article.current, place.current);
    }
    place.current = null;
    target.current = null;
  }, [editing !== null, draft !== null]);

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
  useEffect(() => void refreshDraft(), [refreshDraft, row.state, row.words, row.checking, row.edited, row.helping]);

  // Missing wordings are looked for by themselves if a model on this computer can do it, and appear as they are found
  useEffect(() => {
    if (row.state === "writing" || busy || row.checking || row.helping || !row.words) return;
    ask<{ started: boolean }>(`${address}/fill`, "POST").then(({ started }) => { if (started) void refresh(); }, () => {}); // the box still has its button
  }, [address, row.state, row.words, row.checking, row.helping, row.edited, busy, refresh]);
  useEffect(() => {
    if (row.helping !== "wordings") return;
    const timer = setInterval(refreshDraft, 1200);
    return () => clearInterval(timer);
  }, [row.helping, refreshDraft]);

  // The sentence whose citation is open stays in view, also after its source has made the text lower
  const sentence = draft?.citations.find((one) => same(one, chosen))?.sentence ?? null;
  const reveal = useCallback(() => {
    const shown = sentence === null ? null : article.current?.querySelector(`[data-sentence="${sentence}"]`);
    if (shown) shown.scrollIntoView({ block: shown.getBoundingClientRect().height > box.current!.clientHeight ? "start" : "nearest" });
  }, [sentence]);
  useEffect(reveal, [reveal, chosen, view]);
  useEffect(() => {
    if (view === "text" && seek.current !== null) article.current?.querySelector(`[data-sentence="${seek.current}"]`)?.scrollIntoView({ block: "center" });
    seek.current = null;
  }, [view]);

  if (error) return <main className="notice bad">{error}</main>;
  if (!draft) return <main />;
  const steps = draft.citations.filter((one, i, all) => all.findIndex((other) => same(other, one)) === i); // a work that a sentence cites twice is checked once
  const step = steps.findIndex((one) => same(one, chosen));
  const checked = steps.filter((one) => one.fits !== null).length;
  // What the user has decided takes the place of the app's doubts
  const problems: Problem[] = [
    ...steps.filter((one) => one.fits === false).map((one) => ({ code: "marked", message: "You marked these citations as wrong. Press Edit, then correct the sentence or take the citation out.", text: one.claim, sentence: one.sentence, works: [{ work: one.work, verdict: "no" as const, reason: "" }] })),
    ...draft.problems
      .filter((one) => one.code !== "chosen")
      .filter((one) => one.code !== "unfinished" || !row.checking) // the line above the text says it meanwhile
      .map((one) => ({ ...one, works: one.works?.filter(({ work }) => (steps.find((other) => same(other, { work, claim: one.text }))?.fits ?? null) === null) }))
      .filter((one) => !one.works || one.works.length > 0),
  ];

  const writing = draft.state === "writing";
  const numbers = new Map<number, number>(); // in the order of the text, as journals print them
  for (const [tag] of draft.text.matchAll(TAG)) for (const work of worksIn(tag)) if (!numbers.has(work)) numbers.set(work, numbers.size + 1);

  const withNumbers = (reason: string) => reason.replace(/\[?\bW(\d+)\b\]?/g, (_, id) => (numbers.has(Number(id)) ? `[${numbers.get(Number(id))}]` : "another work"));
  const doubt = draft.problems.find((one) => one.text === chosen?.claim && one.works)?.works?.find((one) => one.work === chosen?.work);
  const cite = (tag: string, start: number) =>
    worksIn(tag).map((work, i) => {
      const place = `${start}/${i}`;
      const one = draft.citations.find((other) => other.at === start && other.place === i);
      const mark = one?.fits === true ? " fits" : one?.fits === false ? " wrong" : "";
      return (
      <span key={i}>
        {i > 0 && ", "}
        <button className={`cite${mark}`} disabled={writing} data-tip={`${inShort(draft.works[work])}\n${mark ? `You marked it as ${mark === " fits" ? "right" : "wrong"}.\n` : ""}${writing ? "You can open the source when the draft is finished." : "Click to see what your papers say about it."}`} aria-pressed={chosen?.place === place} onClick={() => (chosen?.place === place ? closeSource() : choose({ work, place, claim: one?.claim ?? "" }))}>
          [{numbers.get(work)}]
        </button>
      </span>
      );
    });
  /** A piece of the text with its citations. at: where it begins. */
  const bands = new Map(draft.problems.filter((one) => typeof one.level === "number" && typeof one.sentence === "number").map((one) => [one.sentence!, one]));
  /** A question with the works that it is about. */
  const question = (text: string, i: number) => {
    const parts: ReactNode[] = [];
    let at = 0;
    for (const match of text.matchAll(TAG)) {
      const works = worksIn(match[0]).filter((work) => numbers.has(work)); // a later version may have lost some
      const before = text.slice(at, match.index);
      parts.push(works.length ? before : before.trimEnd(), ...works.map((work, j) => <button key={`${match.index}/${j}`} className="cite" data-tip={`${inShort(draft.works[work])}\nClick to see what your papers say about it.`} aria-pressed={chosen?.place === `q${i}/${match.index}/${j}`} onClick={() => choose({ work, place: `q${i}/${match.index}/${j}`, claim: "" })}>[{numbers.get(work)}]</button>));
      at = match.index + match[0].length;
    }
    return [...parts, text.slice(at)].map((part, j) => <Fragment key={j}>{part}</Fragment>);
  };
  const showNear = (next: typeof near, after: number) => {
    clearTimeout(wait.current);
    wait.current = window.setTimeout(() => setNear((now) => (now?.pinned && !next?.pinned && after > 0 ? now : next)), after);
  };
  const piece = (at: number, end: number) => {
    const text = draft.text.slice(at, end);
    const parts: ReactNode[] = [];
    let done = 0;
    for (const match of text.matchAll(TAG)) {
      parts.push(<Formulas key={`t${done}`} text={text.slice(done, match.index)} />, <span key={match.index}>{cite(match[0], at + match.index)}</span>);
      done = match.index + match[0].length;
    }
    parts.push(<Formulas key="end" text={text.slice(done)} />);
    return parts;
  };
  /** A sentence of the text, with its colour if it is or was too close to a paper. */
  const coloured = (number: number, content: ReactNode) => {
    const marked = (chosen ? number === sentence : picked && number >= picked.first && number <= picked.last) ? "picked" : "";
    const band = colours && !writing ? bands.get(number) : undefined;
    if (!band) return <span data-sentence={number} className={marked || undefined}>{content}</span>;
    const open = near?.sentence === number;
    return (
      <span
        data-sentence={number}
        className={`near near-${band.level} ${marked}`}
        tabIndex={0}
        aria-haspopup="dialog"
        aria-expanded={open}
        onPointerEnter={(event) => { if (event.buttons === 0 && event.pointerType !== "touch") showNear({ sentence: number, pinned: false }, 350); }}
        onPointerLeave={() => showNear(null, 350)}
        onClick={(event) => { if (!(event.target as Element).closest("button") && window.getSelection()?.isCollapsed) showNear({ sentence: number, pinned: true }, 0); }}
        onKeyDown={(event) => { if (event.key === "Enter" && event.target === event.currentTarget) showNear({ sentence: number, pinned: true }, 0); }}
      >
        {content}
      </span>
    );
  };
  const paragraph = (match: RegExpMatchArray) => {
    const begin = match.index!, end = begin + match[0].length;
    const heading = match[0].match(/^#+\s+/)?.[0].length;
    if (heading) return <h3 key={begin}>{piece(begin + heading, end)}</h3>;
    const parts: ReactNode[] = [];
    let at = begin;
    draft.sentences.forEach(([first, last], number) => {
      if (first < begin || first >= end) return;
      parts.push(
        <Fragment key={number}>
          {draft.text.slice(at, first)}
          {coloured(number, piece(first, last))}
        </Fragment>,
      );
      at = last;
    });
    return <p key={begin}>{parts}{piece(at, end)}</p>;
  };
  const choose = (next: Chosen | null) => {
    setAllChecked(false);
    if (next && !(reviewing && chosen)) setLayout("both"); // while the citations are reviewed one by one, the user's choice stays
    setChosen(next);
  };
  const openPaper = (paper: number) => {
    setPdf(paper);
    setLayout("both");
  };
  const closeSource = () => {
    setReviewing(false);
    choose(null);
  };
  const open = (one: Cited) => choose({ work: one.work, place: `${one.at}/${one.place}`, claim: one.claim });
  /** The next citation that is not checked yet, also from the beginning again. */
  const nextOpen = (list: Cited[], after: number) => [...list.slice(after + 1), ...list.slice(0, after + 1)].find((one) => one.fits === null);
  const review = () => {
    setView("text");
    setReviewing(true);
    setPicked(null);
    open(nextOpen(steps, -1) ?? steps[0]);
  };
  const mark = async (fits: boolean | null) => {
    const now = steps[step];
    setNote("");
    try {
      await ask(`${address}/mark`, "PUT", { work: now.work, claim: now.claim, fits });
    } catch (problem) {
      setNote((problem as Error).message);
      return;
    }
    const marked = (one: Cited) => (same(one, now) ? { ...one, fits } : one);
    setDraft((old) => old && { ...old, citations: old.citations.map(marked) });
    if (!reviewing || fits === null) return;
    const next = nextOpen(steps.map(marked), step);
    if (next) open(next);
    else {
      closeSource();
      setAllChecked(true);
    }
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
  const takeWording = async (claim: string, text: string) => {
    place.current = article.current && placeInText(article.current);
    const at = box.current?.scrollTop ?? 0;
    setNote("");
    try {
      const { id } = await ask<{ id: number }>(`${address}/wording`, "PUT", { claim, text });
      showNear(null, 0);
      await Promise.all([refresh(), id === row.id && refreshDraft()]);
      if (id !== row.id) {
        remember(`scroll:${project.id}/drafts/${id}/text`, at);
        window.location.hash = `#/project/${project.id}/drafts/${id}`;
      }
    } catch (problem) {
      showNear(null, 0);
      setNote((problem as Error).message);
    }
  };
  const remove = async (one: DraftRow) => {
    const others = versions.filter((other) => other.id !== one.id);
    if (!(await sure(others.length > 0 ? `Delete version ${one.version} of draft ${one.family} forever? The other versions stay.` : `Delete draft ${one.family} forever?`, "Delete"))) return;
    const next = others.find((other) => other.id === one.parent) ?? others[others.length - 1];
    void act(async () => {
      await ask(`projects/${project.id}/drafts/${one.id}`, "DELETE");
      if (one.id === row.id) window.location.hash = `#/project/${project.id}/drafts${next ? `/${next.id}` : ""}`;
    });
  };
  const removeAll = async () => {
    if (await sure(`Delete draft ${row.family} with all its ${versions.length} versions forever?`, "Delete all")) void act(async () => { await ask(`${address}?versions=true`, "DELETE"); window.location.hash = `#/project/${project.id}/drafts`; });
  };
  const edit = () => {
    place.current = article.current && placeInText(article.current);
    closeSource();
    setPicked(null);
    setNote("");
    setView("text");
    setEditing(draft.box);
  };
  const endEdit = () => {
    place.current = area.current && placeInBox(area.current);
    remember(kept, undefined);
    setAdding(null);
    setNote("");
    setEditing(null);
  };
  const change = (now: Box) => {
    setEditing(now);
    remember(kept, now.text === draft.box.text ? undefined : now);
  };
  const saveEdit = async () => {
    setSaving(true);
    setNote("");
    try {
      const { id } = await ask<{ id: number }>(`${address}/text`, "PUT", editing);
      await Promise.all([refresh(), id === row.id && refreshDraft()]);
      endEdit();
      if (id !== row.id) window.location.hash = `#/project/${project.id}/drafts/${id}`;
    } catch (problem) {
      setNote((problem as Error).message);
    }
    setSaving(false);
  };
  const cancelEdit = async () => {
    if (editing!.text === draft.box.text || (await sure("Close without saving? Your changes to this text will be lost.", "Don't save"))) endEdit();
  };
  /** Puts the number of a work at the cursor, or into the citation that ends there. */
  const insert = (work: number) => {
    const field = area.current!;
    const works = editing!.works.includes(work) ? editing!.works : [...editing!.works, work];
    const number = works.indexOf(work) + 1;
    const at = field.selectionEnd;
    const before = field.value.slice(0, at);
    const inside = /\[\d[\d\s,;–-]*\]$/.test(before) && !/\\\[[^\]]*\]$/.test(before);
    field.focus();
    field.setSelectionRange(inside ? at - 1 : at, inside ? at - 1 : at);
    document.execCommand("insertText", false, inside ? `, ${number}` : `${/\S$/.test(before) ? " " : ""}[${number}]`); // unlike setRangeText, Ctrl+Z can undo it
    if (inside) field.setSelectionRange(field.selectionEnd + 1, field.selectionEnd + 1);
    change({ text: field.value, works });
  };
  const others = versions.filter((one) => one.id !== row.id && one.words > 0);
  const against = others.find((one) => one.id === other) ?? others.findLast((one) => one.version < row.version) ?? others[0];
  const parent = versions.find((one) => one.id === row.parent);
  const listing = view === "references";
  const source = project.papers.find((paper) => paper.id === pdf);

  const canEdit = !writing && !row.checking && !row.helping;
  const checkList = (
    <CheckList
      problems={problems}
      opened={opened}
      setOpened={setOpened}
      withNumbers={withNumbers}
      openPaper={openPaper}
      cite={(work, claim) => numbers.has(work) && (
        <button className="cite" data-tip={`${inShort(draft.works[work])}\nClick to compare the sentence with what your papers say about it.`} onClick={() => {
          const one = steps.find((other) => same(other, { work, claim }));
          if (one && !editing) {
            setView("text"); // where the sentence is marked
            open(one);
          } else choose({ work, place: "", claim });
        }}>[{numbers.get(work)}]</button>
      )}
      find={editing ? undefined : ({ sentence, text }, words) => {
        closeSource();
        if (words) showNear({ sentence: sentence!, pinned: true }, 200); // after the text is there
        seek.current = sentence!;
        setPicked({ first: sentence!, last: sentence!, text });
        setView("text");
      }}
      edit={editing || !canEdit ? undefined : ({ sentence }) => {
        target.current = draft.text.slice(...draft.sentences[sentence!]).replace(TAG, (tag) => `[${worksIn(tag).map((work) => numbers.get(work)).join(", ")}]`); // as it stands in the box
        edit();
      }}
      keep={editing || writing ? undefined : (found, kept) => void act(async () => {
        await ask(`${address}/keep`, "PUT", { codes: found.map((one) => one.code), claim: found[0].text, kept });
        await refreshDraft();
      })}
    />
  );
  const issues = rowsOf(problems.filter(isOpen)).length; // what is settled is in the list, but not counted
  const words = editing ? editing.text.replace(/(?<!\\)\[\d[\d\s,;–-]*\]/g, " ").split(/\s+/).filter((word) => /[\p{L}\p{N}]/u.test(word)).length : row.words;
  const working = writing || row.checking || row.helping;
  const cost = draft.cost === 0 ? "free, on this computer" : draft.cost === null ? "cost not known, see your OpenRouter account" : money(draft.cost);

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
              <button className="plain" aria-pressed={view === "text"} disabled={editing !== null} data-tip={editing ? "Save or cancel your changes first" : "Show the text of the draft, without the PDF"} onClick={() => { closeSource(); setView("text"); setLayout("text"); }}>
                Draft
              </button>
              {!writing && against && row.words > 0 && (
                <button className="plain" aria-pressed={view === "changes"} disabled={editing !== null} data-tip={editing ? "Save or cancel your changes first" : "Show what is different from another version"} onClick={() => { closeSource(); setView("changes"); }}>
                  Changes
                </button>
              )}
              {!writing && (problems.length > 0 || view === "check") && (
                <button className="plain" aria-pressed={view === "check"} disabled={editing !== null} data-tip={editing ? "Save or cancel your changes first" : "What the app found by itself, such as doubtful citations and sentences that are too close to a paper"} onClick={() => { closeSource(); setView("check"); }}>
                  Issues <span className="count">{issues}</span>
                </button>
              )}
              <button className="plain" aria-pressed={listing} disabled={writing || editing !== null} data-tip={editing ? "Save or cancel your changes first" : writing ? "Ready when the draft is finished" : "Show all works that the draft cites"} onClick={() => { closeSource(); setView("references"); }}>
                References <span className="count">{numbers.size}</span>
              </button>
            </div>
            {versions.length > 1 && !editing && (
              <VersionMenu row={row} versions={versions} why={reason} open={(one) => { window.location.hash = `#/project/${project.id}/drafts/${one.id}`; }} remove={remove} removeAll={removeAll} />
            )}
            {working && (
              <>
                <span className="quiet" role="status">
                  {stopping ? "Stopping…" : writing ? (row.checking ? "Checking citations and originality…" : row.change && !row.words ? "The model is reading your request…" : row.words ? `Writing… ${row.words.toLocaleString()} words` : "The model is reading and thinking…") : row.checking ? "Comparing your sentences with your papers…" : row.helping === "wordings" ? "Looking for other wordings…" : "Looking for questions…"}
                </span>
                {(writing || row.helping) && (
                  <button className="push" disabled={stopping} data-tip={writing ? "Stop all drafts of this run. What is written so far is kept. An online model must be paid for it." : "Stop looking. The draft stays as it is."} onClick={() => act(() => ask("drafts/stop", "POST"))}>
                    Stop
                  </button>
                )}
              </>
            )}
            {!writing && draft.text && (view === "text" || view === "check") && (
              <div className="row actions">
                {editing ? (
                  <>
                    <button className="main" disabled={saving} data-tip={row.edited ? "Keep your changes in this version" : "Keep your changes as a new version. This version stays as it is."} onClick={saveEdit}>Save changes</button>
                    <button disabled={saving} data-tip="Close without saving. Your changes will be lost." onClick={cancelEdit}>Cancel</button>
                    <button aria-pressed={adding !== null} data-tip="Choose a work and put its number at the cursor" onClick={() => setAdding(adding === null ? nearCursor(area.current!) : null)}>Add a citation</button>
                  </>
                ) : (
                  <>
                    {steps.length > 0 && (
                      <button aria-pressed={reviewing} onClick={reviewing ? closeSource : review} data-tip={`${checked === steps.length ? "You have checked every citation. Click to go through them again." : `Go through the citations one by one, compare each with its source and mark it as right or wrong. You have checked ${checked} of ${steps.length}.`}`}>
                        Review citations <span className="count">{checked}/{steps.length}</span>
                      </button>
                    )}
                    {[...draft.text.matchAll(TAG)].some(([tag]) => worksIn(tag).length > 0) && <button onClick={() => { closeSource(); setThinning(true); }} data-tip="Keep only the strongest works behind each claim, and cite no work again and again. The words stay as they are.">Fewer citations</button>}
                    <button onClick={edit} data-tip="Change the text yourself">Edit</button>
                    <button onClick={() => setExporting(true)} data-tip="Save this version as a file for Word or LaTeX, with its references">Export</button>
                  </>
                )}
              </div>
            )}
          </div>
          {note && <p className="notice bad" role="alert">{note}</p>}
          {allChecked && <p className="notice good" role="status">You have checked all {steps.length} citations. {steps.some((one) => one.fits === false) ? "Those that you marked as wrong are listed in Issues." : "You marked all of them as right."}</p>}
          <div className="scroll" key={`${view} ${editing !== null}`} ref={box}>
            <h1>Draft {row.family}{versions.length > 1 || row.version > 1 ? `, version ${row.version}` : ""}</h1>
            {view !== "check" && <p className="quiet">{row.edited ? `Edited by you, ${new Date(row.edited * 1000).toLocaleString()}. Made from version ${parent?.version ?? "that was deleted"} by ${draft.model_name}` : draft.model_name}</p>}
            {editing && <p className="quiet about" id="edit-hint">A number in brackets is a citation. You can move it, delete it, or type one that is already used. Leave an empty line between paragraphs. A line that begins with # is a heading.</p>}
            {!writing && !editing && draft.text && (listing || (view === "text" && layout === "text")) && <p className="quiet about">{listing ? "Click a number to see what your papers say about the work." : "Click a citation to compare the sentence with its source."}</p>}
            {row.change && view !== "check" && <p className="request">You asked{parent && ` for this change of version ${parent.version}`}: “{row.change}”{draft.part && <span className="quiet"> Only for: “{draft.part}”</span>}</p>}
            {draft.error && <p className="notice warn">{draft.error}</p>}
            {!writing && row.change && !draft.text && parent && (
              <a className="button back" href={`#/project/${project.id}/drafts/${parent.id}`} data-tip="Open the version that you wanted to change, with your request in the box" onClick={() => remember(`follow:${project.id}/${parent.id}`, row.change)}>Back to version {parent.version}</a>
            )}
            {editing ? (
              <>
                {problems.length > 0 && (
                  <details>
                    <summary data-tip="What the app found by itself, such as doubtful citations and sentences that are too close to a paper">Issues ({issues})</summary>
                    {checkList}
                  </details>
                )}
                <textarea ref={area} aria-label="Text of the draft" aria-describedby="edit-hint" value={editing.text} onChange={(event) => change({ ...editing, text: event.target.value })} />
              </>
            ) : listing ? (
              <ul className="references numbered">
                {[...numbers].map(([work, number]) => (
                  <li key={work}>
                    <button className="cite" aria-pressed={chosen?.work === work} data-tip="See what your papers say about this work" onClick={() => choose({ work, place: "", claim: "" })}>[{number}]</button> <WorkText work={draft.works[work]} />
                  </li>
                ))}
              </ul>
            ) : view === "check" ? (
              problems.length > 0 ? checkList : <p className="quiet">Nothing is left to check here.</p>
            ) : view === "changes" && against ? (
              <Changes key={against.id} project={project.id} draft={draft} numbers={numbers} others={others} against={against} choose={setOther} />
            ) : (
              <>
                {bands.size > 0 && !writing && <Similarity levels={[...bands.values()].map((one) => one.level!)} shown={colours} show={(next) => { setColours(next); remember("similarity", next); }} />}
                <article ref={article}>{[...draft.text.matchAll(/[^\n]+(?:\n[^\n]+)*/g)].map(paragraph)}</article>
                {!writing && draft.text && (
                  <details className="ideas" open={recall<boolean>("ideas") ?? true} onToggle={(event) => remember("ideas", event.currentTarget.open)}>
                    <summary data-tip="Open points of this draft that only you can decide">Questions to think about{draft.questions.length > 0 && ` (${draft.questions.length})`}</summary>
                    {draft.questions.length > 0 ? (
                      <ul>{draft.questions.map((one, i) => <li key={i}>{question(one, i)}</li>)}</ul>
                    ) : (
                      <>
                        <p className="quiet">A model can look for points that this draft leaves open, for example where two papers disagree.</p>
                        <HelpButtons address={address} what="questions" row={row} busy={busy} refresh={refresh} />
                      </>
                    )}
                  </details>
                )}
                <details>
                  <summary data-tip="The text that you gave the model for this draft">Your {row.change && "first "}request ({draft.length.toLocaleString()} words asked for)</summary>
                  <p className="request">{draft.prompt || "None"}</p>
                </details>
                {!writing && !row.helping && (
                  <div className="row ending">
                    <button onClick={() => remove(row)} data-tip={versions.length > 1 ? "Delete this version forever" : "Delete this draft forever"}>{versions.length > 1 ? "Delete this version" : "Delete this draft"}</button>
                    {versions.length > 1 && !versions.some((one) => one.state === "writing") && <button onClick={removeAll} data-tip="Delete this draft with every version of it">Delete all {versions.length} versions</button>}
                  </div>
                )}
              </>
            )}
          </div>
          {!writing && draft.text && !chosen && !listing && view !== "check" && !editing && <FollowUp project={project.id} draft={draft} picked={picked} clear={() => { setPicked(null); window.getSelection()?.removeAllRanges(); }} busy={busy} refresh={refresh} />}
          {chosen && step >= 0 && <CheckBar one={steps[step]} doubt={doubt && `${doubt.verdict === "yes" ? "The app put this source here." : doubt.verdict === "no" ? "It does not seem to fit." : "It fits only partly."} ${withNumbers(doubt.reason)}`} number={step + 1} count={steps.length} mark={mark} go={(by) => open(steps[step + by])} />}
          {chosen && <Source key={`${chosen.place} ${chosen.work}`} project={project.id} chosen={chosen} number={numbers.get(chosen.work)!} work={draft.works[chosen.work]} pdf={pdf} setPdf={setPdf} loaded={reveal} close={closeSource} />}
          {editing && adding !== null && !chosen && <AddCitation project={project.id} works={editing.works} near={adding} add={insert} close={() => setAdding(null)} />}
        </section>
      </div>
      {near && bands.get(near.sentence) && !editing && view === "text" && (
        <Wordings
          key={near.sentence}
          problem={bands.get(near.sentence)!}
          pinned={near.pinned}
          sentence={() => article.current?.querySelector<HTMLElement>(`[data-sentence="${near.sentence}"]`) ?? null}
          current={draft.text.slice(...draft.sentences[near.sentence])}
          text={(one) => <Formulas text={withNumbers(one.replace(/\[([^\]]*)\]/g, (whole, inside: string) => (/^\s*W\d/.test(inside) ? inside.split(/[,;]/).map((work) => `[${work.trim()}]`).join(", ") : whole)))} />}
          take={(one) => takeWording(bands.get(near.sentence)!.text, one)}
          edit={edit}
          openPaper={openPaper}
          stay={() => clearTimeout(wait.current)}
          pin={() => setNear((now) => now && !now.pinned ? { ...now, pinned: true } : now)}
          search={(claim, tried) => row.helping && tried ? null : <HelpButtons address={address} what="wordings" claim={claim} row={row} busy={busy} refresh={refresh} />}
          leave={() => showNear(null, 350)}
          close={() => showNear(null, 0)}
        />
      )}
      {!writing && draft.text && (
        <StatusHere>
          {editing && <Saved yes={editing.text === draft.box.text} />}
          <span data-tip={picked ? "Words in the selected sentences, and in the whole draft" : "Words in this draft"}>{picked && !editing ? `${picked.text.split(/\s+/).length} of ` : ""}{words.toLocaleString()} words{picked && !editing ? " selected" : ""}</span>
          <span data-tip="Works that this draft cites">{numbers.size} references</span>
          {steps.length > 0 && <span data-tip="Citations that you have compared with their sources">{checked} of {steps.length} citations reviewed</span>}
          <span data-tip="What the app found and you have not settled yet">{issues} {issues === 1 ? "issue" : "issues"}</span>
          <span data-tip={`Written by ${draft.model_name}`}>{row.edited ? "Edited by you" : cost}</span>
        </StatusHere>
      )}
      {thinning && <FewerDialog address={address} close={() => setThinning(false)} done={async (id) => { await refresh(); setThinning(false); window.location.hash = `#/project/${project.id}/drafts/${id}`; }} />}
      {exporting && <ExportDialog project={project} draft={draft} toCheck={rowsOf(problems.filter((one) => isOpen(one) && one.code !== "close" && one.code !== "copied")).length} tooClose={draft.problems.filter((one) => one.code === "close" || one.code === "copied").length} unchecked={steps.length - checked} citations={steps.length} close={() => setExporting(false)} />}
    </main>
  );
}

function WorkText({ work }: { work?: Work }) {
  return work ? <Reference work={work} /> : <span className="quiet">The details of this work are missing.</span>;
}

/** What the user's papers say about a cited work: the sentences most like the claim first. */
function Source({ project, chosen, number, work, pdf, setPdf, loaded, close }: { project: string; chosen: Chosen; number: number; work?: Work; pdf: number | null; setPdf: (paper: number) => void; loaded: () => void; close: () => void }) {
  const { data, error } = useData<Evidence>(`projects/${project}/works/${chosen.work}`);
  const claim = wordsOf(chosen.claim);
  const alike = (text: string) => [...wordsOf(text)].filter((word) => claim.has(word)).length;
  const sentences = [...(data?.sentences ?? [])].sort((a, b) => alike(b.text) - alike(a.text));
  const own = data?.papers[0];
  const first = own?.id ?? sentences[0]?.paper;
  useEffect(() => {
    if (first !== undefined) setPdf(first);
  }, [first, setPdf]);
  useEffect(loaded, [loaded, data]);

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
          <strong data-tip="The sentences most like the draft come first. Click a title to see that PDF.">What your papers say about it</strong>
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

/** Whether these are the same work and the same sentence */
const same = (one: { work: number; claim: string }, other: { work: number; claim: string } | null) => one.work === other?.work && one.claim === other.claim;

/** The sentence before the cursor and the one after it */
const nearCursor = ({ value, selectionEnd: at }: HTMLTextAreaElement) => value.slice(Math.max(0, at - 250), at + 100);

const wordsOf = (text: string) => new Set(text.replace(TAG, " ").toLowerCase().match(/\p{L}{4,}/gu) ?? []);

/** Why there is this version */
const reason = (row: DraftRow) => (row.change ? `: ${short(row.change)}` : row.edited ? ": edited by you" : "");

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
  const all = new Map(numbers); // one number for each work, or the same number could mean two: those that only the other version cites come after the others
  for (const [tag] of old?.text.matchAll(TAG) ?? []) for (const work of worksIn(tag)) if (!all.has(work)) all.set(work, all.size + 1);
  const show = (text: string, removed = false) => {
    const pieces: ReactNode[] = [];
    let at = 0;
    for (const match of text.matchAll(TAG)) {
      pieces.push(<Formulas key={`t${at}`} text={text.slice(at, match.index)} />);
      const works = worksIn(match[0]);
      if (removed) works.forEach((work, i) => pieces.push(<del key={`${match.index}/${i}`} className="cite" data-tip={`Taken out here${numbers.has(work) ? ", but still cited elsewhere in this version" : ". This version no longer cites it"}:\n${inShort(old?.works[work] ?? draft.works[work])}`}>[{all.get(work)}]</del>));
      else works.forEach((work, i) => pieces.push(<span key={`${match.index}/${i}`} className="cite" data-tip={inShort(draft.works[work] ?? old?.works[work])}>[{numbers.get(work)}]</span>));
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
            {others.map((one) => <option key={one.id} value={one.id}>version {one.version}{reason(one)}</option>)}
          </select>
        </label>
        <span className="quiet"><ins>Underlined</ins> text is only in this version, <del>crossed out</del> text only in version {against.version}.{parts?.some(({ kind, text }) => kind === "removed" && text.match(TAG)) && <> Numbers are those of this version.{all.size > numbers.size && ` Works that only version ${against.version} cites have numbers from ${numbers.size + 1}.`}</>}</span>
      </div>
      {error && <p className="notice bad">{error}</p>}
      {parts?.every((part) => part.kind === "same") && <p className="quiet">Both versions have the same text.</p>}
      <article>
        <p>{old && parts?.map(({ kind, text }, i) => (kind === "same" ? <Fragment key={i}>{show(text)}</Fragment> : kind === "added" ? <ins key={i}>{show(text)}</ins> : <Fragment key={i}>{text.replace(TAG, "").trim() ? <del>{show(text, true)}</del> : show(text, true)}</Fragment>))}</p>
      </article>
    </>
  );
}
