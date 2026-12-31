import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { ask, type Category, type DraftList, type Job, type Mode, type Project, type System, useData } from "./api";
import { Divider } from "./Divider";
import { DraftPage } from "./DraftPage";
import { DraftView } from "./DraftView";
import { Icon, type IconName } from "./Icon";
import { PapersPanel } from "./PapersPanel";
import { ProjectMenu } from "./ProjectMenu";
import { barOf, Overview } from "./ProjectPage";
import { Review } from "./Review";
import { recall, remember, sorted, whereFrom } from "./view";

export type Layout = "both" | "text" | "pdf";
const LAYOUTS: [Layout, string, IconName][] = [["pdf", "Show PDF only", "pdf"], ["both", "Show PDF and text", "both"], ["text", "Show text only", "text"]];

interface Props {
  id: string;
  tab?: Category | "all" | "drafts";
  item?: number; // the ID of the open paper, or of the open draft
  job: Job;
  refreshJob: () => Promise<void>;
  changed: () => void; // the counts, the name or the place of the project have changed
}

/** An open project: a bar at the top, the papers on the left, and the overview or a paper beside them. */
export function Workspace({ id, tab, item, job, refreshJob, changed }: Props) {
  const [paper, draft] = tab === "drafts" ? [undefined, item] : [item, undefined];
  const { data, error, refresh } = useData<Project>(`projects/${id}`);
  const project = useMemo(() => data && { ...data, papers: sorted(data.papers) }, [data]); // the same order everywhere
  const { data: list, refresh: refreshDrafts } = useData<DraftList>(`projects/${id}/drafts`);
  const writing = list?.busy || list?.drafts.some((one) => one.checking || one.helping);
  useEffect(() => {
    if (!writing) return;
    const timer = setInterval(refreshDrafts, 1500);
    return () => clearInterval(timer);
  }, [writing, refreshDrafts]);
  // The newest draft gets its wordings before the user opens it; DraftView does the same for the one that is open
  const newest = draft === undefined && !list?.busy ? list?.drafts.find((one) => one.state === "done" && one.words > 0 && !one.checking && !one.helping)?.id : undefined;
  useEffect(() => {
    if (newest) ask<{ started: boolean }>(`projects/${id}/drafts/${newest}/fill`, "POST").then(({ started }) => { if (started) void refreshDrafts(); }, () => {});
  }, [id, newest, refreshDrafts]);
  const { data: system, refresh: refreshSystem } = useData<System>("system");
  const installing = system?.setup.active;
  useEffect(() => {
    if (!installing) return;
    const timer = setInterval(refreshSystem, 3000);
    return () => clearInterval(timer);
  }, [installing, refreshSystem]);

  const [chosenMode, setMode] = useState(recall<Mode>(`mode:${id}`));
  const [panel, setPanel] = useState(recall<boolean>("panel") ?? window.innerWidth >= 1000);
  const [width, setWidth] = useState(recall<number>("panel:width") ?? 250);
  const [layout, setLayout] = useState(recall<Layout>("layout") ?? "both"); // of the papers
  const [draftLayout, setDraftLayout] = useState<Layout>("text"); // a draft opens as text, and a click on a citation adds the PDF
  useLayoutEffect(() => setDraftLayout("text"), [draft]);
  const [outline, setOutline] = useState<HTMLElement | null>(null);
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

  // A project opens with the paper that was open last
  useEffect(() => {
    if (paper) remember(`paper:${id}`, paper);
    if (!project || tab) return;
    const { papers } = project;
    const first = papers.find((row) => row.id === recall<number>(`paper:${id}`)) ?? papers.find((row) => row.category === "review") ?? papers[0];
    window.location.replace(`#/project/${id}/${first ? `${first.category}/${first.id}` : "all"}`);
  }, [project, id, tab, paper]);

  if (error) return <main className="notice bad">{error}</main>;
  if (!project || !tab) return <main />;

  const mode = chosenMode ?? project.mode;
  const cannotRead = Boolean(system && (installing || (!system.docling && !system.paddle)));
  const send = async (address: string, body?: unknown) => {
    setNote("");
    try {
      await ask(address, "POST", body);
    } catch (problem) {
      setNote((problem as Error).message);
    }
    await refreshJob();
  };
  const why = job.active
    ? mine ? "The papers are being read now." : "Another project is being processed. Wait until it is finished."
    : !project.folder_found ? "The folder with the PDFs was not found."
    : installing ? "The app is still installing its reading tools."
    : cannotRead ? "The reading tools are not installed. See the All projects page."
    : "";
  const papersToRead = project.waiting > 0 ? `\nPapers not read yet: ${project.waiting}` : "";
  const work = {
    hint: why || (project.unfinished ? "Do the rest: papers and references that are not finished" : project.papers.length ? "Read papers that are new in the folder" : "Read the introductions of all papers in the folder") + papersToRead,
    label: project.unfinished ? "Continue" : project.papers.length ? "Update" : "Start",
    disabled: Boolean(job.active) || !project.folder_found || !system || cannotRead,
    start: () => send(`projects/${id}/run`, { mode }),
    stop: () => send("job/stop"),
  };
  const show = (on: boolean) => {
    setPanel(on);
    remember("panel", on);
  };
  const { step, done, total } = barOf(job);
  const row = list?.drafts.find((one) => one.id === draft);

  return (
    <div className="workspace">
      <header className="toolbar">
        <div className="row">
          {!panel && (
            <button className="plain" onClick={() => show(true)} data-tip="Show the list of papers" aria-label="Show the list of papers">
              <Icon name="pane" />
            </button>
          )}
          {paper !== undefined && project.subjects.length === 0 &&
            (active ? (
              <>
                <span className="doing" data-tip={job.message}>
                  <span className="quiet">
                    {job.stopping ? "Stopping…" : step.replace(/:.*/, "")}
                    {total > 0 && `, ${done} of ${total}`}
                  </span>
                  <progress max={total || undefined} value={total ? done : undefined} aria-label="Progress" />
                </span>
                <button onClick={work.stop} disabled={job.stopping} data-tip="Stop reading. Finished papers are kept, and you can continue later.">
                  Stop
                </button>
              </>
            ) : (
              <button className={project.waiting > 0 || project.unfinished ? "main" : undefined} onClick={work.start} disabled={work.disabled} data-tip={work.hint}>
                {work.label}
              </button>
            ))}
        </div>
        <div className="row name">
          <h1 data-tip={`${project.name}\n${whereFrom(project)}`}>{project.name}</h1>
          <ProjectMenu
            project={project}
            done={(problem, gone) => {
              setNote(problem);
              changed();
              if (gone) window.location.hash = "#/";
              else void refresh();
            }}
          />
        </div>
        <div className="row end">
          {item !== undefined && (
            <div className="switch" role="group" aria-label="Layout">
              {LAYOUTS.map(([name, title, icon]) => (
                <button key={name} className="plain" data-tip={title} aria-label={title} aria-pressed={(draft === undefined ? layout : draftLayout) === name} onClick={() => { if (draft !== undefined) return setDraftLayout(name); setLayout(name); remember("layout", name); }}>
                  <Icon name={icon} />
                </button>
              ))}
            </div>
          )}
        </div>
      </header>
      {paper !== undefined && (note || (mine && job.error)) && (
        <p className="notice bad" role="alert">
          {note || job.error}
        </p>
      )}
      <div className="columns" style={{ "--papers": `${width}px` } as React.CSSProperties}>
        {panel && (
          <>
            <PapersPanel project={project} drafts={list} draft={draft} tab={tab} paper={paper} openDraft={() => setDraftLayout("text")} hide={() => show(false)} outline={setOutline} />
            <Divider label="Width of the list of papers" value={width} least={170} most={480} step={20} from={(x, box) => x - box.left} change={(value) => { setWidth(value); remember("panel:width", value); }} />
          </>
        )}
        {paper !== undefined ? (
          <Review project={project} tab={tab === "all" || tab === "drafts" ? "review" : tab} paper={paper} job={job} layout={layout} outline={panel ? outline : null} changed={() => { void refresh(); changed(); }} />
        ) : tab === "drafts" ? (
          draft === undefined ? (
            <DraftPage project={project} list={list} refresh={refreshDrafts} />
          ) : row ? (
            <DraftView key={draft} project={project} row={row} versions={list!.drafts.filter((one) => one.family === row.family).sort((a, b) => a.version - b.version)} busy={list!.busy} layout={draftLayout} setLayout={setDraftLayout} stopping={Boolean(list?.stopping)} refresh={refreshDrafts} />
          ) : (
            <main className="page">{list && <p>This draft was deleted.</p>}</main>
          )
        ) : (
          <Overview project={project} tab={tab} job={job} system={system} mode={mode} setMode={(name) => { setMode(name); remember(`mode:${id}`, name); }} cannotRead={cannotRead} work={work} note={note} />
        )}
      </div>
    </div>
  );
}
