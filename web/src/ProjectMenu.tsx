import { type FormEvent, useState } from "react";
import { ask, type Place, type ProjectSummary } from "./api";
import { Icon } from "./Icon";
import { sure } from "./sure";
import { forgetProject } from "./view";

export const MOVED: Record<Place, string> = { "": "Move back to projects", archive: "Archive", trash: "Move to trash" };

const HINTS: Record<Place, string> = { "": "Show the project under “All projects” again", archive: "Put the project away. You can move it back.", trash: "You can move it back until you delete it forever" };

/** The places where a project can go from here */
export function targets(place: Place): Place[] {
  return place === "" ? ["archive", "trash"] : place === "archive" ? ["", "trash"] : [""];
}

/** Change several projects. Gives the first problem, or "" if all went well. */
export async function moveAll(projects: ProjectSummary[], place: Place) {
  return each(projects, (project) => ask(`projects/${project.id}`, "PATCH", { place }));
}

export async function deleteAll(projects: ProjectSummary[]) {
  const names = projects.length === 1 ? `“${projects[0].name}”` : `${projects.length} projects`;
  if (!(await sure(`Delete ${names} forever? Your reviews, edits and drafts in it will be lost. Your PDF files stay.`, "Delete forever"))) return null;
  return each(projects, async (project) => {
    await ask(`projects/${project.id}`, "DELETE");
    forgetProject(project.id);
  });
}

async function each(projects: ProjectSummary[], work: (project: ProjectSummary) => Promise<unknown>) {
  let problem = "";
  for (const project of projects) {
    await work(project).catch((error: Error) => (problem ||= `${project.name}: ${error.message}`));
  }
  return problem;
}

interface Props {
  project: ProjectSummary;
  at?: { x: number; y: number }; // opened with the right mouse button
  close?: () => void;
  done: (problem: string, gone: boolean) => void; // gone: the project is in another place now
}

/** The ⋯ button with the actions for one project. With "at", only the open menu. */
export function ProjectMenu({ project, at, close, done }: Props) {
  const [place, setPlace] = useState(at);
  const [renaming, setRenaming] = useState(false);
  const shut = () => {
    setPlace(undefined);
    if (!renaming) close?.();
  };
  const run = async (work: () => Promise<string | null>, gone: boolean) => {
    setPlace(undefined);
    const problem = await work();
    if (problem !== null) done(problem, gone && !problem);
    close?.();
  };
  const one = (address: string) => () => ask(address, "POST").then(() => "", (error: Error) => error.message);

  return (
    <>
      {!at && (
        <button
          className="plain more"
          aria-label={`Actions for ${project.name}`}
          data-tip={project.subjects.length ? "Rename, archive or move to trash" : "Rename, open the folder, archive or move to trash"}
          aria-haspopup="menu"
          onClick={(event) => {
            const button = event.currentTarget.getBoundingClientRect();
            setPlace({ x: button.right - 200, y: button.bottom + 4 });
          }}
        >
          <Icon name="more" />
        </button>
      )}
      {place && (
        <div
          className="menu"
          popover="auto"
          role="menu"
          ref={(menu) => {
            if (!menu || menu.matches(":popover-open")) return;
            menu.showPopover();
            menu.style.left = `${Math.max(8, Math.min(place.x, window.innerWidth - menu.offsetWidth - 8))}px`;
            menu.style.top = `${Math.max(8, Math.min(place.y, window.innerHeight - menu.offsetHeight - 8))}px`;
            menu.querySelector("button")?.focus();
          }}
          onToggle={(event) => event.newState === "closed" && shut()}
          onKeyDown={(event) => {
            const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
            if (!step) return;
            event.preventDefault();
            const items = [...event.currentTarget.querySelectorAll("button")];
            items[(items.indexOf(document.activeElement as HTMLButtonElement) + step + items.length) % items.length].focus();
          }}
        >
          <button role="menuitem" data-tip="Change the name in the app. The folder keeps its name." onClick={() => { setRenaming(true); setPlace(undefined); }}>
            Rename
          </button>
          {project.subjects.length === 0 && <button role="menuitem" data-tip={project.folder} onClick={() => run(one(`projects/${project.id}/open-folder`), false)}>
            Open the folder with the PDFs
          </button>}
          <hr />
          {targets(project.place).map((name) => (
            <button key={name} role="menuitem" data-tip={HINTS[name]} onClick={() => run(() => moveAll([project], name), true)}>
              {MOVED[name]}
            </button>
          ))}
          {project.place === "trash" && (
            <button role="menuitem" className="danger" data-tip="Delete the project with your reviews, edits and drafts. Your PDFs stay." onClick={() => run(() => deleteAll([project]), true)}>
              Delete forever
            </button>
          )}
        </div>
      )}
      {renaming && (
        <Rename
          project={project}
          close={(problem) => {
            setRenaming(false);
            if (problem !== null) done(problem, false);
            close?.();
          }}
        />
      )}
    </>
  );
}

function Rename({ project, close }: { project: ProjectSummary; close: (problem: string | null) => void }) {
  const [name, setName] = useState(project.name);
  const save = async (event: FormEvent) => {
    event.preventDefault();
    close(await ask(`projects/${project.id}`, "PATCH", { name }).then(() => "", (error: Error) => error.message));
  };
  return (
    <dialog ref={(box) => { if (box && !box.open) box.showModal(); }} onCancel={() => close(null)}>
      <form onSubmit={save}>
        <label>
          Project name
          <input autoFocus data-tip="The name in your list of projects" aria-describedby="rename-hint" value={name} onFocus={(event) => event.target.select()} onChange={(event) => setName(event.target.value)} maxLength={100} required pattern=".*\S.*" />
        </label>
        <p className="quiet" id="rename-hint">Only the name in the app changes. The folder with the PDFs keeps its name.</p>
        <div className="row">
          <button className="main" data-tip="Save the new name">Rename</button>
          <button type="button" onClick={() => close(null)} data-tip="Keep the old name">
            Cancel
          </button>
        </div>
      </form>
    </dialog>
  );
}
