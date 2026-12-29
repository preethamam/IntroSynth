import { useLayoutEffect, useRef, useState } from "react";
import { type Category, type DraftList, LIST_HINTS, LISTS, type PaperRow, type Project } from "./api";
import { Icon } from "./Icon";
import { recall, remember, startRound } from "./view";

interface Props {
  project: Project;
  drafts: DraftList | null;
  draft?: number; // the open one
  tab?: string;
  paper?: number;
  hide: () => void;
  outline: (place: HTMLElement | null) => void; // Review draws the outline of the open paper here
}

/** All papers of the project in their lists, like the files of a program. */
export function PapersPanel({ project, drafts, draft, tab, paper, hide, outline }: Props) {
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

  const toggle = (name: Category | "drafts") => {
    const next = closed.includes(name) ? closed.filter((other) => other !== name) : [...closed, name];
    setClosed(next);
    remember("lists:closed", next);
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
      <a className="overview" href={`#/project/${id}/drafts`} aria-current={tab === "drafts" && !draft ? "page" : undefined} data-tip="Let a model write introductions from your papers. You see the cost before you start, or use a free model on this computer.">
        New drafts
      </a>
      <input type="search" placeholder="Search titles" aria-label="Search titles" data-tip="Show only papers with these words in the title or file name" value={search} onChange={(event) => { setSearch(event.target.value); remember(`search:${id}`, event.target.value || undefined); }} />
      <div className="lists" ref={list}>
        {newest.length > 0 && (
          <section>
            <h2>
              <button className="plain" aria-expanded={!closed.includes("drafts")} onClick={() => toggle("drafts")} data-tip="Introductions that a model wrote from your papers. Click to fold or open the list.">
                <Icon name={closed.includes("drafts") ? "right" : "down"} />
                <Icon name="text" />
                Drafts <span className="count">{newest.length}</span>
              </button>
            </h2>
            {!closed.includes("drafts") &&
              newest.map(({ id: number, family: name, version, model_name, created, state, words }) => {
                const unsaved = rows.find((one) => one.family === name && recall(`edit:${id}/${one.id}`) !== undefined);
                return (
                <a key={number} className="paper" href={`#/project/${id}/drafts/${unsaved?.id ?? number}`} aria-current={name === family ? "page" : undefined} data-tip={`${model_name}\n${new Date(created * 1000).toLocaleString()}${state === "done" ? `, ${words.toLocaleString()} words` : ""}${unsaved ? `\nVersion ${unsaved.version} has changes that are not saved yet.` : ""}`}>
                  <span className="name">
                    Draft {name}, {version > 1 ? `version ${version}` : model_name.replace(/^.*?: /, "")}
                    {state !== "done" && <span className="state">{state === "writing" ? (words ? `Writing… ${words.toLocaleString()} words` : "Reading…") : state === "stopped" ? "Stopped" : "Failed"}</span>}
                  </span>
                  {unsaved && <span className="unsaved" aria-label="Changes not saved yet">●</span>}
                </a>
                );
              })}
          </section>
        )}
        {(Object.keys(LISTS) as Category[]).map((name) => {
          const rows = found.filter((row) => row.category === name);
          const open = !closed.includes(name) || (search !== "" && rows.length > 0);
          return (
            <section key={name}>
              <h2>
                <button className="plain" aria-expanded={open} onClick={() => toggle(name)} data-tip={`${LIST_HINTS[name]}\nClick to fold or open the list.`}>
                  <Icon name={open ? "down" : "right"} />
                  <Icon name={name} />
                  {LISTS[name]} <span className="count">{search ? `${rows.length} of ${counts[name]}` : counts[name]}</span>
                </button>
              </h2>
              {open && !search && rows.length === 0 && <p className="quiet none">No papers</p>}
              {open && rows.map((row) => <PaperLink key={row.id} row={row} href={`#/project/${id}/${name}/${row.id}`} current={row.id === paper} unsaved={recall(`draft:${id}/${row.id}`) !== undefined} start={() => startRound(id, name, papers)} />)}
            </section>
          );
        })}
      </div>
      <div className="outline" ref={outline} />
    </aside>
  );
}

function PaperLink({ row, href, current, unsaved, start }: { row: PaperRow; href: string; current: boolean; unsaved: boolean; start: () => void }) {
  const doubts = row.review === "" ? row.flags.map((flag) => flag.message) : [];
  const facts = [...doubts, row.review === "accepted" && "Checked by you", row.edited === 1 && "Edited", unsaved && "Changes not saved yet"].filter(Boolean);
  return (
    <a className="paper" href={href} data-tip={[row.title || row.file, ...facts].join("\n")} aria-current={current ? "page" : undefined} onClick={start}>
      <span className="name">{row.title || row.file}</span>
      {unsaved && <span className="unsaved" aria-label="Changes not saved yet">●</span>}
      {row.review === "accepted" && <Icon name="check" />}
    </a>
  );
}
