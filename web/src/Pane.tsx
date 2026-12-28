import { useState } from "react";
import { ask, type Category, type Job, LIST_HINTS, LISTS, type Place, type ProjectSummary } from "./api";
import { Icon, type IconName } from "./Icon";
import { barOf } from "./ProjectPage";
import { applyTheme, inWindow, recall, remember, SUBTITLE, type Theme } from "./view";

const PLACES: [Place, string, IconName, string][] = [
  ["", "All projects", "projects", "Open a project or make a new one"],
  ["archive", "Archive", "archive", "Projects that you don't need every day"],
  ["trash", "Trash", "trash", "Projects that you can move back or delete forever"],
];
const THEMES: [Theme, string, IconName][] = [["light", "Light colours", "light"], ["", "Same colours as the computer", "computer"], ["dark", "Dark colours", "dark"]];

interface Props {
  page: string; // the first part of the address
  open?: string; // the project that is shown
  projects: ProjectSummary[];
  job: Job;
  quit: () => void;
}

/** The left side of the app: the places for projects, the lists of the open project, the running work and the settings. */
export function Pane({ page, open, projects, job, quit }: Props) {
  const [, redraw] = useState(0);
  const key = open ? "pane:narrow:project" : "pane:narrow"; // an open project needs the room
  const narrow = recall<boolean>(key) ?? (Boolean(open) || window.innerWidth < 800);
  const theme = recall<Theme>("theme") ?? "";
  const project = projects.find(({ id }) => id === recall<string>("last"));
  const working = job.active ? projects.find(({ id }) => id === job.project) : undefined;
  const { step, done, total } = barOf(job);

  const link = (href: string, title: string, icon: IconName, hint: string, current: boolean, count?: number) => (
    <a key={href} href={href} aria-current={current ? "page" : undefined} data-tip={narrow ? `${title}${count === undefined ? "" : `: ${count}`}\n${hint}` : hint}>
      <Icon name={icon} />
      <span className="words">{title}</span>
      {count !== undefined && <span className="count">{count}</span>}
    </a>
  );

  return (
    <aside className={narrow ? "pane narrow" : "pane"}>
      <div className="head">
        <a className="brand" href="#/" data-tip="Go to all projects">
          <img src="/icon.svg" alt="" width="24" height="24" /> <span className="words">IntroSynth</span>
        </a>
        <button className="plain" data-tip={narrow ? "Show the names" : "Make this pane narrow"} aria-label={narrow ? "Show the names" : "Make this pane narrow"} aria-expanded={!narrow} onClick={() => { remember(key, !narrow); redraw((n) => n + 1); }}>
          <Icon name="pane" />
        </button>
      </div>
      <p className="quiet words">{SUBTITLE}</p>
      <nav aria-label="Projects">
        {PLACES.map(([place, title, icon, hint]) => link(`#/${place}`, title, icon, hint, !open && page === place, projects.filter((one) => one.place === place).length))}
      </nav>
      {project && !open && (
        <nav aria-label="Last project" className="open">
          <a className="name words" href={`#/project/${project.id}`} data-tip={`Open this project\n${project.name}`}>
            {project.name}
          </a>
          {(Object.keys(LISTS) as Category[]).map((name) => link(`#/project/${project.id}/${name}`, LISTS[name], name, LIST_HINTS[name], false, project.counts[name]))}
        </nav>
      )}
      <div className="bottom">
        {working && working.id !== open && (
          <a className="working" href={`#/project/${working.id}/all`} data-tip={`${working.name}\n${step}. Click to see more.`}>
            <span className="words">
              <strong>{working.name}</strong>
              <span className="quiet">{job.stopping ? "Stopping…" : step}</span>
            </span>
            <progress max={total || undefined} value={total ? done : undefined} aria-label={`Progress of ${working.name}`} />
          </a>
        )}
        {link("#/settings", "Settings", "settings", "Computer use, cost limit, OpenRouter key and reading tools", page === "settings")}
        {!inWindow && (
          <button className="plain" onClick={quit} data-tip="Close the app. Finished work is kept.">
            <Icon name="quit" />
            <span className="words">Quit</span>
          </button>
        )}
        <div className="foot">
          <a className="help-link" href="#/help" data-tip="Open the guide (F1)" aria-label="Help" aria-current={page === "help" ? "page" : undefined}>
            <Icon name="help" />
          </a>
          <div className="themes words" role="group" aria-label="Colours">
            {THEMES.map(([name, title, icon]) => (
              <button
                key={name}
                className="plain"
                data-tip={title}
                aria-label={title}
                aria-pressed={theme === name}
                onClick={() => {
                  remember("theme", name || undefined);
                  applyTheme(name);
                  void ask("theme", "POST", { theme: name }).catch(() => {});
                  redraw((n) => n + 1);
                }}
              >
                <Icon name={icon} />
              </button>
            ))}
          </div>
        </div>
      </div>
    </aside>
  );
}
