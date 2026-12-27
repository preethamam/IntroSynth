import { type FormEvent, useState } from "react";
import { ask, type Job, type ProjectSummary, useData } from "./api";
import { ReaderSetup } from "./ReaderSetup";
import { useKeptScroll } from "./view";

export function Home({ job }: { job: Job }) {
  const { data: projects, error } = useData<ProjectSummary[]>("projects");
  useKeptScroll("scroll:home", projects !== null);
  const [adding, setAdding] = useState(false);
  if (error) return <main className="notice bad">{error}</main>;
  if (!projects) return <main />;
  const showForm = adding || projects.length === 0;
  return (
    <main className="page">
      <ReaderSetup />
      <div className="row">
        <h1>Projects</h1>
        {!showForm && (
          <button className="main push" onClick={() => setAdding(true)}>
            New project
          </button>
        )}
      </div>
      {projects.length === 0 && <p>A project is one folder of papers on the same topic. The app reads their introductions so that you can check them.</p>}
      {showForm && <NewProject cancel={projects.length ? () => setAdding(false) : undefined} />}
      <ul className="cards">
        {projects.map((project) => {
          const { review, ready, failed } = project.counts;
          return (
            <li key={project.id}>
              <a href={`#/project/${project.id}`}>
                <strong>{project.name}</strong>
                <span className="quiet path">{project.folder}</span>
                <span>
                  {job.active && job.project === project.id ? "Being processed" : ready + review + failed === 0 ? "Not started" : `${ready} ready, ${review} to review, ${failed} failed`}
                </span>
              </a>
            </li>
          );
        })}
      </ul>
    </main>
  );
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

  const choose = async () => {
    setChoosing(true);
    setNote("");
    try {
      const answer = await ask<{ available: boolean; folder: string }>("choose-folder", "POST");
      if (!answer.available) setNote("The folder window can't be shown on this computer. Type or paste the path instead.");
      else if (answer.folder) use(answer.folder);
    } catch (problem) {
      setNote((problem as Error).message);
    }
    setChoosing(false);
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
    <form className="panel" onSubmit={create}>
      <label>
        Folder with the PDFs
        <span className="row">
          <input className="grow" value={folder} onChange={(event) => setFolder(event.target.value)} placeholder="Choose a folder, or paste its path" required />
          <button type="button" onClick={choose} disabled={choosing}>
            {choosing ? "Choosing…" : "Choose folder"}
          </button>
        </span>
      </label>
      <label>
        Project name
        <input value={name} onChange={(event) => setName(event.target.value)} maxLength={100} required />
      </label>
      {note && (
        <p className="error" role="alert">
          {note}
        </p>
      )}
      <div className="row">
        <button className="main">Create project</button>
        {cancel && (
          <button type="button" onClick={cancel}>
            Cancel
          </button>
        )}
      </div>
    </form>
  );
}
