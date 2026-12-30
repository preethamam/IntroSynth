import { type ChangeEvent, useEffect, useRef, useState } from "react";
import { ask, type Preferences, type System, useData } from "./api";
import { DENSITIES } from "./FewerDialog";
import { KeySettings } from "./KeySettings";
import { LocalModels, useLocalModels } from "./LocalModels";
import { ReaderSetup } from "./ReaderSetup";
import { Group, Setting } from "./Setting";
import { UpdateNote } from "./Update";

const TYPING = 700; // milliseconds without a change until it is saved

type Name = keyof Preferences;

/** Every change is saved at once, so there is no button for it. */
export function SettingsPage() {
  const { data: system, setData, error } = useData<System>("system");
  const here = useLocalModels();
  const [form, setForm] = useState<Preferences | null>(null); // what the fields show, also half typed
  const [wrong, setWrong] = useState<Partial<Record<Name, string>>>({});
  const [note, setNote] = useState<"" | "saving" | "saved">("");
  const saved = useRef<Preferences | null>(null);
  const waiting = useRef<Partial<Preferences>>({});
  const timer = useRef<number | undefined>(undefined);
  const last = useRef(Promise.resolve()); // one after another, so that an older change never wins

  useEffect(() => {
    if (!system || saved.current) return;
    saved.current = system.preferences;
    setForm(system.preferences);
  }, [system]);

  const save = () => {
    clearTimeout(timer.current);
    last.current = last.current.then(async () => {
      const part = waiting.current;
      waiting.current = {};
      if (Object.keys(part).length === 0) return;
      try {
        const found = await ask<System>("preferences", "PUT", { ...saved.current, ...part });
        saved.current = found.preferences;
        setData(found);
        setNote("saved");
      } catch (problem) {
        setNote("");
        setWrong((old) => ({ ...old, ...Object.fromEntries(Object.keys(part).map((name) => [name, (problem as Error).message])) }));
      }
    });
  };
  const leave = useRef(save);
  leave.current = save;
  useEffect(() => () => leave.current(), []); // the user goes to another page right after a change

  if (error) return <main className="notice bad">{error}</main>;
  if (!system || !form) return <main />;

  /** problem: why the value can't be saved */
  const change = <N extends Name>(name: N, value: Preferences[N], wait = 0, problem = "") => {
    setForm({ ...form, [name]: value });
    setWrong({ ...wrong, [name]: problem });
    clearTimeout(timer.current);
    if (problem) {
      delete waiting.current[name];
      setNote("");
    } else {
      waiting.current = { ...waiting.current, [name]: value };
      setNote("saving");
    }
    timer.current = window.setTimeout(() => leave.current(), wait);
  };
  const field = (name: Name) => ({ id: name, "aria-describedby": `${name}-hint` });
  const money = (name: "draft_limit" | "change_limit", tip: string) => (
    <>
      US$
      <input {...field(name)} type="number" min={0.1} max={100} step={0.1} required value={Number.isNaN(form[name]) ? "" : form[name]} aria-invalid={!!wrong[name]} data-tip={tip} onBlur={save}
        onChange={(event: ChangeEvent<HTMLInputElement>) => change(name, event.target.valueAsNumber, TYPING, event.target.checkValidity() ? "" : "Enter an amount from 0.1 to 100, with at most one decimal.")} />
    </>
  );
  const chosen = form.gpus === "" ? system.gpus.map((gpu) => gpu.number) : form.gpus === "none" ? [] : form.gpus.split(",").map(Number);
  const toggle = (number: number) => {
    const next = chosen.includes(number) ? chosen.filter((other) => other !== number) : [...chosen, number].sort((a, b) => a - b);
    change("gpus", next.length === 0 ? "none" : next.length === system.gpus.length ? "" : next.join(","));
  };

  return (
    <main className="page settings">
      <header className="row">
        <h1>Settings</h1>
        <span className="quiet">For all projects. Changes are saved by themselves.</span>
        <span className="quiet push" role="status">{note === "saving" ? "Saving…" : note === "saved" ? "✓ Saved" : ""}</span>
      </header>
      <div className="groups">
        <div>
          <Group title="Drafts">
            <Setting id="citations" label="Citations for each claim" hint="Automatic keeps the one or two works that fit best. A project can have its own choice." error={wrong.citations}>
              <select {...field("citations")} value={form.citations} data-tip="How many works may stand together behind one statement of a new draft" onChange={(event) => change("citations", event.target.value as Preferences["citations"])}>
                {DENSITIES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                <option value="all">All that fit</option>
              </select>
            </Setting>
            <Setting id="draft_limit" label="Highest cost of one run" hint="All drafts that you start together. The app refuses a run that would cost more." error={wrong.draft_limit}>
              {money("draft_limit", "The most that one run may cost, by the app's estimate. OpenRouter charges in US dollars.")}
            </Setting>
            <Setting id="change_limit" label="Highest cost of changing one draft" hint="All changes that you ask for below a draft, together." error={wrong.change_limit}>
              {money("change_limit", "The most that all changes of one draft may cost together. They do not count towards the limit of a run.")}
            </Setting>
          </Group>
          <Group title="Online services">
            <KeySettings />
            <Setting id="contact_email" label="Email for Crossref" hint="Optional. Crossref then supplies the reference details faster. It is sent to no one else." error={wrong.contact_email}>
              <input {...field("contact_email")} type="email" pattern="[^@\s]+@[^@\s]+\.[^@\s]+" maxLength={200} value={form.contact_email} placeholder="you@example.org" aria-invalid={!!wrong.contact_email} data-tip="Your email address, only for Crossref, which can write to you if there is a problem" onBlur={save}
                onChange={(event) => change("contact_email", event.target.value, TYPING, event.target.checkValidity() ? "" : "This address is not complete yet.")} />
            </Setting>
          </Group>
          <Group title="App">
            <Setting id="updates" label="New versions" hint="The app asks GitHub once a day and sends nothing about you or your papers." error={wrong.updates}>
              <select {...field("updates")} value={form.updates} data-tip="What the app does when there is a new version" onChange={(event) => change("updates", event.target.value as Preferences["updates"])}>
                <option value="ask">Tell me</option>
                <option value="auto">Install when I close the app</option>
                <option value="off">Do not look</option>
              </select>
            </Setting>
            <UpdateNote settings />
          </Group>
        </div>
        <div>
          <Group title="This computer">
            <Setting id="cpu_percent" label="Processor use" hint="While the app reads papers. Lower it if the computer becomes slow." error={wrong.cpu_percent}>
              <input {...field("cpu_percent")} type="range" min={10} max={100} step={10} value={form.cpu_percent} data-tip="Drag to choose how much of the processor the app may use" onChange={(event) => change("cpu_percent", Number(event.target.value), TYPING)} />
              <output htmlFor="cpu_percent">{form.cpu_percent}%</output>
            </Setting>
            <Setting below={system.gpus.length > 0} label="Graphics cards" error={wrong.gpus} hint={system.gpus.length > 0 ? "Ticked cards read papers and run the model on this computer. Untick one that other programs need." : "No NVIDIA graphics card was found, so the processor does the work."}>
              {system.gpus.length > 0 && (
                <div className="cards" role="group" aria-label="Graphics cards">
                  {system.gpus.map((gpu) => {
                    const full = chosen.includes(gpu.number) && !system.usable_gpus.includes(gpu.number) && note !== "saving";
                    return (
                      <label key={gpu.number} className="check">
                        <input type="checkbox" checked={chosen.includes(gpu.number)} data-tip={`${gpu.name}, number ${gpu.number}\nTick if the app may use this graphics card.`} onChange={() => toggle(gpu.number)} />
                        <span>{gpu.number}: {gpu.name.replace(/^NVIDIA (GeForce )?/, "")}{full && <span className="flag">Not enough free memory now</span>}</span>
                      </label>
                    );
                  })}
                </div>
              )}
            </Setting>
          </Group>
          <Group title="Models on this computer">
            <LocalModels found={here} />
          </Group>
          <Group title="Reading tools">
            <ReaderSetup repair />
          </Group>
        </div>
      </div>
    </main>
  );
}
