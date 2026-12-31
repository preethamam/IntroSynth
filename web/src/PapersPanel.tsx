import { useLayoutEffect, useRef, useState } from "react";
import { type Category, type DraftList, LIST_HINTS, LISTS, type PaperRow, type Project } from "./api";
import { Icon } from "./Icon";
import { recall, remember, startRound, titleOf } from "./view";

const LONG = 20; // from so many papers on, a list has its letters beside it

interface Props {
  project: Project;
  drafts: DraftList | null;
  draft?: number; // the open one
  tab?: string;
  paper?: number;
  openDraft: () => void; // also for the draft that is open already: it shows its text again
  hide: () => void;
  outline: (place: HTMLElement | null) => void; // Review draws the outline of the open paper here
}

/** All papers of the project in their lists, like the files of a program. */
export function PapersPanel({ project, drafts, draft, tab, paper, openDraft, hide, outline }: Props) {
  const { id, papers, counts } = project;
  const [search, setSearch] = useState(recall<string>(`search:${id}`) ?? "");
  const [closed, setClosed] = useState(recall<(Category | "drafts")[]>("lists:closed") ?? ["excluded"]);
  const list = useRef<HTMLDivElement>(null);
  const words = search.toLowerCase().split(/\s+/);
  const found = papers.filter(({ title, file }) => words.every((word) => `${title} ${file}`.toLowerCase().includes(word)));
  const rows = drafts?.drafts ?? []; // the newest first
  const newest = [...new Set(rows.map((one) => one.family))].map((name) => {
    const versions = rows.filter((one) => one.family === name);
    return versions.find((one) => one.state === "writing" || one.words > 0) ?? versions[0]; // a change that failed has no text
  });
  const family = drafts?.drafts.find((one) => one.id === draft)?.family;
  const category = papers.find((one) => one.id === paper)?.category;

  useLayoutEffect(() => {
    list.current?.querySelector("a.paper[aria-current]")?.scrollIntoView({ block: "nearest" });
  }, [paper, category, draft]);

  const shown: (Category | "drafts")[] = [...(newest.length > 0 ? ["drafts" as const] : []), ...(Object.keys(LISTS) as Category[])];
  const place = (name: Category | "drafts") => ({ "--at": shown.indexOf(name), "--of": shown.length }) as React.CSSProperties;
  /** Opens a list, goes to its beginning if that is out of sight, or closes it. */
  const press = (name: Category | "drafts", title: HTMLElement) => {
    const content = () => title.parentElement!.querySelector<HTMLElement>(".inside");
    const go = () => content()?.scrollIntoView({ block: "start" });
    const now = content()?.getBoundingClientRect(), all = list.current!.getBoundingClientRect(), line = title.getBoundingClientRect().height;
    const below = (shown.length - shown.indexOf(name) - 1) * line, above = (shown.indexOf(name) + 1) * line;
    if (now && (now.top > all.bottom - below - 8 || now.top < all.top + above - 8)) return go();
    const next = now ? [...closed, name] : closed.filter((other) => other !== name);
    setClosed(next);
    remember("lists:closed", next);
    if (!now) requestAnimationFrame(go);
  };

  return (
    <aside className="papers" aria-label="Papers">
      <div className="head">
        <a className="overview" href={`#/project/${id}/all`} aria-current={!paper && tab === "all" ? "page" : undefined} data-tip="Read the papers, and see them all in a table">
          Overview
        </a>
        <button className="plain" onClick={hide} data-tip="Hide the list of papers" aria-label="Hide the list of papers">
          <Icon name="close" />
        </button>
      </div>
      <a className="overview new" href={`#/project/${id}/drafts`} aria-current={tab === "drafts" && !draft ? "page" : undefined} data-tip="Let a model write introductions from your papers. You see the cost before you start, or use a free model on this computer.">
        New drafts
        <Icon name="plus" />
      </a>
      <input type="search" placeholder="Search titles" aria-label="Search titles" data-tip="Show only papers with these words in the title or file name" value={search} onChange={(event) => { setSearch(event.target.value); remember(`search:${id}`, event.target.value || undefined); }} />
      <div className="lists" ref={list}>
        {newest.length > 0 && (
          <section style={place("drafts")}>
            <h2>
              <button className="plain" aria-expanded={!closed.includes("drafts")} onClick={(event) => press("drafts", event.currentTarget.parentElement!)} data-tip="Introductions that a model wrote from your papers. Click to go to the list, or to open or fold it.">
                <Icon name={closed.includes("drafts") ? "right" : "down"} />
                <Icon name="text" />
                Drafts <span className="count">{newest.length}</span>
              </button>
            </h2>
            {!closed.includes("drafts") && <div className="inside">
              {newest.map(({ id: number, family: name, version, model_name, created, state, words }) => {
                const unsaved = rows.find((one) => one.family === name && recall(`edit:${id}/${one.id}`) !== undefined);
                return (
                <a key={number} className="paper" onClick={openDraft} href={`#/project/${id}/drafts/${unsaved?.id ?? number}`} aria-current={name === family ? "page" : undefined} data-tip={`${model_name}\n${new Date(created * 1000).toLocaleString()}${state === "done" ? `, ${words.toLocaleString()} words` : ""}${unsaved ? `\nVersion ${unsaved.version} has changes that are not saved yet.` : ""}`}>
                  <span className="name">
                    Draft {name}, {version > 1 ? `version ${version}` : model_name.replace(/^.*?: /, "")}
                    {state !== "done" && <span className="state">{state === "writing" ? (words ? `Writing… ${words.toLocaleString()} words` : "Reading…") : state === "stopped" ? "Stopped" : "Failed"}</span>}
                  </span>
                  {unsaved && <span className="unsaved" aria-label="Changes not saved yet">●</span>}
                </a>
                );
              })}
            </div>}
          </section>
        )}
        {(Object.keys(LISTS) as Category[]).map((name) => {
          const rows = found.filter((row) => row.category === name);
          const letters = rows.map((row) => letterOf(row));
          const first = [...new Set(letters)];
          const open = !closed.includes(name) || (search !== "" && rows.length > 0);
          return (
            <section key={name} style={place(name)}>
              <h2>
                <button className="plain" aria-expanded={open} onClick={(event) => press(name, event.currentTarget.parentElement!)} data-tip={`${LIST_HINTS[name]}\nClick to go to the list, or to open or fold it.`}>
                  <Icon name={open ? "down" : "right"} />
                  <Icon name={name} />
                  {LISTS[name]} <span className="count">{search ? `${rows.length} of ${counts[name]}` : counts[name]}</span>
                </button>
              </h2>
              {open && !search && rows.length === 0 && <p className="quiet none inside">No papers</p>}
              {open && rows.length > 0 && (
                <div className="titles inside">
                  <div>
                    {rows.map((row, i) => <PaperLink key={row.id} row={row} letter={letters[i] !== letters[i - 1] ? `${name}-${letters[i]}` : undefined} href={`#/project/${id}/${name}/${row.id}`} current={row.id === paper} unsaved={recall(`draft:${id}/${row.id}`) !== undefined} start={() => startRound(id, name, papers)} />)}
                  </div>
                  {rows.length >= LONG && first.length > 1 && (
                    <div className="letters" role="group" aria-label={`Letters of the list ${LISTS[name]}`}>
                      {first.map((letter) => (
                        <button key={letter} className="plain" data-tip={letter === "#" ? "Go to the titles that begin with a number or a sign" : `Go to the titles that begin with ${letter}`} onClick={() => list.current?.querySelector(`[data-letter="${name}-${letter}"]`)?.scrollIntoView({ block: "start" })}>{letter}</button>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </section>
          );
        })}
      </div>
      <div className="outline" ref={outline} />
    </aside>
  );
}

/** The first letter of the title, without its accent, or # */
const letterOf = (row: PaperRow) => titleOf(row).normalize("NFD").match(/[\p{L}\p{N}]/u)?.[0].toUpperCase().replace(/[^A-Z]/, "#") ?? "#";

function PaperLink({ row, letter, href, current, unsaved, start }: { row: PaperRow; letter?: string; href: string; current: boolean; unsaved: boolean; start: () => void }) {
  const doubts = row.review === "" ? row.flags.map((flag) => flag.message) : [];
  const facts = [...doubts, row.review === "accepted" && "Checked by you", row.edited === 1 && "Edited", unsaved && "Changes not saved yet"].filter(Boolean);
  return (
    <a className="paper" href={href} data-letter={letter} data-tip={[row.title || row.file, ...facts].join("\n")} aria-current={current ? "page" : undefined} onClick={start}>
      <span className="name">{row.title || row.file}</span>
      {unsaved && <span className="unsaved" aria-label="Changes not saved yet">●</span>}
      {row.review === "accepted" && <Icon name="check" />}
    </a>
  );
}
