import { useEffect, useRef, useState } from "react";
import { ask, type Category, type Job, type Mode, type PaperRow, type Project, type System, useData } from "./api";
import { recall, remember, useKeptScroll } from "./view";

export const TABS: Record<Category, string> = { review: "To review", ready: "Ready", failed: "Failed", excluded: "Left out" };
const MODES: Record<Mode, string> = { auto: "Automatic", best: "Best accuracy", faster: "Faster" };
const HINTS: Record<Mode, string> = {
  auto: "Uses the accurate reader if this computer has a suitable graphics card, and the faster one if not.",
  best: "Always uses the accurate reader. Slow without a suitable graphics card.",
  faster: "Uses the simpler reader. It makes more mistakes.",
};

interface Props {
  id: string;
  tab?: Category;
  job: Job;
  refreshJob: () => Promise<void>;
}

export function ProjectPage({ id, tab, job, refreshJob }: Props) {
  const { data: project, error, refresh } = useData<Project>(`projects/${id}`);
  const { data: system, refresh: refreshSystem } = useData<System>("system");
  const installing = system?.setup.active;
  useEffect(() => {
    if (!installing) return;
    const timer = setInterval(refreshSystem, 3000);
    return () => clearInterval(timer);
  }, [installing, refreshSystem]);
  const [chosenMode, setMode] = useState(recall<Mode>(`mode:${id}`));
  const [search, setSearch] = useState(recall<string>(`search:${id}`) ?? "");
  useKeptScroll(`scroll:${id}/${tab ?? ""}`, project !== null);
  const [note, setNote] = useState("");
  const mine = job.project === id;
  const active = Boolean(mine && job.active);

  // New results appear while the project is being processed
  const progress = `${mine} ${job.active} ${job.step} ${job.done}`;
  const seen = useRef(progress);
  useEffect(() => {
    if (seen.current !== progress) {
      seen.current = progress;
      void refresh();
    }
  }, [progress, refresh]);

  if (error) return <main className="notice bad">{error}</main>;
  if (!project) return <main />;

  const mode = chosenMode ?? project.mode;
  const send = async (address: string, body?: unknown) => {
    setNote("");
    try {
      await ask(address, "POST", body);
    } catch (problem) {
      setNote((problem as Error).message);
    }
    await refreshJob();
  };

  const { counts, papers } = project;
  const shown = tab ?? (["review", "ready", "failed", "excluded"] as const).find((name) => counts[name]) ?? "review";
  const words = search.toLowerCase().split(/\s+/);
  const rows = papers.filter((paper) => paper.category === shown && words.every((word) => `${paper.title} ${paper.file}`.toLowerCase().includes(word)));
  // Previous and Next go through the papers that are in the list now, also after some have been settled
  const startRound = () => remember(`round:${id}/${shown}`, papers.filter((paper) => paper.category === shown).map((paper) => paper.id));
  const cannotRead = system && (installing || (!system.docling && !system.paddle));

  return (
    <main className="page">
      <h1>{project.name}</h1>
      <p className="quiet path">{project.folder}</p>
      {!project.folder_found && <p className="notice bad">This folder was not found. Was it moved or renamed?</p>}

      <section className="panel">
        {active ? (
          <Progress job={job} stop={() => send("job/stop")} />
        ) : (
          <>
            <div className="row">
              <label className="inline">
                Reading mode
                <select value={mode} onChange={(event) => { setMode(event.target.value as Mode); remember(`mode:${id}`, event.target.value); }}>
                  {(["auto", "best", "faster"] as const).map((name) => (
                    <option key={name} value={name} disabled={name === "best" && system?.paddle === false}>
                      {MODES[name]}
                      {name === "best" && system?.paddle === false ? " (not installed)" : ""}
                    </option>
                  ))}
                </select>
              </label>
              <button className="main" disabled={job.active || !project.folder_found || !system || Boolean(cannotRead)} onClick={() => send(`projects/${id}/run`, { mode })}>
                {project.unfinished ? "Continue" : papers.length ? "Update" : "Start"}
              </button>
              <span>{project.waiting > 0 ? `${project.waiting} ${project.waiting === 1 ? "paper has" : "papers have"} not been read yet.` : project.unfinished ? "All papers have been read, but the references are not finished." : "All papers have been read."}</span>
            </div>
            <p className="quiet">{HINTS[mode]}</p>
            {papers.length > 0 && mode !== project.mode && (
              <p className="notice warn">With another mode, papers that you have not reviewed or edited are read again.</p>
            )}
            {installing && <p className="notice warn">The app is still installing its reading tools. You can start when they are ready.</p>}
            {cannotRead && !installing && <p className="notice bad">The reading tools are not installed. See the Projects page.</p>}
            {mine && job.error && <p className="notice bad">{job.error}</p>}
            {mine && !job.error && job.message && <p>{job.message}.</p>}
          </>
        )}
        {note && (
          <p className="error" role="alert">
            {note}
          </p>
        )}
      </section>

      {papers.length > 0 && (
        <>
          <nav className="tabs">
            {(Object.keys(TABS) as Category[]).map((name) => (
              <a key={name} href={`#/project/${id}/${name}`} aria-current={name === shown ? "page" : undefined}>
                {TABS[name]} <span className="count">{counts[name]}</span>
              </a>
            ))}
            <input className="push" type="search" placeholder="Search titles" aria-label="Search titles" value={search} onChange={(event) => { setSearch(event.target.value); remember(`search:${id}`, event.target.value || undefined); }} />
          </nav>
          {rows.length === 0 ? (
            <p className="quiet">{search ? "No paper matches your search." : shown === "review" ? "Nothing left to review." : "There are no papers here."}</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Paper</th>
                  <th className="number">Words</th>
                  <th className="number">References cited</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((paper) => (
                  <Row key={paper.id} paper={paper} unsaved={recall(`draft:${id}/${paper.id}`) !== undefined} href={`#/project/${id}/${shown}/${paper.id}`} open={startRound} />
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </main>
  );
}

/** Many people name the file after the paper, so there is no need to show both. */
function sameName({ title, file }: PaperRow) {
  const letters = (text: string) => text.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
  return letters(file).includes(letters(title).slice(0, 80));
}

function Row({ paper, href, unsaved, open }: { paper: PaperRow; href: string; unsaved: boolean; open: () => void }) {
  return (
    <tr>
      <td>
        <a href={href} title={paper.file} onClick={open}>{paper.title || paper.file}</a>
        {paper.title && !sameName(paper) && <span className="quiet file">{paper.file}</span>}
        {paper.review === "" && paper.flags.map((flag, i) => <span key={i} className="flag">{flag.message}</span>)}
        {paper.review === "accepted" && <span className="tag good">Checked by you</span>}
        {paper.edited === 1 && <span className="tag">Edited</span>}
        {paper.chosen === 1 && <span className="tag">References chosen by you</span>}
        {unsaved && <span className="tag">Changes not saved yet</span>}
      </td>
      <td className="number">{paper.words}</td>
      <td className="number">
        {paper.cited}
      </td>
    </tr>
  );
}

const STEPS = { reading: "Step 1 of 3: Reading the introductions", linking: "Step 2 of 3: Linking the citations", lookup: "Step 3 of 3: Looking up the references online" };

function Progress({ job, stop }: { job: Job; stop: () => void }) {
  const seconds = job.seconds ?? 0;
  const inText = job.message?.match(/(\d+) of (\d+)/);
  const [done, total] = job.step === "reading" ? [job.done ?? 0, job.total ?? 0] : inText ? [Number(inText[1]), Number(inText[2])] : [0, 0];
  return (
    <>
      <div className="row">
        <strong>{STEPS[job.step ?? "reading"]}</strong>
        <span className="quiet push">
          {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}
        </span>
        <button onClick={stop} disabled={job.stopping}>
          {job.stopping ? "Stopping…" : "Stop"}
        </button>
      </div>
      <progress max={total || undefined} value={total ? done : undefined} aria-label="Progress" />
      <p className="quiet path">
        {job.step === "reading" && total > 0 && `${done} of ${total}. `}
        {job.message}
      </p>
      <p className="quiet">
        {job.stopping
          ? "The papers that are being read now are finished first. Finished papers are kept."
          : job.step === "lookup"
            ? "The first lookup of a large folder can take 20 minutes. You can review the papers meanwhile."
            : "You can review finished papers meanwhile."}
      </p>
    </>
  );
}
