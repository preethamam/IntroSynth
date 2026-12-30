import { useEffect, useState } from "react";
import { ask, type System, useData } from "./api";
import { Setting } from "./Setting";
import { sure } from "./sure";

/** Shows how the installation of the reading tools is going. The app starts it by itself. */
export function ReaderSetup({ repair = false }: { repair?: boolean }) {
  const { data: system, refresh } = useData<System>("system");
  const [problem, setProblem] = useState("");
  const active = system?.setup.active;
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(refresh, 2000);
    return () => clearInterval(timer);
  }, [active, refresh]);
  if (!system) return null;

  const send = async (address: string) => {
    setProblem("");
    try {
      await ask(address, "POST");
    } catch (error) {
      setProblem((error as Error).message);
    }
    await refresh();
  };
  const { error, stopped, seconds, gigabytes, parts } = system.setup;
  const failed = parts.some((part) => part.state === "failed");
  if (!active && !error && !failed && (system.docling || system.paddle)) {
    return repair ? (
      <Setting label={<>{([["PaddleOCR-VL", system.paddle], ["Docling", system.docling]] as const).map(([name, there]) => <span key={name} className="tool">{name} <span className={there ? "tag good" : "tag"}>{there ? "Ready" : "Not installed"}</span></span>)}</>} hint="They read your PDFs. PaddleOCR-VL is more accurate, Docling is faster. Repair only if papers can't be read." error={problem}>
        <button type="button" data-tip="Download and install the reading tools again" onClick={async () => { if (await sure("Download and install the reading tools again? This takes several minutes. Your projects stay as they are.", "Repair")) await send("reader?again=true"); }}>Repair</button>
      </Setting>
    ) : null;
  }
  return (
    <section className="panel">
      <h2>{active ? "Getting ready" : stopped ? "The installation was stopped" : "The installation is not complete"}</h2>
      <p>
        {active
          ? "The app is installing its reading tools. This happens only once and takes about 15 minutes, or longer with a slow internet connection. You don't need to do anything, and you can already make a project."
          : "The app needs its reading tools to read papers. Check your internet connection, then try again. It continues where it stopped."}
      </p>
      <ul>
        {parts.map((part) => (
          <li key={part.name}>
            {part.title}: {part.message}
            {part.error && <span className="error">{part.error}</span>}
          </li>
        ))}
      </ul>
      <div className="row">
        {active ? (
          <>
            <span role="status">
              {Math.floor(seconds / 60)} min {seconds % 60} s, {gigabytes.toFixed(1)} GB so far
            </span>
            <button onClick={() => send("reader/stop")} data-tip="Stop the installation. It can continue later where it stopped.">Stop</button>
          </>
        ) : (
          <button className="main" onClick={() => send("reader")} data-tip="Continue the installation where it stopped">
            Try again
          </button>
        )}
      </div>
      {(error || problem) && (
        <p className="error" role="alert">
          {problem || error}
        </p>
      )}
    </section>
  );
}
