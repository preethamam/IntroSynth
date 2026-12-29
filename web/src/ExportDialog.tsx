import { type FormEvent, useState } from "react";
import { ask, type Draft, type Project } from "./api";
import { FolderPicker } from "./FolderPicker";
import { sure } from "./sure";
import { recall, remember } from "./view";

type Kind = "word" | "latex";

interface Saved {
  there: string[]; // files that would be replaced; nothing is saved then
  files: string[];
  notes: string[];
}

const KINDS: [Kind, string, string][] = [
  ["word", "Word", "One .docx file with the text and the list of references"],
  ["latex", "LaTeX", "A .tex file with the text and a .bib file with the references, for example for Overleaf"],
];

/** Saves a version of a draft as a file for Word or LaTeX. */
export function ExportDialog({ project, draft, toCheck, unchecked, close }: { project: Project; draft: Draft; toCheck: number; unchecked: number; close: () => void }) {
  const [kind, setKind] = useState<Kind>(recall<Kind>("export:kind") ?? "word");
  const [folder, setFolder] = useState(recall<string>("export:folder") ?? project.folder);
  const [name, setName] = useState(`${project.name} introduction`);
  const [picking, setPicking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<Saved | null>(null);
  const [note, setNote] = useState("");

  const attempt = async (work: () => Promise<void>) => {
    setNote("");
    setSaving(true);
    try {
      await work();
    } catch (problem) {
      setNote((problem as Error).message);
    }
    setSaving(false);
  };
  const send = (replace: boolean) => ask<Saved>(`projects/${project.id}/drafts/${draft.id}/export`, "POST", { kind, folder, name, replace });
  const save = (event: FormEvent) => {
    event.preventDefault();
    void attempt(async () => {
      let answer = await send(false);
      if (answer.there.length > 0) {
        if (!(await sure(`The folder already has ${answer.there.join(" and ")}. Replace ${answer.there.length > 1 ? "them" : "it"}?`, "Replace"))) return;
        answer = await send(true);
      }
      remember("export:kind", kind);
      remember("export:folder", folder);
      setSaved(answer);
    });
  };

  return (
    <dialog className="export" aria-label="Export this version" ref={(box) => { if (box && !box.open) box.showModal(); }} onCancel={(event) => { if (event.target !== event.currentTarget) return; event.preventDefault(); close(); }}>
      {saved ? (
        <>
          <h2>Saved</h2>
          <p>{saved.files.join(" and ")}</p>
          <p className="quiet path">In the folder {folder}</p>
          {saved.notes.length > 0 && (
            <>
              <strong>Before you use it</strong>
              <ul>{saved.notes.map((one) => <li key={one}>{one}</li>)}</ul>
            </>
          )}
          {note && <p className="error" role="alert">{note}</p>}
          <div className="row">
            {kind === "word" && <button className="main" disabled={saving} data-tip="Open the file with Word, or with the program that this computer uses for such files" onClick={() => attempt(async () => { await ask("exported/file", "POST"); })}>Open the file</button>}
            <button className={kind === "latex" ? "main" : undefined} disabled={saving} data-tip="Show the folder with the new file" onClick={() => attempt(async () => { await ask("exported/folder", "POST"); })}>Open the folder</button>
            <button data-tip="Go back to the draft" onClick={close}>Close</button>
          </div>
        </>
      ) : (
        <form onSubmit={save}>
          <h2>Export this version</h2>
          <p className="quiet">The file has the text of draft {draft.family}, version {draft.version}, and all works that it cites in the IEEE style. The draft in the app stays.</p>
          {toCheck > 0 && <p className="notice warn">This version still has {toCheck === 1 ? "1 point" : `${toCheck} points`} to check. You find {toCheck === 1 ? "it" : "them"} above its text.</p>}
          {unchecked > 0 && <p className="notice warn">You have not checked {unchecked === 1 ? "1 citation" : `${unchecked} citations`} yet. To do it, press Cancel, then Review citations.</p>}
          <fieldset>
            <legend>File for</legend>
            {KINDS.map(([value, label, about]) => (
              <label key={value} className="check">
                <input type="radio" name="kind" checked={kind === value} data-tip={about} onChange={() => setKind(value)} />
                <span>{label} <span className="quiet">{about}</span></span>
              </label>
            ))}
          </fieldset>
          <label>
            Name of the file
            <input value={name} required maxLength={150} aria-describedby="export-name" data-tip="The app adds the right ending, such as .docx" onChange={(event) => setName(event.target.value)} />
          </label>
          <p className="quiet" id="export-name">{kind === "latex" ? "For LaTeX, spaces become hyphens and letters lose their accents." : "Without the ending."}</p>
          <label htmlFor="export-folder">Folder</label>
          <div className="row">
            <input className="grow" id="export-folder" value={folder} required aria-describedby="export-where" data-tip="Where the file is saved" onChange={(event) => setFolder(event.target.value)} />
            <button type="button" data-tip="Choose another folder" onClick={() => setPicking(true)}>Choose…</button>
          </div>
          <p className="quiet below" id="export-where">The app asks before it replaces a file.</p>
          {note && <p className="error" role="alert">{note}</p>}
          <div className="row">
            <button className="main" disabled={saving} data-tip="Save the file in this folder">Export</button>
            <button type="button" data-tip="Close without saving a file" onClick={close}>Cancel</button>
          </div>
        </form>
      )}
      {picking && <FolderPicker title="Where should the file go?" start={folder} done={(chosen) => { setPicking(false); if (chosen) setFolder(chosen); }} />}
    </dialog>
  );
}
