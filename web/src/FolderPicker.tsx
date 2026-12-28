import { type FormEvent, useEffect, useState } from "react";
import { ask } from "./api";
import { Icon } from "./Icon";
import { recall, remember } from "./view";

interface Place {
  name: string;
  path: string;
}

interface Folder {
  path: string;
  parent: string; // "" at the top of a drive
  pdfs: number;
  folders: Place[];
}

/** The app's own window to choose a folder. The one of Windows can't have the app's colours. done gets null if the user cancels. */
export function FolderPicker({ title, start, done }: { title: string; start?: string; done: (folder: string | null) => void }) {
  const [places, setPlaces] = useState<Place[]>([]);
  const [folder, setFolder] = useState<Folder | null>(null);
  const [path, setPath] = useState("");
  const [note, setNote] = useState("");

  const open = async (wanted: string) => {
    setNote("");
    try {
      const found = await ask<Folder>("folders", "POST", { path: wanted });
      setFolder(found);
      setPath(found.path);
      return true;
    } catch (problem) {
      setNote((problem as Error).message);
      return false;
    }
  };
  useEffect(() => {
    void (async () => {
      const found = await ask<Place[]>("places").catch(() => []);
      setPlaces(found);
      for (const first of [start, recall<string>("folder"), found[0]?.path]) if (first && (await open(first))) return;
    })();
  }, []);

  const go = (event: FormEvent) => {
    event.preventDefault();
    event.stopPropagation(); // it stands inside another form
    void open(path);
  };
  const choose = () => {
    remember("folder", folder!.path);
    done(folder!.path);
  };

  return (
    <dialog className="folders" aria-label={title} ref={(box) => { if (box && !box.open) box.showModal(); }} onCancel={(event) => { event.preventDefault(); done(null); }}>
      <h2>{title}</h2>
      <form className="row" onSubmit={go}>
        <button type="button" disabled={!folder?.parent} data-tip="Go to the folder above" onClick={() => open(folder!.parent)}>Up</button>
        <input className="grow" value={path} onChange={(event) => setPath(event.target.value)} aria-label="Path of the folder" data-tip="You can also paste a path here and press Enter" />
        <button data-tip="Open the folder with this path">Go</button>
      </form>
      <div className="look">
        <nav aria-label="Places">
          {places.map((place) => (
            <button type="button" key={place.path} data-tip={place.path} aria-current={place.path === folder?.path ? "true" : undefined} onClick={() => open(place.path)}>{place.name}</button>
          ))}
        </nav>
        <ul key={folder?.path}>
          {folder?.folders.map((one) => (
            <li key={one.path}><button type="button" data-tip="Open this folder" onClick={() => open(one.path)}><Icon name="projects" /> {one.name}</button></li>
          ))}
          {folder && folder.folders.length === 0 && <li className="quiet">There are no folders in here.</li>}
        </ul>
      </div>
      <p className="quiet" role="status">{folder ? `PDF files directly in this folder: ${folder.pdfs}` : "Looking…"}</p>
      {note && <p className="error" role="alert">{note}</p>}
      <div className="row">
        <button type="button" className="main" disabled={!folder} data-tip="Use the folder that is open here" onClick={choose}>Use this folder</button>
        <button type="button" data-tip="Close without choosing" onClick={() => done(null)}>Cancel</button>
      </div>
    </dialog>
  );
}
