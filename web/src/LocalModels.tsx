import { useEffect, useState } from "react";
import { ask, useData } from "./api";
import { FolderPicker } from "./FolderPicker";
import { Setting } from "./Setting";
import { sure } from "./sure";

export interface LocalModel {
  id: string;
  name: string;
  licence: string;
  test: string; // what a test has shown
  size: number; // bytes
  arrived: number; // of an unfinished download
  downloading: boolean;
  downloaded: boolean;
  memory: number; // GB of graphics memory for about 15 papers
  strong: boolean; // the graphics cards of this computer are enough
}

export interface LocalState {
  models: LocalModel[];
  folder: string;
  own_folder: boolean; // chosen by the user
  program: boolean; // the program that runs the models is installed
  memory: number; // GB, of the cards that the app may use
  error: string;
}

const gigabytes = (bytes: number) => (bytes / 1e9).toFixed(1);

/** The models for this computer. The state is fetched again and again during a download. */
export function useLocalModels() {
  const found = useData<LocalState>("local-models");
  const { data, refresh } = found;
  const downloading = data?.models.some((model) => model.downloading) ?? false;
  useEffect(() => {
    if (!downloading) return;
    const timer = setInterval(refresh, 1500);
    return () => clearInterval(timer);
  }, [downloading, refresh]);
  return found;
}

/** What a computer lacks for a model, or nothing. */
export function lack(state: LocalState, model: LocalModel) {
  if (!model.strong) return `This computer can't run it: it needs about ${model.memory} GB of memory on NVIDIA graphics cards, and the app may use ${state.memory} GB here. Choose an online model.`;
  if (!state.program) return "It needs the reading tool PaddleOCR-VL, working on the graphics card. Its installation is shown on the All projects page.";
  return "";
}

/** Download the models for this computer, delete them, or keep them on another drive. With choose, one can be chosen to write. */
export function LocalModels({ found, chosen, choose }: { found: ReturnType<typeof useLocalModels>; chosen?: string; choose?: (model: string) => void }) {
  const { data: state, setData, error } = found;
  const [note, setNote] = useState("");
  const [choosing, setChoosing] = useState(false);
  if (error) return <p className="notice bad" role="alert">{error}</p>;
  if (!state) return null;

  const send = async (address: string, method = "POST", body?: unknown) => {
    setNote("");
    try {
      setData(await ask<LocalState>(`local-models${address}`, method, body));
    } catch (problem) {
      setNote((problem as Error).message);
    }
  };
  const used = state.models.some((model) => model.downloading || model.downloaded || model.arrived > 0);

  /** How far a download is, or what can be done with a model. */
  const actions = (model: LocalModel, missing: string) => {
    const percent = Math.floor((100 * model.arrived) / model.size);
    return model.downloading ? (
      <div className="row">
        <progress max={100} value={percent} aria-label={`Download of ${model.name}`} />
        <span role="status">{model.arrived >= model.size ? "Checking the file…" : `${gigabytes(model.arrived)} of ${gigabytes(model.size)} GB (${percent}%)`}</span>
        <button type="button" data-tip="Stop the download. It can continue later where it stopped." onClick={() => send("/stop")}>Stop</button>
      </div>
    ) : (
      <div className="row">
        {!model.downloaded && (
          <button type="button" className={missing ? undefined : "main"} disabled={!model.strong} data-tip={model.strong ? "Get the model from the internet and keep it on this computer" : "The graphics memory of this computer is not enough"} onClick={() => send(`/${model.id}/download`)}>
            {model.arrived > 0 ? `Continue the download (${percent}% is here)` : `Download ${gigabytes(model.size)} GB`}
          </button>
        )}
        {(model.downloaded || model.arrived > 0) && (
          <button type="button" data-tip="Free the disk space. You can download the model again later." onClick={async () => { if (await sure(`Delete ${model.name} from this computer? Your drafts stay.`, "Delete")) await send(`/${model.id}`, "DELETE"); }}>
            Delete the model
          </button>
        )}
      </div>
    );
  };
  const picker = choosing && <FolderPicker title="Choose a folder for the models" start={state.own_folder ? state.folder : undefined} done={(folder) => { setChoosing(false); if (folder) void send("/folder", "PUT", { folder }); }} />;
  const move = !used && (
    <>
      <button type="button" data-tip="Keep the models on another drive, or use those that you already have" onClick={() => setChoosing(true)}>Choose another folder</button>
      {state.own_folder && <button type="button" data-tip="Keep the models in the app's own folder" onClick={() => send("/folder", "PUT", { folder: "" })}>Use the app's folder</button>}
    </>
  );
  if (!choose) // the settings: one line for each model
    return (
      <>
        {picker}
        {state.models.map((model) => {
          const missing = lack(state, model);
          return (
            <Setting
              key={model.id}
              label={<span data-tip={`${model.test}\nLicence: ${model.licence}`}>{model.name}{model.downloaded && <span className="tag good">Ready</span>}</span>}
              hint={`Writes drafts free and offline. Download ${gigabytes(model.size)} GB, graphics memory about ${model.memory} GB.`}
              error={missing}
              below={model.downloading}
            >
              {actions(model, missing)}
            </Setting>
          );
        })}
        <Setting label="Folder for the models" hint={<span className="path">{state.folder}{used && ". To change it, delete the models first."}</span>} error={note || state.error}>{move}</Setting>
      </>
    );

  return (
    <>
      {picker}
      {state.models.map((model) => {
        const missing = lack(state, model);
        return (
          <div key={model.id}>
            <p>
              <label>
                <input type="radio" name="local-model" checked={model.id === chosen} data-tip={`Write the drafts with ${model.name}`} onChange={() => choose(model.id)} /> <strong>{model.name}</strong>
              </label>
              {model.downloaded && <span className="tag good" data-tip="The model is on this computer">Ready</span>}
            </p>
            <p className="quiet">{model.test}</p>
            <p className="quiet">Download: {gigabytes(model.size)} GB, once. Graphics memory: about {model.memory} GB, on one card or several together. More papers need more. Licence: {model.licence}.</p>
            {missing && <p className="notice warn">{missing}</p>}
            {actions(model, missing)}
          </div>
        );
      })}
      <p className="quiet">Kept in: {state.folder}</p>
      {move && <div className="row">{move}</div>}
      {(note || state.error) && <p className="notice bad" role="alert">{note || state.error}</p>}
    </>
  );
}
