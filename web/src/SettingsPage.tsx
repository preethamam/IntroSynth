import { type FormEvent, useEffect, useState } from "react";
import { ask, type Preferences, type System, useData } from "./api";
import { KeySettings } from "./KeySettings";
import { ReaderSetup } from "./ReaderSetup";

export function SettingsPage() {
  const { data: system, setData, error } = useData<System>("system");
  const [form, setForm] = useState<Preferences | null>(null);
  const [note, setNote] = useState("");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (system) setForm(system.preferences);
  }, [system]);
  if (error) return <main className="notice bad">{error}</main>;
  if (!system || !form) return <main />;

  const change = (part: Partial<Preferences>) => {
    setForm({ ...form, ...part });
    setNote("");
  };
  const chosen = form.gpus === "" || form.gpus === "none" ? [] : form.gpus.split(",").map(Number);
  const toggle = (number: number) => {
    const now = form.gpus === "" ? system.gpus.map((gpu) => gpu.number) : chosen;
    const next = now.includes(number) ? now.filter((other) => other !== number) : [...now, number].sort((a, b) => a - b);
    change({ gpus: next.length === 0 ? "none" : next.length === system.gpus.length ? "" : next.join(",") });
  };
  const save = async (event: FormEvent) => {
    event.preventDefault();
    try {
      setData(await ask<System>("preferences", "PUT", form));
      setFailed(false);
      setNote("Saved. This applies from the next run.");
    } catch (problem) {
      setFailed(true);
      setNote((problem as Error).message);
    }
  };

  return (
    <main className="page">
      <h1>Settings</h1>
      <form className="panel" onSubmit={save}>
        <label>
          Email for Crossref (optional)
          <input type="email" value={form.contact_email} onChange={(event) => change({ contact_email: event.target.value })} placeholder="you@example.org" />
        </label>
        <p className="quiet">
          Crossref is the free service that supplies the reference details. It answers faster if it knows whom to contact about problems. If you enter an address, it is sent to Crossref with every
          lookup, and to no one else.
        </p>
        <label>
          Processor use: {form.cpu_percent}%
          <input type="range" min={10} max={100} step={10} value={form.cpu_percent} onChange={(event) => change({ cpu_percent: Number(event.target.value) })} />
        </label>
        <fieldset>
          <legend>Graphics cards</legend>
          {system.gpus.length === 0 && <p className="quiet">No NVIDIA graphics card was found, so the processor does the work.</p>}
          {system.gpus.map((gpu) => (
            <label key={gpu.number} className="check">
              <input type="checkbox" checked={form.gpus === "" || chosen.includes(gpu.number)} onChange={() => toggle(gpu.number)} />
              {gpu.name} (number {gpu.number})
              {(form.gpus === "" || chosen.includes(gpu.number)) && !system.usable_gpus.includes(gpu.number) && system.preferences.gpus === form.gpus && (
                <span className="flag">Not enough free memory now</span>
              )}
            </label>
          ))}
        </fieldset>
        <label>
          Highest cost of one run of drafts, in dollars
          <input type="number" min={0.1} max={100} step={0.1} value={Number.isNaN(form.draft_limit) ? "" : form.draft_limit} onChange={(event) => change({ draft_limit: event.target.valueAsNumber })} required />
        </label>
        <div className="row">
          <button className="main">Save</button>
          {note && <span className={failed ? "error" : ""} role="status">{note}</span>}
        </div>
      </form>
      <h2>Online models</h2>
      <KeySettings />
      <h2>Reading tools</h2>
      <ReaderSetup repair />
      <ul>
        <li>PaddleOCR-VL (more accurate): {system.paddle ? "ready" : "not installed"}</li>
        <li>Docling (faster): {system.docling ? "ready" : "not installed"}</li>
      </ul>
    </main>
  );
}
