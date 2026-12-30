import { useEffect, useRef, useState } from "react";
import { ask } from "./api";
import { FolderPicker } from "./FolderPicker";
import { sure } from "./sure";

export interface Style {
  text: string; // how the user writes; "" if the app has not learned it
  papers: string[];
  unread: string[];
}

interface Props {
  style: Style | null;
  setStyle: (style: Style) => void;
  on: boolean;
  turn: (on: boolean) => void;
}

const count = (papers: string[]) => (papers.length === 1 ? "1 of your papers" : `${papers.length} of your papers`);

/** The user's own way of writing: learned from their papers, and open to changes. */
export function StyleBox({ style, setStyle, on, turn }: Props) {
  const [choosing, setChoosing] = useState(false);
  const [working, setWorking] = useState(false);
  const [note, setNote] = useState("");
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  if (!style) return null;

  const send = async (method: "POST" | "DELETE", body?: { folder: string }) => {
    clearTimeout(timer.current);
    setWorking(true);
    setNote("");
    try {
      const found = await ask<Style>("style", method, body);
      setStyle(found);
      if (method === "POST") turn(true);
    } catch (problem) {
      setNote((problem as Error).message);
    }
    setWorking(false);
  };
  const edit = (text: string) => {
    setStyle({ ...style, text });
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => void ask("style", "PUT", { text }).then(() => setNote(""), (problem: Error) => setNote(problem.message)), 500);
  };
  const known = style.papers.length > 0 || style.text !== "";

  return (
    <div className="style-box">
      {known ? (
        <>
          <label className="check">
            <input type="checkbox" checked={on} data-tip="The model follows the description of your style" aria-describedby="style-hint" onChange={(event) => turn(event.target.checked)} />
            <span>Write in my style</span>
          </label>
          {on && (
            <>
              <textarea value={style.text} rows={8} maxLength={3000} aria-label="How you write" aria-describedby="style-hint" onChange={(event) => edit(event.target.value)} />
              <p className="quiet" id="style-hint">
                {style.papers.length > 0 && <span data-tip={style.papers.join("\n")}>Learned from {count(style.papers)}. </span>}Change anything that does not sound like you.
              </p>
              {style.unread.length > 0 && <p className="quiet">No text was found in: {style.unread.join(", ")}</p>}
              <div className="row">
                <button type="button" disabled={working} data-tip="Choose a folder with your papers. This replaces the description." onClick={() => setChoosing(true)}>{working ? "Reading…" : "Learn again"}</button>
                <button type="button" className="link" disabled={working} data-tip="Delete the description. Your drafts stay." onClick={async () => { if (await sure("Forget how you write? Your drafts stay.", "Forget it")) void send("DELETE"); }}>Forget</button>
              </div>
            </>
          )}
        </>
      ) : (
        <>
          <div className="row">
            <button type="button" disabled={working} aria-describedby="style-hint" data-tip="Choose a folder with a few papers that you wrote" onClick={() => setChoosing(true)}>{working ? "Reading your papers…" : "Learn my writing style"}</button>
          </div>
          <p className="quiet" id="style-hint">Optional. Choose a folder with a few papers that you wrote. The app reads them on this computer. The model gets only a short description of your style.</p>
        </>
      )}
      {note && <p className="notice bad" role="alert">{note}</p>}
      {choosing && <FolderPicker title="Choose the folder with papers that you wrote" done={(folder) => { setChoosing(false); if (folder) void send("POST", { folder }); }} />}
    </div>
  );
}
