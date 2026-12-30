import { useEffect, useState } from "react";
import { ask, useData } from "./api";
import { Setting } from "./Setting";
import { recall, remember } from "./view";

interface Update {
  version: string; // of this app
  new: string | null; // a newer version
  page: string | null; // where it is described
  can_install: boolean; // otherwise the user gets it from the page
  loading: boolean;
  percent: number;
  ready: boolean; // downloaded and checked
  error: string;
  looked: boolean;
}

const WEEK = 7 * 24 * 3600 * 1000;

/** Tells about a new version of the app and installs it. In the settings it also shows that there is none. */
export function UpdateNote({ settings = false }: { settings?: boolean }) {
  const { data: update, setData, refresh } = useData<Update>("update");
  const [note, setNote] = useState("");
  const [later, setLater] = useState(recall<{ version: string; at: number }>("update:later"));
  const [busy, setBusy] = useState(false);
  const loading = update?.loading;
  useEffect(() => {
    const timer = setInterval(refresh, loading ? 1000 : 15_000);
    return () => clearInterval(timer);
  }, [refresh, loading]);
  if (!update) return null;

  const send = async (what: "look" | "load" | "restart") => {
    setNote("");
    // The editor shows this in the status bar while a text has changes that are not saved
    if (what === "restart" && document.querySelector(".unsaved-text")) return setNote("Your text has changes that are not saved. Save them first, or cancel them.");
    setBusy(true);
    try {
      setData(await ask<Update>(`update/${what}`, "POST"));
    } catch (problem) {
      setNote((problem as Error).message);
    }
    setBusy(false);
  };
  const wait = () => {
    const now = { version: update.new!, at: Date.now() };
    remember("update:later", now);
    setLater(now);
  };
  const problem = note || update.error;

  if (!update.new)
    return settings ? (
      <Setting label={`Version ${update.version}`} hint={update.looked ? "There is no newer version." : "The app has not looked for a newer version yet."} error={problem}>
        <button type="button" disabled={busy} data-tip="Ask GitHub, where the app is published, for a newer version" onClick={() => send("look")}>{busy ? "Looking…" : "Look now"}</button>
      </Setting>
    ) : null;
  if (!settings && !update.loading && !update.ready && later?.version === update.new && Date.now() - later.at < WEEK) return null;
  const text = update.ready ? `IntroSynth ${update.new} is ready to install.` : update.loading ? `Downloading IntroSynth ${update.new}: ${update.percent}%` : `A new version of IntroSynth is available: ${update.new}`;
  const buttons = (
    <>
      {update.ready ? (
        <button type="button" className="main" disabled={busy} data-tip="The app closes, installs the new version in about a minute and opens again. Your projects stay as they are." onClick={() => send("restart")}>Install and restart</button>
      ) : update.can_install ? (
        !update.loading && <button type="button" className="main" disabled={busy} data-tip="Download the new version. You can go on working and install it when you like." onClick={() => send("load")}>Update</button>
      ) : null}
      {update.page && <a className="button" href={update.page} target="_blank" rel="noreferrer" data-tip="Open the page of this version in your browser">{update.can_install ? "What is new" : "Get it"}</a>}
    </>
  );
  if (settings) return <Setting label={`Version ${update.version}`} hint={text} error={problem}>{buttons}</Setting>;
  return (
    <div className="notice good row update" role="status">
      <span>{text}</span>
      {buttons}
      {!update.loading && !update.ready && <button type="button" data-tip="Hide this for a week. You also find it in the settings." onClick={wait}>Later</button>}
      {problem && <span className="error" role="alert">{problem}</span>}
    </div>
  );
}
