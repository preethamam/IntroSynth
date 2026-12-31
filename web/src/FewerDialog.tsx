import { type FormEvent, useState } from "react";
import { ask, type System, useData } from "./api";
import { recall, remember } from "./view";

export type Density = "auto" | "1" | "2" | "3";
export const DENSITIES: [Density, string][] = [["auto", "Only the strongest (automatic)"], ["1", "At most 1"], ["2", "At most 2"], ["3", "At most 3"]];

/** Takes the weaker citations out of a finished draft, in a new version. */
export function FewerDialog({ address, close, done }: { address: string; close: () => void; done: (id: number) => Promise<void> }) {
  const { data: system } = useData<System>("system");
  const [chosen, setMost] = useState(recall<Density>("fewer"));
  const usual = system?.preferences.citations;
  const most = chosen ?? (usual && usual !== "all" ? usual : "auto");
  const [working, setWorking] = useState(false);
  const [note, setNote] = useState<{ text: string; bad: boolean } | null>(null);
  const start = async (event: FormEvent) => {
    event.preventDefault();
    setWorking(true);
    setNote(null);
    remember("fewer", most);
    try {
      const { id, removed } = await ask<{ id: number; removed: number }>(`${address}/fewer`, "POST", { citations: most });
      if (removed > 0) return await done(id);
      setNote({ text: "Nothing to change: this version already keeps to this choice.", bad: false });
    } catch (problem) {
      setNote({ text: (problem as Error).message, bad: true });
    }
    setWorking(false);
  };
  return (
    <dialog aria-label="Fewer citations" ref={(box) => { if (box && !box.open) box.showModal(); }} onCancel={(event) => { event.preventDefault(); if (!working) close(); }}>
      <form onSubmit={start}>
        <h2 className="first">Fewer citations</h2>
        <label>
          Citations for each claim
          <select value={most} disabled={working} data-tip="How many works may stand together behind one statement" aria-describedby="fewer-hint" onChange={(event) => { setMost(event.target.value as Density); setNote(null); }}>
            {DENSITIES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <p className="quiet" id="fewer-hint">The works that fit a claim best stay, and all that you marked as right. A work that is cited in more than two places gives some of them to other papers of the project that say the same. The words do not change. You get a new version, and this one stays.</p>
        {note && <p className={note.bad ? "error" : "quiet"} role="status">{note.text}</p>}
        <div className="row">
          <button className="main" disabled={working} data-tip="Free, and done on this computer in about half a minute">{working ? "Comparing…" : "Make a new version"}</button>
          <button type="button" disabled={working} data-tip="Close without changing anything" onClick={close}>Cancel</button>
        </div>
      </form>
    </dialog>
  );
}
