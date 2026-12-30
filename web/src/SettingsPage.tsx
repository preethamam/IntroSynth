import { type FormEvent, useEffect, useState } from "react";
import { ask, type Preferences, type System, useData } from "./api";
import { DENSITIES } from "./FewerDialog";
import { KeySettings } from "./KeySettings";
import { LocalModels, useLocalModels } from "./LocalModels";
import { ReaderSetup } from "./ReaderSetup";
import { UpdateNote } from "./Update";

export function SettingsPage() {
  const { data: system, setData, error } = useData<System>("system");
  const here = useLocalModels();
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
      <p className="quiet">These settings apply to all projects.</p>
      <form className="panel" onSubmit={save}>
        <label>
          Email for Crossref (optional)
          <input type="email" value={form.contact_email} onChange={(event) => change({ contact_email: event.target.value })} placeholder="you@example.org" data-tip="Your email address, only for Crossref" aria-describedby="email-hint" />
        </label>
        <p className="quiet" id="email-hint">
          Crossref is the free service that supplies the reference details. It answers faster if it knows whom to contact about problems. If you enter an address, it is sent to Crossref with every
          lookup, and to no one else.
        </p>
        <label>
          Processor use: {form.cpu_percent}%
          <input type="range" min={10} max={100} step={10} value={form.cpu_percent} data-tip="Drag to choose how much of the processor the app may use" aria-describedby="cpu-hint" onChange={(event) => change({ cpu_percent: Number(event.target.value) })} />
        </label>
        <p className="quiet" id="cpu-hint">How much of your processor the app may use while it reads papers. Lower it if the computer becomes slow.</p>
        <fieldset>
          <legend>Graphics cards</legend>
          {system.gpus.length > 0 && <p className="quiet below">Ticked cards help to read the papers, and run the model on this computer. Untick a card that you need for other programs.</p>}
          {system.gpus.length === 0 && <p className="quiet below">No NVIDIA graphics card was found, so the processor does the work.</p>}
          {system.gpus.map((gpu) => (
            <label key={gpu.number} className="check">
              <input type="checkbox" checked={form.gpus === "" || chosen.includes(gpu.number)} data-tip="Tick if the app may use this graphics card" onChange={() => toggle(gpu.number)} />
              {gpu.name} (number {gpu.number})
              {(form.gpus === "" || chosen.includes(gpu.number)) && !system.usable_gpus.includes(gpu.number) && system.preferences.gpus === form.gpus && (
                <span className="flag">Not enough free memory now</span>
              )}
            </label>
          ))}
        </fieldset>
        <label>
          Highest cost of one run of drafts
          <span className="row money">
            US$
            <input type="number" min={0.1} max={100} step={0.1} value={Number.isNaN(form.draft_limit) ? "" : form.draft_limit} onChange={(event) => change({ draft_limit: event.target.valueAsNumber })} required data-tip="The most that one run may cost, by the app's estimate" aria-describedby="limit-hint" />
          </span>
        </label>
        <p className="quiet" id="limit-hint">The app does not start a run whose estimated cost is higher. A run is all drafts that you start together. The amount is in US dollars, because OpenRouter charges in them.</p>
        <label>
          Highest cost of all changes of one draft
          <span className="row money">
            US$
            <input type="number" min={0.1} max={100} step={0.1} value={Number.isNaN(form.change_limit) ? "" : form.change_limit} onChange={(event) => change({ change_limit: event.target.valueAsNumber })} required data-tip="The most that all follow-up changes of one draft may cost together" aria-describedby="change-limit-hint" />
          </span>
        </label>
        <p className="quiet" id="change-limit-hint">For the changes that you ask for in the box below a draft. They do not count towards the limit above.</p>
        <label>
          Citations for each claim
          <select value={form.citations} data-tip="How many works may stand together behind one statement of a new draft" aria-describedby="citations-hint" onChange={(event) => change({ citations: event.target.value as Preferences["citations"] })}>
            {DENSITIES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            <option value="all">All that fit</option>
          </select>
        </label>
        <p className="quiet" id="citations-hint">For new drafts. The automatic choice keeps the works that fit a claim best, usually one or two. On the New drafts page, a project can have its own choice.</p>
        <label>
          New versions of the app
          <select value={form.updates} data-tip="What the app does when there is a new version" aria-describedby="updates-hint" onChange={(event) => change({ updates: event.target.value as Preferences["updates"] })}>
            <option value="ask">Tell me, and I install them</option>
            <option value="auto">Install them when I close the app</option>
            <option value="off">Do not look for them</option>
          </select>
        </label>
        <p className="quiet" id="updates-hint">The app asks GitHub once a day which version is the newest, and sends nothing about you or your papers. A new version never interrupts your work.</p>
        <div className="row">
          <button className="main" data-tip="Save the settings above">Save</button>
          {note && <span className={failed ? "error" : ""} role="status">{note}</span>}
        </div>
      </form>
      <h2>Updates</h2>
      <UpdateNote settings />
      <h2>Online models</h2>
      <KeySettings />
      <h2>Model on this computer</h2>
      <section className="panel">
        <p className="quiet">Writes drafts free and without the internet. It needs a strong graphics card. You choose it on the New drafts page of a project.</p>
        <LocalModels found={here} />
      </section>
      <h2>Reading tools</h2>
      <p className="quiet">These programs read your PDFs on this computer. The app installs them by itself.</p>
      <ReaderSetup repair />
      <ul>
        <li>PaddleOCR-VL (more accurate): {system.paddle ? "ready" : "not installed"}</li>
        <li>Docling (faster): {system.docling ? "ready" : "not installed"}</li>
      </ul>
    </main>
  );
}
