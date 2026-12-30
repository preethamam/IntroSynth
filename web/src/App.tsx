import { useCallback, useEffect, useState } from "react";
import { ask, type Category, type Job, type Place, type ProjectSummary, useData } from "./api";
import { HelpPage } from "./HelpPage";
import { Home } from "./Home";
import { Pane } from "./Pane";
import { SettingsPage } from "./SettingsPage";
import { StatusBar } from "./StatusBar";
import { sure } from "./sure";
import { UpdateNote } from "./Update";
import { remember } from "./view";
import { Workspace } from "./Workspace";

/** The address after #, such as #/project/cracks/review/12 */
function useRoute() {
  const read = () => window.location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const change = () => {
      remember("address", window.location.hash);
      setRoute(read());
    };
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  return route;
}

export function App() {
  const [page, project, tab, item] = useRoute();
  const [job, setJob] = useState<Job>({});
  const [lost, setLost] = useState("");

  const [closed, setClosed] = useState(false);
  const quit = async () => {
    if (job.active && !(await sure("Papers are being processed. Finished papers are kept, and you can continue later. Quit anyway?", "Quit"))) return;
    try {
      await ask("quit", "POST");
    } catch {
      // it was closed already
    }
    setClosed(true);
  };

  const refreshJob = useCallback(async () => {
    try {
      setJob(await ask<Job>("job"));
      setLost("");
    } catch (problem) {
      setLost((problem as Error).message);
    }
  }, []);

  useEffect(() => {
    if (closed) return;
    void refreshJob();
    const timer = setInterval(refreshJob, 1000);
    return () => clearInterval(timer);
  }, [refreshJob, closed]);

  // The names and counts for the left pane and the table
  const { data: projects, refresh: refreshProjects } = useData<ProjectSummary[]>("projects");
  const changed = useCallback(() => void refreshProjects(), [refreshProjects]);
  useEffect(changed, [changed, page, project, job.active, job.step, job.done]);
  useEffect(() => {
    if (page === "project" && project) remember("last", project);
  }, [page, project]);
  useEffect(() => {
    const pressed = (event: KeyboardEvent) => {
      if (event.key !== "F1") return;
      event.preventDefault();
      window.location.hash = "#/help";
    };
    window.addEventListener("keydown", pressed);
    return () => window.removeEventListener("keydown", pressed);
  }, []);

  if (closed) return <main className="page"><h1>The app is closed</h1><p>You can close this tab. Start the app again to continue where you stopped.</p></main>;

  let content = <Home key={page} place={(["archive", "trash"].includes(page) ? page : "") as Place} projects={projects} job={job} changed={changed} />;
  if (page === "help") {
    content = <HelpPage topic={project} />;
  } else if (page === "settings") {
    content = <SettingsPage />;
  } else if (page === "project" && project) {
    content = <Workspace key={project} id={project} tab={tab as Category | "all" | "drafts" | undefined} item={item ? Number(item) : undefined} job={job} refreshJob={refreshJob} changed={changed} />;
  }

  return (
    <>
      <Pane page={page} open={page === "project" ? project : undefined} projects={projects ?? []} job={job} quit={quit} />
      <div className="content">
      {lost && (
        <p className="notice bad" role="alert">
          {lost}
        </p>
      )}
      {page !== "settings" && <UpdateNote />}
      {content}
      <StatusBar project={page === "project" ? projects?.find(({ id }) => id === project) : undefined} projects={projects ?? []} job={job} />
      </div>
    </>
  );
}
