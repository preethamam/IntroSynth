import { Fragment, useEffect, useRef, useState } from "react";
import { type Part, TOPICS } from "./guide";
import { SUBTITLE } from "./view";

const GROUPS = [...new Set(TOPICS.map(({ group }) => group))];

export function HelpPage({ topic }: { topic?: string }) {
  const [search, setSearch] = useState("");
  const words = search.toLowerCase().split(/\s+/);
  const found = TOPICS.filter(({ title, text }) => words.every((word) => `${title} ${text.map(wordsOf).join(" ")}`.replaceAll("**", "").toLowerCase().includes(word)));
  const at = Math.max(0, TOPICS.findIndex(({ id }) => id === topic));
  const { id, title, hint, text, go } = TOPICS[at];
  const [before, after] = [TOPICS[at - 1], TOPICS[at + 1]];
  const heading = useRef<HTMLHeadingElement>(null);
  const first = useRef(true);
  useEffect(() => {
    if (!first.current) heading.current?.focus({ preventScroll: true }); // so that a screen reader reads the new topic
    first.current = false;
    window.scrollTo(0, 0);
  }, [id]);

  return (
    <main className="page help">
      <header>
        <strong>IntroSynth</strong>
        <span className="quiet">{SUBTITLE}</span>
      </header>
      <nav aria-label="Help topics">
        <h1>Help</h1>
        <input type="search" placeholder="Search in the help" aria-label="Search in the help" data-tip="Show only topics with these words" value={search} onChange={(event) => setSearch(event.target.value)} />
        {GROUPS.map((group) => {
          const topics = found.filter((one) => one.group === group);
          return topics.length > 0 && (
            <Fragment key={group}>
              <h2>{group}</h2>
              {topics.map((one) => (
                <a key={one.id} href={`#/help/${one.id}`} aria-current={one.id === id ? "page" : undefined} data-tip={one.hint}>
                  {one.title}
                </a>
              ))}
            </Fragment>
          );
        })}
        {found.length === 0 && <p className="quiet">Nothing was found. Try another word.</p>}
      </nav>
      <section className="panel">
        <h2 ref={heading} tabIndex={-1}>{title}</h2>
        <p className="quiet">{hint}</p>
        {text.map((part, i) => <Block key={`${id}/${i}`} part={part} />)}
        {go && <p><a className="button" href={go[0]} data-tip="Leave the guide and open this page">{go[1]}</a></p>}
        <div className="row steps">
          {before && <a className="button" href={`#/help/${before.id}`} data-tip={before.hint}>← {before.title}</a>}
          {after && <a className="button push" href={`#/help/${after.id}`} data-tip={after.hint}>Next: {after.title} →</a>}
        </div>
      </section>
    </main>
  );
}

function wordsOf(part: Part): string {
  if (typeof part === "string") return part;
  if (Array.isArray(part)) return part.join(" ");
  return "steps" in part ? part.steps.join(" ") : "";
}

function Block({ part }: { part: Part }) {
  if (typeof part === "string") return <p><Words text={part} /></p>;
  if (Array.isArray(part)) return <ul>{part.map((line, i) => <li key={i}><Words text={line} /></li>)}</ul>;
  if ("steps" in part) return <ol>{part.steps.map((line, i) => <li key={i}><Words text={line} /></li>)}</ol>;
  if ("picture" in part) return (
    <figure>
      <img src={`/guide/${part.picture}.webp`} alt={part.shows} />
      <figcaption className="quiet">{part.shows}</figcaption>
    </figure>
  );
  return (
    <video controls preload="metadata" poster="/guide/tour.webp" aria-label="Video: how to use IntroSynth">
      <source src={part.video} type="video/mp4" />
      <track kind="captions" src={part.video.replace(".mp4", ".vtt")} srcLang="en" label="English" default />
    </video>
  );
}

function Words({ text }: { text: string }) {
  return text.split("**").map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : <Fragment key={i}>{part}</Fragment>));
}
