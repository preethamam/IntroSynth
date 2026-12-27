import { useLayoutEffect, useRef, useState } from "react";
import { type Category, LISTS, type PaperRow, type Project } from "./api";
import { Icon } from "./Icon";
import { recall, remember, startRound } from "./view";

interface Props {
  project: Project;
  tab?: string;
  paper?: number;
  hide: () => void;
  outline: (place: HTMLElement | null) => void; // Review draws the outline of the open paper here
}

/** All papers of the project in their lists, like the files of a program. */
export function PapersPanel({ project, tab, paper, hide, outline }: Props) {
  const { id, papers, counts } = project;
  const [search, setSearch] = useState(recall<string>(`search:${id}`) ?? "");
  const [closed, setClosed] = useState(recall<Category[]>("lists:closed") ?? ["excluded"]);
  const list = useRef<HTMLDivElement>(null);
  const words = search.toLowerCase().split(/\s+/);
  const found = papers.filter(({ title, file }) => words.every((word) => `${title} ${file}`.toLowerCase().includes(word)));
  const category = papers.find((one) => one.id === paper)?.category;

  useLayoutEffect(() => {
    list.current?.querySelector("a.paper[aria-current]")?.scrollIntoView({ block: "nearest" });
  }, [paper, category]);

  const toggle = (name: Category) => {
    const next = closed.includes(name) ? closed.filter((other) => other !== name) : [...closed, name];
    setClosed(next);
    remember("lists:closed", next);
  };

  return (
    <aside className="papers" aria-label="Papers">
      <div className="head">
        <a className="overview" href={`#/project/${id}/all`} aria-current={!paper && tab === "all" ? "page" : undefined}>
          Overview
        </a>
        <button className="plain" onClick={hide} title="Hide the list of papers" aria-label="Hide the list of papers">
          <Icon name="close" />
        </button>
      </div>
      <a className="overview" href={`#/project/${id}/drafts`} aria-current={tab === "drafts" ? "page" : undefined}>
        New drafts
      </a>
      <input type="search" placeholder="Search titles" aria-label="Search titles" value={search} onChange={(event) => { setSearch(event.target.value); remember(`search:${id}`, event.target.value || undefined); }} />
      <div className="lists" ref={list}>
        {(Object.keys(LISTS) as Category[]).map((name) => {
          const rows = found.filter((row) => row.category === name);
          const open = !closed.includes(name) || (search !== "" && rows.length > 0);
          return (
            <section key={name}>
              <h2>
                <button className="plain" aria-expanded={open} onClick={() => toggle(name)}>
                  <Icon name={open ? "down" : "right"} />
                  <Icon name={name} />
                  {LISTS[name]} <span className="count">{search ? `${rows.length} of ${counts[name]}` : counts[name]}</span>
                </button>
              </h2>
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
    <a className="paper" href={href} title={[row.title || row.file, ...facts].join("\n")} aria-current={current ? "page" : undefined} onClick={start}>
      <span className="name">{row.title || row.file}</span>
      {unsaved && <span className="unsaved" aria-label="Changes not saved yet">●</span>}
      {row.review === "accepted" && <Icon name="check" />}
    </a>
  );
}
