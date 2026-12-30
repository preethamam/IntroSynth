import { useEffect, useState } from "react";
import { ask, type Draft } from "./api";
import { money, recall, remember } from "./view";

interface Offer {
  models: { id: string; name: string; cost: number; fits: boolean; local: boolean }[]; // the one that wrote the draft first
  papers: number;
  left: number; // dollars that the changes of this draft may still cost
  limit: number;
  note: string;
}

export interface Picked {
  first: number; // the numbers of the selected sentences
  last: number;
  text: string;
}

interface Props {
  project: string;
  draft: Draft;
  picked: Picked | null;
  clear: () => void;
  busy: boolean; // drafts are being written
  refresh: () => Promise<void>;
}

/** The box below a draft: the user asks for a change, sees the cost and gets a new version. */
export function FollowUp({ project, draft, picked, clear, busy, refresh }: Props) {
  const address = `projects/${project}/drafts/${draft.id}`;
  const kept = `follow:${project}/${draft.id}`;
  const [request, setRequest] = useState(recall<string>(kept) ?? "");
  const [offer, setOffer] = useState<Offer | null>(null);
  const [name, setName] = useState(recall<string>("follow:model") ?? "");
  const [note, setNote] = useState("");
  const [again, setAgain] = useState(0);
  const [sending, setSending] = useState(false);
  const [active, setActive] = useState(false); // the pointer or the keyboard is in the box
  const [first, last] = [picked?.first, picked?.last];
  const text = request.trim();
  const open = active || text !== "" || picked !== null; // otherwise only one line, so that the draft has the room

  // Prices are asked for only when the user has begun to write
  useEffect(() => {
    if (!text) return;
    let current = true;
    setOffer(null); // its cost is about the earlier request
    const timer = setTimeout(() => {
      ask<Offer>(`${address}/estimate`, "POST", { request: text, first, last }).then(
        (answer) => { if (current) setOffer(answer); },
        (problem: Error) => { if (current) setNote(problem.message); },
      );
    }, 500);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [address, text, first, last, again]);

  const model = offer?.models.find((one) => one.id === name && one.fits) ?? offer?.models.find((one) => one.fits);
  const obstacle = !text ? "Write first what should be different"
    : busy ? "Drafts are being written. Wait until they are finished."
    : !offer ? "The app is working out the cost"
    : offer.papers === 0 ? "No paper is ready"
    : !model ? "There is no model that can do this"
    : model.cost > offer.left ? "This may cost more than what is left of your limit"
    : "";

  const send = async () => {
    setSending(true);
    setNote("");
    try {
      const { id } = await ask<{ id: number }>(`${address}/change`, "POST", { request: text, first, last, model: model!.id, cost: model!.cost });
      remember(kept, undefined);
      await refresh();
      window.location.hash = `#/project/${project}/drafts/${id}`;
    } catch (problem) {
      setNote((problem as Error).message);
      setAgain(again + 1); // the cost may have changed
      setSending(false);
    }
  };

  return (
    <form className="follow" aria-label="Change this draft" onFocus={() => setActive(true)} onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setActive(false); }} onSubmit={(event) => { event.preventDefault(); if (!obstacle && !sending) void send(); }}>
      {picked && (
        <div className="row">
            <span className="tag" data-tip={picked.text}>Only the selected text: {picked.last === picked.first ? "1 sentence" : `${picked.last - picked.first + 1} sentences`}</span>
            <button type="button" className="link" data-tip="Forget the selection" onClick={clear}>Change the whole draft</button>
        </div>
      )}
      <textarea rows={open ? 2 : 1} maxLength={5000} value={request} placeholder={picked ? "For example: Say this more simply." : open ? "For example: Shorten the second paragraph." : "What should be different?"} aria-label="What should be different?" aria-describedby={open ? "follow-hint" : undefined} onChange={(event) => { setRequest(event.target.value); setNote(""); remember(kept, event.target.value || undefined); }} />
      {open && <div className="row">
        {offer && offer.models.length > 0 && (
          <label>
            Model{" "}
            <select value={model?.id} data-tip="Who makes the change. The model that wrote this version comes first, if you can use it." onChange={(event) => { setName(event.target.value); remember("follow:model", event.target.value); }}>
              {offer.models.map((one) => (
                <option key={one.id} value={one.id} disabled={!one.fits}>
                  {one.name}, {one.fits ? (one.local ? "free, on this computer" : `about ${money(one.cost)}`) : "too much text for it"}
                </option>
              ))}
            </select>
          </label>
        )}
        <button className="main" disabled={sending || obstacle !== ""} data-tip={obstacle || (model?.local ? "Make a new version on this computer. This version stays." : "Send the request and pay for it. This version stays.")}>
          {!text || !offer || !model ? "Make a new version" : model.local ? "Make a new version, free" : `Make a new version for about ${money(model.cost)}`}
        </button>
      </div>}
      {open && <p className="quiet" id="follow-hint">
        {!text ? (picked ? "This version stays." : "This version stays. To change only a part, select it in the text.")
          : !offer ? (note ? "" : "Working out the cost…")
          : !model || model.local ? "Nothing is sent over the internet. This takes some minutes."
          : `The introductions of your papers that are ready, this draft and your requests are sent to OpenRouter and to the company that runs the model. The changes of this draft may still cost ${money(offer.left)} of your limit of ${money(offer.limit)}.`}
      </p>}
      {offer?.papers === 0 && <p className="notice warn">No paper is ready, so a model has nothing to work with. Review your papers first.</p>}
      {offer && offer.models.length === 0 && <p className="notice warn">You need an OpenRouter key or a model on this computer. <a href="#/settings" data-tip="Open the settings">Add one in the settings</a>.</p>}
      {offer && model && model.cost > offer.left && <p className="notice warn">This may cost more than what is left. Select a smaller part, choose a cheaper model, or change the limit in the settings.</p>}
      {(note || offer?.note) && <p className="notice bad" role="alert">{note || offer?.note}</p>}
    </form>
  );
}
