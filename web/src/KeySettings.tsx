import { type FormEvent, useState } from "react";
import { ask, useData } from "./api";
import { Setting } from "./Setting";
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

  if (state.saved)
    return (
      <Setting label="OpenRouter key" hint={`For online models, which you pay there. Your key ends in ${state.ending} and is in the password store of this computer.`} error={note}>
        <button type="button" data-tip="Delete the key from this computer. You can't use online models without one." onClick={async () => { if (await sure("Remove the key from this computer?", "Remove")) await send("DELETE"); }} disabled={busy}>
          Remove
        </button>
      </Setting>
    );
  return (
    <form onSubmit={(event: FormEvent) => { event.preventDefault(); void send("PUT", { key }); }}>
      <Setting
        below
        id="openrouter"
        label="OpenRouter key"
        error={note}
        hint={<>
          Only for online models, which you pay there. Make a key at <a href="https://openrouter.ai/keys" target="_blank" rel="noreferrer" data-tip="Open this page in your browser">openrouter.ai/keys</a> and give it a spending limit. The app keeps it in the password store of this computer.
        </>}
      >
        <input className="grow" id="openrouter" type="password" autoComplete="off" value={key} onChange={(event) => setKey(event.target.value)} placeholder="sk-or-…" data-tip="Paste the key that you made at OpenRouter" aria-describedby="openrouter-hint" required maxLength={300} />
        <button className="main" disabled={busy} data-tip="Check the key and save it">{busy ? "Checking…" : "Save key"}</button>
      </Setting>
    </form>
  );
}
