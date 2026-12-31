import { type FormEvent, useEffect, useState } from "react";
import { ask, type DraftList, type DraftRow, type ProjectSummary } from "./api";

/** The newest finished version of each draft, the newest draft first. */
const finished = ({ drafts }: DraftList) => {
  const good = drafts.filter((one) => one.state === "done" && one.words > 0);
  return good.filter((one) => !good.some((other) => other.family === one.family && other.version > one.version));
};

/** Makes one project from several, for introductions that bring their subjects together. */
export function CombineDialog({ projects, close, done }: { projects: ProjectSummary[]; close: () => void; done: (id: string) => void }) {
  const [name, setName] = useState(projects.map((project) => project.name).join(" + ").slice(0, 100));
  const [drafts, setDrafts] = useState<Record<string, DraftRow[]> | null>(null);
  const [chosen, setChosen] = useState<Record<string, number | null>>({}); // the draft whose papers are used; null: all that are ready
  const [working, setWorking] = useState(false);
  const [note, setNote] = useState("");

  useEffect(() => {
    Promise.all(projects.map(async ({ id }) => [id, finished(await ask<DraftList>(`projects/${id}/drafts`))] as const)).then(
      (found) => {
        setDrafts(Object.fromEntries(found));
        setChosen(Object.fromEntries(found.map(([id, rows]) => [id, rows[0]?.id ?? null])));
      },
      (problem: Error) => setNote(problem.message),
    );
  }, []); // the projects don't change while the box is open

  const combine = async (event: FormEvent) => {
    event.preventDefault();
    setWorking(true);
    setNote("");
    try {
      const { id } = await ask<{ id: string }>("combine", "POST", { name, parts: projects.map((project) => ({ project: project.id, draft: chosen[project.id] ?? null })) });
      done(id);
    } catch (problem) {
      setNote((problem as Error).message);
      setWorking(false);
    }
  };

  return (
    <dialog className="combine" aria-label="Combine projects" ref={(box) => { if (box && !box.open) box.showModal(); }} onCancel={(event) => { event.preventDefault(); if (!working) close(); }}>
      <form onSubmit={combine}>
        <h2 className="first">Combine projects</h2>
        <p className="quiet">You get a new project with the papers of these subjects. There, a model can write introductions that bring them together. The projects here stay as they are.</p>
        {projects.map((project) => (
          <label key={project.id}>
            {project.name}
            <select value={chosen[project.id] ?? ""} disabled={working || !drafts} data-tip="Which papers of this project to take along" aria-describedby="combine-hint" onChange={(event) => setChosen({ ...chosen, [project.id]: event.target.value ? Number(event.target.value) : null })}>
              {drafts?.[project.id].map((one) => <option key={one.id} value={one.id}>The papers behind Draft {one.family}{one.version > 1 ? `, version ${one.version}` : ""} ({one.model_name.replace(/^.*?: /, "")})</option>)}
              <option value="">All ready papers ({project.counts.ready})</option>
            </select>
          </label>
        ))}
        <p className="quiet" id="combine-hint">The papers behind a draft are those that support its citations. The new text is written from the papers, not from the draft. Fewer papers cost less, and a small model on this computer can read them.</p>
        <label>
          Name of the new project
          <input value={name} disabled={working} maxLength={100} required pattern=".*\S.*" data-tip="The name in your list of projects. You can change it later." onChange={(event) => setName(event.target.value)} />
        </label>
        {note && <p className="error" role="alert">{note}</p>}
        <div className="row">
          <button className="main" disabled={working || !drafts} data-tip="Free, and done on this computer in a few seconds">{working ? "Combining…" : "Combine"}</button>
          <button type="button" disabled={working} data-tip="Close without a new project" onClick={close}>Cancel</button>
        </div>
      </form>
    </dialog>
  );
}
