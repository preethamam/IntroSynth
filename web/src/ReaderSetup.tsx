import { useEffect, useState } from "react";
import { ask, type System, useData } from "./api";

/** Offers to download the reading tool while there is none on this computer. */
export function ReaderSetup() {
  const { data: system, refresh } = useData<System>("system");
  const [problem, setProblem] = useState("");
  const active = system?.setup.active;
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(refresh, 2000);
    return () => clearInterval(timer);
  }, [active, refresh]);
  if (!system || ((system.docling || system.paddle) && !active)) return null;

  const send = async (address: string) => {
    setProblem("");
    try {
      await ask(address, "POST");
    } catch (error) {
      setProblem((error as Error).message);
    }
    await refresh();
  };
  const { message, error, seconds } = system.setup;
  return (
    <section className="panel">
      <h2>Install the reading tool</h2>
      <p>
        The app needs the free program Docling to read papers. This happens only once, and takes {system.gpus.length ? "several GB of disk space, because your graphics card needs extra files" : "a few GB of disk space"}. Your papers stay on this computer.
      </p>
      {active ? (
        <div className="row">
          <span role="status">
            {message} ({Math.floor(seconds / 60)} min {seconds % 60} s)
          </span>
          <button onClick={() => send("reader/stop")}>Stop</button>
        </div>
      ) : (
        <div className="row">
          <button className="main" onClick={() => send("reader")}>
            {error || message === "Stopped" ? "Try again" : "Install"}
          </button>
        </div>
      )}
      {(error || problem) && (
        <p className="error" role="alert">
          {problem || error}
        </p>
      )}
    </section>
  );
}
