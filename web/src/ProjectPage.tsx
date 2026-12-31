import { useRef } from "react";
import { type Category, type Job, LIST_HINTS, LISTS, type Mode, type PaperRow, type Project, type System } from "./api";
import { recall, startRound, useKeptScroll, whereFrom } from "./view";

const MODES: Record<Mode, string> = { auto: "Automatic", best: "Best accuracy", faster: "Faster" };
const HINTS: Record<Mode, string> = {
  auto: "Uses the accurate reader if this computer has a suitable graphics card, and the faster one if not.",
  best: "Always uses the accurate reader. Slow without a suitable graphics card.",
  faster: "Uses the simpler reader. It makes more mistakes.",
};

interface Props {
  project: Project;
  tab: Category | "all";
  job: Job;
  system: System | null;
  mode: Mode;
  setMode: (mode: Mode) => void;
  cannotRead: boolean;
  work: { label: string; hint: string; disabled: boolean; start: () => void; stop: () => void };
  note: string;
}

/** Reads the papers and shows them in a table, all of them or one list. */
export function Overview({ project, tab, job, system, mode, setMode, cannotRead, work, note }: Props) {
  const box = useRef<HTMLElement>(null);
  const { id, papers, counts } = project;
  useKeptScroll(`scroll:${id}/${tab}`, true, box);
  const mine = job.project === id;
  const installing = system?.setup.active;
  const rows = papers.filter((paper) => tab === "all" || paper.category === tab);

  return (
    <main className="page" ref={box}>
      <p className="quiet path">{whereFrom(project)}</p>
      {project.place && <p className="notice warn">This project is in the {project.place}. You can move it back with the ⋯ button.</p>}
      {!project.folder_found && <p className="notice bad">This folder was not found. Was it moved or renamed?</p>}

      {project.subjects.length > 0 ? (
        <section className="panel">
          <p>This project holds copies of papers from {project.subjects.length} subjects. Press <strong>New drafts</strong> to write introductions that bring them together.</p>
          <p className="quiet">Later changes in the other projects do not come here. To take them in, combine the projects again.</p>
        </section>
      ) : (
      <section className="panel">
        {mine && job.active ? (
          <Progress job={job} stop={work.stop} />
        ) : (
          <>
            <div className="row">
              <label className="inline">
                Reading mode
                <select value={mode} data-tip="Decides which tool reads the papers" aria-describedby="mode-hint" onChange={(event) => setMode(event.target.value as Mode)}>
                  {(["auto", "best", "faster"] as const).map((name) => (
                    <option key={name} value={name} disabled={name === "best" && system?.paddle === false}>
                      {MODES[name]}
                      {name === "best" && system?.paddle === false ? " (not installed)" : ""}
                    </option>
                  ))}
                </select>
              </label>
              <button className="main" disabled={work.disabled} onClick={work.start} data-tip={work.hint}>
                {work.label}
              </button>
              <span>{project.waiting > 0 ? `${project.waiting} ${project.waiting === 1 ? "paper has" : "papers have"} not been read yet.` : project.unfinished ? "All papers have been read, but the references are not finished." : "All papers have been read."}</span>
            </div>
            <p className="quiet" id="mode-hint">{HINTS[mode]}</p>
            {papers.length > 0 && mode !== project.mode && (
              <p className="notice warn">With another mode, papers that you have not reviewed or edited are read again.</p>
            )}
            {installing && <p className="notice warn">The app is still installing its reading tools. You can start when they are ready.</p>}
            {cannotRead && !installing && <p className="notice bad">The reading tools are not installed. See the All projects page.</p>}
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
      )}

      {papers.length > 0 && (
        <>
          <nav className="tabs" aria-label="Lists">
            {(["all", ...Object.keys(LISTS)] as (Category | "all")[]).map((name) => (
              <a key={name} href={`#/project/${id}/${name}`} aria-current={name === tab ? "page" : undefined} data-tip={name === "all" ? "Every paper of this project" : LIST_HINTS[name]}>
                {name === "all" ? "All papers" : LISTS[name]} <span className="count">{name === "all" ? papers.length : counts[name]}</span>
              </a>
            ))}
          </nav>
          {rows.length > 0 && <p className="quiet">{tab === "all" ? "Click a paper to compare its introduction with the PDF." : LIST_HINTS[tab]}</p>}
          {rows.length === 0 ? (
            <p className="quiet">{tab === "review" ? "Nothing left to review." : "No papers here."}</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Paper</th>
                  {tab === "all" && <th>List</th>}
                  <th className="number"><span data-tip="Length of the introduction">Words</span></th>
                  <th className="number"><span data-tip="Different works that the introduction cites">References cited</span></th>
                </tr>
              </thead>
              <tbody>
                {rows.map((paper) => (
                  <Row key={paper.id} paper={paper} list={tab === "all"} combined={project.subjects.length > 0} unsaved={recall(`draft:${id}/${paper.id}`) !== undefined} href={`#/project/${id}/${paper.category}/${paper.id}`} open={() => startRound(id, paper.category, papers)} />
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

function Row({ paper, list, combined, href, unsaved, open }: { paper: PaperRow; list: boolean; combined: boolean; href: string; unsaved: boolean; open: () => void }) {
  return (
    <tr>
      <td>
        <a href={href} data-tip={`Open this paper\n${paper.file}`} onClick={open}>{paper.title || paper.file}</a>
        {combined ? <span className="quiet file">{paper.file.split("/")[0]}</span> : paper.title && !sameName(paper) && <span className="quiet file">{paper.file}</span>}
        {paper.review === "" && paper.flags.map((flag, i) => <span key={i} className="flag">{flag.message}</span>)}
        {paper.review === "accepted" && <span className="tag good" data-tip="You pressed “Looks right” for this paper">Checked by you</span>}
        {paper.edited === 1 && <span className="tag" data-tip="You changed the text of this introduction">Edited</span>}
        {paper.chosen === 1 && <span className="tag" data-tip="You decided which references a citation means">References chosen by you</span>}
        {unsaved && <span className="tag" data-tip="Open the paper and press “Save changes”">Changes not saved yet</span>}
      </td>
      {list && <td className="nowrap">{LISTS[paper.category]}</td>}
      <td className="number">{paper.words}</td>
      <td className="number">
        {paper.cited}
      </td>
    </tr>
  );
}

const STEPS = { reading: "Step 1 of 3: Reading the introductions", linking: "Step 2 of 3: Linking the citations", lookup: "Step 3 of 3: Looking up the references online" };

/** How far the running work is. A total of 0 means that this is not known. */
export function barOf(job: Job) {
  const inText = job.message?.match(/(\d+) of (\d+)/);
  const [done, total] = job.step === "reading" ? [job.done ?? 0, job.total ?? 0] : inText ? [Number(inText[1]), Number(inText[2])] : [0, 0];
  return { step: STEPS[job.step ?? "reading"], done, total };
}

function Progress({ job, stop }: { job: Job; stop: () => void }) {
  const seconds = job.seconds ?? 0;
  const { step, done, total } = barOf(job);
  return (
    <>
      <div className="row">
        <strong>{step}</strong>
        <span className="quiet push" data-tip="Time since the start, in minutes and seconds">
          {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}
        </span>
        <button onClick={stop} disabled={job.stopping} data-tip="Stop reading. Finished papers are kept, and you can continue later.">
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
