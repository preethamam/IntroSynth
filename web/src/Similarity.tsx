import { type ReactNode, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { Problem, Wording } from "./api";

const LEVELS = ["Reworded", "A little close", "Close", "Very close"];
type Tone = Wording["tone"];
const TONES: [Tone, string, string][] = [
  ["neutral", "Rephrased", "The same tone, built in another way"],
  ["formal", "Formal", "Precise and impersonal, as in a strict journal"],
  ["friendly", "Friendlier", "Warm and easy to follow"],
  ["plain", "Shorter", "As few and as simple words as possible"],
];

/** What the colours in the text mean, and a button to hide them. */
export function Similarity({ levels, shown, show }: { levels: number[]; shown: boolean; show: (shown: boolean) => void }) {
  return (
    <div className="row similarity">
      <span className="quiet">Close to your papers:</span>
      {[1, 2, 3, 0].filter((level) => levels.includes(level)).map((level) => (
        <span key={level} className={shown ? `near near-${level}` : "quiet"}>{LEVELS[level]} <span className="count">{levels.filter((one) => one === level).length}</span></span>
      ))}
      <button type="button" className="link" data-tip={shown ? "Read the text without these colours" : "Mark the sentences that are or were close to one of your papers"} onClick={() => show(!shown)}>{shown ? "Hide colours" : "Show colours"}</button>
    </div>
  );
}

interface Props {
  problem: Problem;
  pinned: boolean; // opened with a click or a key, so it stays until it is closed
  sentence: () => HTMLElement | null;
  current: string; // the sentence as it is now
  text: (wording: string) => ReactNode; // with the numbers of the works
  take: (wording: string) => Promise<void>;
  edit: () => void;
  openPaper: (paper: number) => void;
  stay: () => void; // the mouse has reached the box
  pin: () => void; // the user works in the box, so it stays
  leave: () => void;
  close: () => void;
  search: (claim?: string, tried?: boolean) => ReactNode; // the buttons to look for wordings: of this sentence, or of all close ones
}

/** The box below a coloured sentence: why it has its colour, and a button for each tone that shows the sentence in it. */
export function Wordings({ problem, pinned, sentence, current, text, take, edit, openPaper, stay, pin, leave, close, search }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [taking, setTaking] = useState(false);
  const level = problem.level ?? 0;
  const choices = problem.wordings ?? [];
  const [tone, setTone] = useState<Tone>(() => (choices.find((one) => one.text === current && one.tone !== "before") ?? TONES.map(([name]) => choices.find((one) => one.tone === name)).find(Boolean))?.tone ?? TONES.find(([name]) => problem.checking?.[name])?.[0] ?? "neutral");
  const shown = choices.find((one) => one.tone === tone);
  const earlier = choices.some((one) => one.tone === "before") || problem.before;
  const tab = (name: Tone, title: string, hint: string, there: boolean) => (
    <button key={name} type="button" className={there ? "plain" : "plain missing"} aria-pressed={tone === name} data-tip={there ? hint : `${hint}\nNot found yet`} onClick={() => setTone(name)}>{title}</button>
  );

  useLayoutEffect(() => {
    const card = box.current!, target = sentence();
    if (!target) return;
    card.showPopover();
    const put = () => {
      const lines = target.getClientRects(), first = lines[0], last = lines[lines.length - 1];
      const area = target.closest(".scroll")!.getBoundingClientRect();
      const below = window.innerHeight - last.bottom - 12, above = first.top - 12;
      const under = below >= Math.min(card.scrollHeight, 260) || below >= above;
      card.style.width = `${Math.min(area.width - 32, 560)}px`;
      card.style.maxHeight = `${Math.max(140, under ? below : above)}px`;
      card.style.left = `${Math.max(area.left + 12, Math.min(last.left, area.right - card.offsetWidth - 16))}px`;
      card.style.top = `${under ? last.bottom + 4 : Math.max(8, first.top - card.offsetHeight - 4)}px`;
    };
    put();
    const watch = new ResizeObserver(put); // the buttons and the wordings come later
    watch.observe(card);
    return () => watch.disconnect();
  }, []);

  useEffect(() => {
    if (pinned && !box.current!.contains(document.activeElement)) box.current!.focus({ preventScroll: true });
    const key = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      if (box.current!.contains(document.activeElement)) sentence()?.focus({ preventScroll: true });
      close();
    };
    const outside = (event: Event) => { if (!box.current!.contains(event.target as Node) && !sentence()?.contains(event.target as Node)) close(); };
    document.addEventListener("keydown", key);
    document.addEventListener("pointerdown", outside);
    document.addEventListener("scroll", outside, true);
    return () => {
      document.removeEventListener("keydown", key);
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("scroll", outside, true);
    };
  }, [pinned]);

  return (
    <div ref={box} popover="manual" className="wordings" role="dialog" aria-label="Other wordings for this sentence" tabIndex={-1} onPointerEnter={stay} onPointerLeave={leave} onClick={pin}>
      <div className="row">
        <span className={`near near-${level}`}>{level > 0 ? `${LEVELS[level]} to one of your papers` : "No longer close to your papers"}</span>
        <button type="button" className="link push" data-tip="Change the text yourself" onClick={edit}>Edit it myself</button>
        <button type="button" className="link" data-tip="Close this box" onClick={close}>Close</button>
      </div>
      {problem.source && level > 0 && (
        <p className="quiet">
          Your paper says: “{problem.source.text}”{" "}
          <button type="button" className="link" data-tip="Show the PDF of this paper" onClick={() => openPaper(problem.source!.paper)}>{problem.source.title}</button>
        </p>
      )}
      <div className="switch tones" role="group" aria-label="Tone">
        {TONES.map(([name, title, hint]) => tab(name, title, hint, Boolean(problem.checking?.[name]) || choices.some((one) => one.tone === name)))}
        {earlier && tab("before", "Earlier", "The sentence as it was before", true)}
      </div>
      <div className="wording" aria-live="polite">
        {shown ? (
          <>
            <p>{text(shown.text)}</p>
            <div className="row">
              {shown.text === current ? <span className="quiet">In the text now</span> : <button type="button" className="main" disabled={taking} data-tip="Put this in place of the sentence. You can come back and choose another one." onClick={() => { setTaking(true); void take(shown.text); }}>Use this</button>}
              {shown.level > 0 && <span className={`near near-${shown.level}`} data-tip="This wording is itself still close to one of your papers">{LEVELS[shown.level]}</span>}
            </div>
          </>
        ) : problem.checking?.[tone] ? (
          <>
            <p>{text(problem.checking[tone])}</p>
            <div className="row"><button type="button" className="main" disabled data-tip="Wait a moment. The model is checking that this says the same as your sentence.">Use this</button><span className="quiet" role="status">Checking the meaning…</span></div>
          </>
        ) : tone === "before" ? (
          <p className="quiet">{problem.before}</p>
        ) : (
          <>
            <p className="quiet">{problem.asked?.[tone] === "close" ? "The wordings that the model tried in this tone were too close to your paper." : problem.asked?.[tone] === "meaning" ? "The wordings that the model tried in this tone changed what the sentence says." : ""}</p>
            {search(problem.wordings || level === 0 ? problem.text : undefined, Boolean(problem.asked?.[tone]))}
          </>
        )}
      </div>
    </div>
  );
}
