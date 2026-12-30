import { useState } from "react";
import { ask, type DraftRow, useData } from "./api";
import { money } from "./view";

interface Helper {
  id: string;
  name: string;
  cost: number;
  local: boolean;
}

interface Props {
  address: string; // of the draft
  what: "wordings" | "questions";
  row: DraftRow;
  claim?: string; // wordings only for this sentence, in the tones that are missing
  busy: boolean; // a model is already working on a draft
  refresh: () => Promise<void>;
}

/** Lets a model look for other wordings or for questions, free on this computer or for the shown cost. */
export function HelpButtons({ address, what, claim, row, busy, refresh }: Props) {
  const { data, error } = useData<{ models: Helper[]; note: string }>(`${address}/helpers?what=${what}`);
  const [note, setNote] = useState("");
  const [sending, setSending] = useState(false);
  const start = async (one: Helper) => {
    setSending(true);
    setNote("");
    try {
      await ask(`${address}/help`, "POST", { what, model: one.id, cost: one.cost, claim });
      await refresh();
    } catch (problem) {
      setNote((problem as Error).message);
    }
    setSending(false);
  };
  if (row.helping) return <p className="quiet" role="status">{row.helping === "wordings" ? "Looking for the wordings. They appear here as soon as they are found." : "Looking for questions…"}</p>;
  return (
    <>
      <div className="row">
        {data?.models.map((one) => (
          <button key={one.id} type="button" disabled={sending || busy || row.checking} data-tip={busy ? "A model is working on a draft. Wait until it is finished." : row.checking ? "The app is still comparing your sentences with your papers" : one.local ? `${one.name} looks for them on this computer. Nothing is sent.` : `${one.name} looks for them. A part of the draft is sent and you pay for it.`} onClick={() => void start(one)}>
            {claim ? "Look for missing tones" : what === "wordings" ? "Suggest other wordings" : "Find questions"}{one.local ? ", free" : ` for about ${money(one.cost)}`}
          </button>
        ))}
      </div>
      {data?.models.length === 0 && !data.note && <p className="quiet">This needs an OpenRouter key or a model on this computer. <a href="#/settings" data-tip="Open the settings">Add one in the settings</a>.</p>}
      {(note || error || data?.note || row.help_failed) && <p className="error" role="alert">{note || error || data?.note || row.help_failed}</p>}
    </>
  );
}
