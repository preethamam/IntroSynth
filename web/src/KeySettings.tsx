import { type FormEvent, useState } from "react";
import { ask, useData } from "./api";
import { sure } from "./sure";

interface KeyState {
  saved: boolean;
  ending: string;
}

/** The user's key for OpenRouter. The app checks it, keeps it in the computer's password store and never shows it again. */
export function KeySettings() {
  const { data: state, setData } = useData<KeyState>("openrouter/key");
  const [key, setKey] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  if (!state) return null;

  const send = async (method: "PUT" | "DELETE", body?: unknown) => {
    setBusy(true);
    setNote("");
    try {
      setData(await ask<KeyState>("openrouter/key", method, body));
      setKey("");
    } catch (problem) {
      setNote((problem as Error).message);
    }
    setBusy(false);
  };

  return (
    <form className="panel" onSubmit={(event: FormEvent) => { event.preventDefault(); void send("PUT", { key }); }}>
      {state.saved ? (
        <div className="row">
          <span>Your key is saved. It ends in {state.ending}.</span>
          <button type="button" data-tip="Delete the key from this computer. You can't use online models without one." onClick={async () => { if (await sure("Remove the key from this computer?", "Remove")) await send("DELETE"); }} disabled={busy}>
            Remove
          </button>
          <p className="quiet below">Used only to write drafts with online models, which you pay directly to OpenRouter. The key is in the password store of your computer.</p>
        </div>
      ) : (
        <>
          <label>
            OpenRouter key
            <span className="row">
              <input className="grow" type="password" autoComplete="off" value={key} onChange={(event) => setKey(event.target.value)} placeholder="sk-or-…" data-tip="Paste the key that you made at OpenRouter" aria-describedby="key-hint" required maxLength={300} />
              <button className="main" disabled={busy} data-tip="Check the key and save it">{busy ? "Checking…" : "Save key"}</button>
            </span>
          </label>
          <p className="quiet" id="key-hint">
            Needed only to write drafts with online models. OpenRouter gives access to many models with one account, and you pay it directly. Make a key at{" "}
            <a href="https://openrouter.ai/keys" target="_blank" rel="noreferrer" data-tip="Open this page in your browser">openrouter.ai/keys</a>, and give it a spending limit there. The app keeps it in the password store of your computer.
          </p>
        </>
      )}
      {note && <p className="error" role="alert">{note}</p>}
    </form>
  );
}
