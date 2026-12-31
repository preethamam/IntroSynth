import { type FormEvent, useState } from "react";
import { ask, type Job, type Place, type ProjectSummary } from "./api";
import { CombineDialog } from "./CombineDialog";
import { FolderPicker } from "./FolderPicker";
import { deleteAll, MOVED, moveAll, ProjectMenu, targets } from "./ProjectMenu";
import { ReaderSetup } from "./ReaderSetup";
import { recall, remember, useKeptScroll, whereFrom } from "./view";

const TITLES: Record<Place, string> = { "": "All projects", archive: "Archive", trash: "Trash" };
const EMPTY: Record<Place, string> = {
  "": "You have no projects here. Older ones may be in the archive or the trash.",
  archive: "The archive is empty. Move projects here that you don't need every day.",
  trash: "The trash is empty.",
};

const ABOUT: Record<Place, string> = {
  "": "A project is one folder of papers on the same topic. Click a project to open it.",
  archive: "Projects that you don't need every day. You can move them back at any time.",
  trash: "Projects stay here until you delete them forever. Your PDF files are never deleted.",
};
const MOVE_HINTS: Record<Place, string> = { "": "Show the ticked projects under “All projects” again", archive: "Put the ticked projects away. You can move them back.", trash: "Move the ticked projects to the trash. You can move them back." };

type Column = "name" | "papers" | "changed";
const size = ({ counts }: ProjectSummary) => counts.review + counts.ready + counts.failed + counts.excluded;
const ORDER: Record<Column, (a: ProjectSummary, b: ProjectSummary) => number> = {
  name: (a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }),
  papers: (a, b) => size(a) - size(b),
  changed: (a, b) => a.changed - b.changed,
};

interface Props {
  place: Place;
  projects: ProjectSummary[] | null;
  job: Job;
  changed: () => void;
}

export function Home({ place, projects, job, changed }: Props) {
  useKeptScroll(`scroll:home${place}`, projects !== null);
  const [adding, setAdding] = useState(false);
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<{ by: Column; down: boolean }>(recall("sort") ?? { by: "changed", down: true });
  const [ticked, setTicked] = useState<string[]>([]);
  const [menu, setMenu] = useState<{ project: ProjectSummary; x: number; y: number } | null>(null);
  const [combining, setCombining] = useState<ProjectSummary[]>([]);
  const [note, setNote] = useState("");
  if (!projects) return <main />;

  const here = projects.filter((project) => project.place === place);
  const words = search.toLowerCase().split(/\s+/);
  const rows = here.filter((project) => words.every((word) => `${project.name} ${whereFrom(project)}`.toLowerCase().includes(word)));
  rows.sort((a, b) => ORDER[sort.by](a, b) * (sort.down ? -1 : 1));
  const chosen = rows.filter((project) => ticked.includes(project.id)); // only what can be seen
  const showForm = place === "" && (adding || projects.length === 0);

  const done = (problem: string) => {
    setNote(problem);
    changed();
  };
  const all = async (work: Promise<string | null>) => {
    const problem = await work;
    if (problem === null) return; // the user changed their mind
    setTicked([]);
    done(problem);
  };
  const heading = (by: Column, title: string, hint: string, number = false) => (
    <th className={number ? "number" : undefined} aria-sort={sort.by !== by ? undefined : sort.down ? "descending" : "ascending"}>
      <button
        className="plain"
        data-tip={hint}
        onClick={() => {
          const next = { by, down: sort.by === by ? !sort.down : by !== "name" };
          setSort(next);
          remember("sort", next);
        }}
      >
        {title} <span aria-hidden="true">{sort.by !== by ? "" : sort.down ? "↓" : "↑"}</span>
      </button>
    </th>
  );

  return (
    <main className="page">
      <ReaderSetup />
      <div className="row title">
        <h1>{TITLES[place]}</h1>
        {place === "" && !showForm && (
          <button className="main push" data-tip="Make a project from a folder with PDFs" onClick={() => setAdding(true)}>
            New project
          </button>
        )}
      </div>
      {here.length > 0 && <p className="quiet">{ABOUT[place]}{place === "" && here.length > 1 && " Tick several to combine their subjects in one introduction."}</p>}
      {projects.length === 0 && <p>A project is one folder of papers on the same topic. The app reads their introductions so that you can check them.</p>}
      {projects.length === 0 && place === "" && <p>New here? <a className="button" href="#/help/video" data-tip="See the whole app in under five minutes">Watch the video</a> <a className="button" href="#/help/first" data-tip="A complete example, step by step">Your first project</a></p>}
      {showForm && <NewProject cancel={projects.length ? () => setAdding(false) : undefined} />}
      {note && (
        <p className="notice bad" role="alert">
          {note}
        </p>
      )}
      {here.length === 0 && projects.length > 0 && <p className="quiet">{EMPTY[place]}</p>}
      {here.length > 0 && (
        <>
          <div className="row tools">
            {chosen.length > 0 ? (
              <>
                <span>{chosen.length} selected</span>
                {place === "" && chosen.length > 1 && (
                  <button className="main" disabled={chosen.length > 10 || chosen.some((project) => project.counts.ready === 0)} data-tip={chosen.length > 10 ? "At most 10 projects can be combined" : chosen.some((project) => project.counts.ready === 0) ? "One of these projects has no ready papers yet" : "Make one project from these, for introductions that bring their subjects together"} onClick={() => setCombining(chosen)}>
                    Combine
                  </button>
                )}
                {targets(place).map((name) => (
                  <button key={name} data-tip={MOVE_HINTS[name]} onClick={() => all(moveAll(chosen, name))}>
                    {MOVED[name]}
                  </button>
                ))}
                {place === "trash" && (
                  <button className="danger" data-tip="Delete the ticked projects with your reviews, edits and drafts. Your PDFs stay." onClick={() => all(deleteAll(chosen))}>
                    Delete forever
                  </button>
                )}
              </>
            ) : (
              <input className="grow" type="search" placeholder={place ? `Search in the ${place}` : "Search in all projects"} aria-label="Search projects" data-tip="Show only projects with these words in the title or folder" value={search} onChange={(event) => setSearch(event.target.value)} />
            )}
          </div>
          {rows.length === 0 ? (
            <p className="quiet">No project matches your search.</p>
          ) : (
            <table className="projects">
              <thead>
                <tr>
                  <th className="tick">
                    <input type="checkbox" aria-label="Select all projects" data-tip="Tick all projects, to combine or move them" checked={chosen.length === rows.length} ref={(box) => { if (box) box.indeterminate = chosen.length > 0 && chosen.length < rows.length; }} onChange={(event) => setTicked(event.target.checked ? rows.map((project) => project.id) : [])} />
                  </th>
                  {heading("name", "Title", "Sort by title")}
                  {heading("papers", "Papers", "Sort by the number of papers", true)}
                  <th><span data-tip="What is left to do in the project">Status</span></th>
                  {heading("changed", "Last modified", "Sort by the date of the last change")}
                  <th aria-label="Actions" />
                </tr>
              </thead>
              <tbody>
                {rows.map((project) => (
                  <tr
                    key={project.id}
                    className={ticked.includes(project.id) ? "ticked" : undefined}
                    onContextMenu={(event) => {
                      event.preventDefault();
                      setMenu({ project, x: event.clientX, y: event.clientY });
                    }}
                  >
                    <td className="tick">
                      <input type="checkbox" aria-label={`Select ${project.name}`} data-tip="Tick several projects to combine or move them" checked={ticked.includes(project.id)} onChange={(event) => setTicked(event.target.checked ? [...ticked, project.id] : ticked.filter((id) => id !== project.id))} />
                    </td>
                    <td>
                      <a href={`#/project/${project.id}`} data-tip="Open this project">{project.name}</a>
                      <span className="quiet file">{whereFrom(project)}</span>
                    </td>
                    <td className="number">{size(project)}</td>
                    <td>{status(project, job)}</td>
                    <td data-tip={new Date(project.changed * 1000).toLocaleString()}>{when(project.changed)}</td>
                    <td className="number">
                      <ProjectMenu project={project} done={done} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
      {combining.length > 0 && <CombineDialog projects={combining} close={() => setCombining([])} done={(id) => { changed(); window.location.hash = `#/project/${id}/drafts`; }} />}
      {menu && <ProjectMenu key={`${menu.project.id} ${menu.x} ${menu.y}`} project={menu.project} at={menu} close={() => setMenu(null)} done={done} />}
    </main>
  );
}

function status(project: ProjectSummary, job: Job) {
  const { review, failed } = project.counts;
  if (job.active && job.project === project.id) return "Being processed";
  if (size(project) === 0) return "Not started";
  const open = [review && `${review} to review`, failed && `${failed} failed`].filter(Boolean).join(", ");
  return <>{open || (project.unfinished ? "Not finished" : <span className="tag good">All ready</span>)}</>;
}

function when(seconds: number) {
  const date = new Date(seconds * 1000);
  const time = date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
  const day = (back: number) => new Date(Date.now() - back * 86_400_000).toDateString() === date.toDateString();
  return day(0) ? `Today, ${time}` : day(1) ? `Yesterday, ${time}` : date.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

function NewProject({ cancel }: { cancel?: () => void }) {
  const [folder, setFolder] = useState("");
  const [name, setName] = useState("");
  const [note, setNote] = useState("");
  const [choosing, setChoosing] = useState(false);

  const use = (path: string) => {
    setFolder(path);
    if (!name) setName(path.replace(/[\\/]+$/, "").split(/[\\/]/).pop() ?? "");
  };

  const create = async (event: FormEvent) => {
    event.preventDefault();
    try {
      const { id } = await ask<{ id: string }>("projects", "POST", { name, folder });
      window.location.hash = `#/project/${id}`;
    } catch (problem) {
      setNote((problem as Error).message);
    }
  };

  return (
    <>
    {choosing && <FolderPicker title="Choose the folder with your PDFs" start={folder} done={(chosen) => { setChoosing(false); if (chosen) use(chosen); }} />}
    <form className="panel" onSubmit={create}>
      <label>
        Folder with the PDFs
        <span className="row">
          <input className="grow" value={folder} onChange={(event) => setFolder(event.target.value)} placeholder="Choose a folder, or paste its path" data-tip="The folder with your PDF files" aria-describedby="folder-hint" required />
          <button type="button" onClick={() => setChoosing(true)} data-tip="Look for the folder on this computer">
            Choose folder
          </button>
        </span>
      </label>
      <p className="quiet" id="folder-hint">PDFs in subfolders are not used. The app never changes, moves or deletes your PDFs.</p>
      <label>
        Project name
        <input value={name} onChange={(event) => setName(event.target.value)} maxLength={100} required data-tip="The name in your list of projects" aria-describedby="name-hint" />
      </label>
      <p className="quiet" id="name-hint">Any name you like. You can change it later.</p>
      {note && (
        <p className="error" role="alert">
          {note}
        </p>
      )}
      <div className="row">
        <button className="main" data-tip="Make the project and open it">Create project</button>
        {cancel && (
          <button type="button" onClick={cancel} data-tip="Close without making a project">
            Cancel
          </button>
        )}
      </div>
    </form>
    </>
  );
}
