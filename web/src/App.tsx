import { useCallback, useEffect, useState } from "react";
import { ask, type Category, type Job } from "./api";
import { Home } from "./Home";
import { ProjectPage } from "./ProjectPage";
import { Review } from "./Review";
import { SettingsPage } from "./SettingsPage";
import { remember } from "./view";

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
  const [page, project, tab, paper] = useRoute();
  const [job, setJob] = useState<Job>({});
  const [lost, setLost] = useState("");

  const refreshJob = useCallback(async () => {
    try {
      setJob(await ask<Job>("job"));
      setLost("");
    } catch (problem) {
      setLost((problem as Error).message);
    }
  }, []);

  useEffect(() => {
    void refreshJob();
    const timer = setInterval(refreshJob, 1000);
    return () => clearInterval(timer);
  }, [refreshJob]);

  let content = <Home job={job} />;
  if (page === "settings") {
    content = <SettingsPage />;
  } else if (page === "project" && project && paper) {
    content = <Review key={project} project={project} tab={tab as Category} paper={Number(paper)} job={job} />;
  } else if (page === "project" && project) {
    content = <ProjectPage key={project} id={project} tab={tab as Category | undefined} job={job} refreshJob={refreshJob} />;
  }

  return (
    <>
      <header className="top">
        <a className="brand" href="#/">
          <img src="/icon.svg" alt="" width="24" height="24" /> Assimilator
        </a>
        {job.active && job.project !== project && <a href={`#/project/${job.project}`}>A project is being processed</a>}
        <a className="push" href="#/settings">
          Settings
        </a>
      </header>
      {lost && (
        <p className="notice bad" role="alert">
          {lost}
        </p>
      )}
      {content}
    </>
  );
}
