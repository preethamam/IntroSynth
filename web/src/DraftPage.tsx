import { useEffect, useRef, useState } from "react";
import { ask, type DraftList, type Preferences, type Project, type System, useData } from "./api";
import { DENSITIES } from "./FewerDialog";
import { Icon } from "./Icon";
import { lack, LocalModels, useLocalModels } from "./LocalModels";
import { StyleBox, type Style } from "./StyleBox";
import { money, recall, remember, useKeptScroll } from "./view";

interface Model {
  id: string;
  name: string;
  quality: number;
  cost: number; // dollars for all drafts of this run
  read_price: number; // dollars for a million tokens
  write_price: number;
  parts: { name: keyof typeof PARTS; tokens: number; price: number; cost: number }[];
  first: boolean; // good and not expensive
  fits: boolean;
  frontier: boolean;
  best_value: boolean; // no cheaper model is as good
}

const PARTS = { introductions: "Introductions", works: "List of works to cite", prompt: "Your text and the app's rules", draft: "The draft", thinking: "Thinking before writing (at most)", close: "Sentences to rewrite, with their sources (at most)", rewriting: "Rewriting sentences that are too close to a source, and comparing their meaning (at most)", ideas: "The draft again, for other wordings and questions (at most)", wordings: "Other wordings to choose from (at most)", questions: "Questions to think about (at most)", evidence: "What your papers say about the cited works, to check the citations (at most)", checking: "Checking and correcting citations (at most)" };

interface Options {
  where: "online" | "local"; // who writes
  model: string;
  here: string; // the model on this computer
  prompt: string;
  gap: string; // what the user sees missing in the papers
  argument: string; // what the text should lead to
  questions: boolean; // the model also asks questions about each draft
  styled: boolean; // the drafts follow the way in which the user writes
  drafts: number;
  words: number;
  citations?: Preferences["citations"]; // works behind one claim; without a choice, that of the settings
}

interface Estimate {
  models: Model[];
  papers: number;
  works: number;
  to_review: number;
  limit: number;
}

const PROMPT = `Write the introduction of a research paper on the subject of these papers.

Start with why the subject matters. Group the related work by approach, and compare what the approaches achieve and where they fall short. Lead to the research gap.

My paper's topic:
My main contributions:`;

/** The request to begin with. A combined project names its subjects. */
const promptFor = ({ subjects }: Project) => subjects.length < 2 ? PROMPT : PROMPT.replace("on the subject of these papers", `that brings these subjects together: ${subjects.map(({ name }) => name).join("; ")}`);

/** What the model gets: the request and the user's own ideas, if there are any. */
function whole({ prompt, gap, argument }: Options) {
  const ideas = [
    gap.trim() && `The research gap that I see. Lead the introduction to it, but do not say that or how my paper closes it, unless I say so myself:\n${gap.trim()}`,
    argument.trim() && `My main argument. Build the introduction around it, and present it as my view. It is not a result and not a contribution, so do not make up any:\n${argument.trim()}`,
  ].filter(Boolean);
  return [prompt.trim(), ...ideas].join("\n\n");
}

interface Sort {
  by: "name" | "quality" | "cost";
  down: boolean;
}

const ORDER: Record<Sort["by"], (a: Model, b: Model) => number> = {
  name: (a, b) => a.name.localeCompare(b.name),
  quality: (a, b) => a.quality - b.quality || b.cost - a.cost,
  cost: (a, b) => a.cost - b.cost || b.quality - a.quality,
};

/** What the drafts should be like, and what they will cost. */
export function DraftPage({ project, list, refresh }: { project: Project; list: DraftList | null; refresh: () => Promise<void> }) {
  const box = useRef<HTMLElement>(null);
  const { id } = project;
  useKeptScroll(`scroll:${id}/drafts`, true, box);
  const here = useLocalModels();
  const { data: key } = useData<{ saved: boolean }>("openrouter/key");
  const [options, setOptions] = useState<Options>({ where: "online", model: "", here: "", prompt: promptFor(project), gap: "", argument: "", questions: true, styled: true, drafts: 3, words: 2000, ...recall<Partial<Options>>(`draft-options:${id}`) });
  const { data: system } = useData<System>("system");
  const citations = options.citations ?? system?.preferences.citations ?? "auto";
  const [style, setStyle] = useState<Style | null>(null);
  useEffect(() => { ask<Style>("style").then(setStyle, () => setStyle({ text: "", papers: [], unread: [] })); }, []);
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [note, setNote] = useState("");
  const [sort, setSort] = useState<Sort>(recall("models:sort") ?? { by: "quality", down: true });
  const [level, setLevel] = useState(recall<number>("models:shown") ?? 0);
  const [again, setAgain] = useState(0);
  const [sending, setSending] = useState(false);
  const [refused, setRefused] = useState("");

  const local = options.where === "local";
  const models = estimate?.models ?? [];
  const usable = models.filter((one) => one.fits);
  // Until the user chooses: the best model within the limit
  const suggested = usable.find((one) => one.cost <= estimate!.limit) ?? usable.at(-1);
  const files = here.data?.models ?? []; // of the models on this computer
  const file = files.find((one) => one.id === options.here) ?? files.find((one) => one.downloaded && one.strong) ?? files.find((one) => one.strong) ?? files[0];
  const model = local ? models.find((one) => one.id === `local/${file?.id}`) : models.find((one) => one.id === options.model) ?? suggested;
  const rows = models.filter((one) => one.first || one === model || level === 2 || (level === 1 && one.frontier)).sort((a, b) => ORDER[sort.by](a, b) * (sort.down ? -1 : 1));

  const change = (part: Partial<Options>) => {
    const next = { ...options, ...part };
    setOptions(next);
    remember(`draft-options:${id}`, next);
  };

  const prompt = whole(options);
  const followed = options.styled && style ? style.text : "";
  const ready = project.counts.ready;
  useEffect(() => {
    if (ready === 0) return;
    let current = true; // a later change makes this answer worthless
    const timer = setTimeout(() => {
      ask<Estimate>(`projects/${id}/estimate`, "POST", { prompt, style: followed, questions: options.questions, drafts: options.drafts, words: options.words, where: options.where }).then(
        (answer) => { if (current) { setEstimate(answer); setNote(""); } },
        (problem: Error) => { if (current) { setEstimate(null); setNote(problem.message); } },
      );
    }, 400);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [id, prompt, followed, options.questions, options.drafts, options.words, options.where, ready, again, here.data?.memory]);

  const write = async () => {
    setSending(true);
    setRefused("");
    try {
      const { ids } = await ask<{ ids: number[] }>(`projects/${id}/drafts`, "POST", { prompt, style: followed, questions: options.questions, drafts: options.drafts, words: options.words, citations, model: model!.id, cost: model!.cost });
      await refresh();
      window.location.hash = `#/project/${id}/drafts/${ids[0]}`;
    } catch (problem) {
      setRefused((problem as Error).message);
      setAgain(again + 1); // the cost may have changed
      setSending(false);
    }
  };

  const show = (next: number) => {
    setLevel(next);
    remember("models:shown", next);
  };
  const drafts = options.drafts === 1 ? "1 draft" : `${options.drafts} drafts`;
  const obstacle = !local && !key?.saved
    ? "Add an OpenRouter key in the settings first"
    : local && !(here.data && file?.downloaded && !lack(here.data, file)) ? "The model is not ready on this computer"
    : list?.busy ? "Drafts are being written. Wait until they are finished."
    : model && !model.fits ? (local ? "This is too much text for the graphics memory of this computer" : "This is too much text for this model")
    : model && estimate && model.cost > estimate.limit ? "This costs more than your limit"
    : "";
  const heading = (by: Sort["by"], title: string, hint: string, number = false) => (
    <th className={number ? "number" : undefined} aria-sort={sort.by !== by ? undefined : sort.down ? "descending" : "ascending"}>
      <button
        type="button"
        className="plain"
        data-tip={`${hint}\nClick to sort.`}
        onClick={() => {
          const next = { by, down: sort.by === by ? !sort.down : by === "quality" };
          setSort(next);
          remember("models:sort", next);
        }}
      >
        {title} <span aria-hidden="true">{sort.by !== by ? "" : sort.down ? "↓" : "↑"}</span>
      </button>
    </th>
  );

  return (
    <main className="page" ref={box}>
      <h2 className="first">New drafts</h2>
      <p className="quiet">A model writes introductions from the papers in your list “Ready”, online or on this computer. Nothing is sent or paid until you press the button at the end of this page.</p>
      {ready === 0 && <p className="notice warn">No paper is ready yet. Read and review your papers first.</p>}
      <section className="panel draft">
        <label>
          What should the introduction be like?
          <textarea value={options.prompt} onChange={(event) => change({ prompt: event.target.value })} rows={11} maxLength={50000} aria-describedby="prompt-hint" />
        </label>
        <p className="quiet" id="prompt-hint">Describe your topic, your contributions, and what to stress or leave out. Only your papers and this text are used.</p>
        <label>
          <span>Which gap do you see in these papers? <span className="quiet">Optional</span></span>
          <textarea value={options.gap} onChange={(event) => change({ gap: event.target.value })} rows={2} maxLength={5000} placeholder="For example: Nobody has tested these methods on wet roads." aria-describedby="ideas-hint" />
        </label>
        <label>
          <span>What is your main argument? <span className="quiet">Optional</span></span>
          <textarea value={options.argument} onChange={(event) => change({ argument: event.target.value })} rows={2} maxLength={5000} placeholder="For example: A few good images help more than many poor ones." aria-describedby="ideas-hint" />
        </label>
        <p className="quiet" id="ideas-hint">With your own ideas, the draft leads to your point and not to a general one. A few words are enough.</p>
        <StyleBox style={style} setStyle={setStyle} on={options.styled} turn={(styled) => change({ styled })} />
        <div className="row options-row">
          <label>
            Drafts
            <select value={options.drafts} data-tip="How many different introductions to write" aria-describedby="size-hint" onChange={(event) => change({ drafts: Number(event.target.value) })}>
              {[1, 2, 3, 4, 5].map((number) => <option key={number}>{number}</option>)}
            </select>
          </label>
          <label>
            Words in each
            <select value={options.words} data-tip="The length that the model should aim for" aria-describedby="size-hint" onChange={(event) => change({ words: Number(event.target.value) })}>
              {[500, 1000, 1500, 2000, 2500, 3000, 4000].map((number) => <option key={number}>{number}</option>)}
            </select>
          </label>
          <label>
            Citations for each claim
            <select value={citations} data-tip="How many works may stand together behind one statement" aria-describedby="citations-hint" onChange={(event) => change({ citations: event.target.value as Options["citations"] })}>
              {DENSITIES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              <option value="all">All that fit</option>
            </select>
          </label>
        </div>
        <p className="quiet" id="size-hint">Several drafts let you compare and choose. The length is a goal; a draft can be shorter or longer. {local ? "More drafts and longer ones take more time." : "More drafts and longer ones cost more."}</p>
        <p className="quiet" id="citations-hint">“Only the strongest” keeps the works that fit a claim best by what your papers say about them, usually one or two. You can set the choice for new projects in the settings.</p>
        <label className="check">
          <input type="checkbox" checked={options.questions} data-tip="After the writing, the model looks for open points in the draft that only you can decide" aria-describedby="questions-hint" onChange={(event) => change({ questions: event.target.checked })} />
          <span>Also suggest a few questions to think about</span>
        </label>
        <p className="quiet" id="questions-hint">For example where two papers disagree. You find them below the draft.{local ? "" : " Without a model on this computer, they add a little to the cost."}</p>
        {note && (
          <p className="notice bad" role="alert">
            {note} <button className="link" data-tip="Ask for the models and prices again" onClick={() => setAgain(again + 1)}>Try again</button>
          </p>
        )}
      </section>
      <section className="panel">
        <h2>Who writes?</h2>
        <div className="row">
          <div className="switch" role="group" aria-label="Who writes?">
            {(["online", "local"] as const).map((where) => (
              <button
                key={where}
                type="button"
                className="plain"
                aria-pressed={options.where === where}
                aria-describedby="where-hint"
                data-tip={where === "online" ? "A model on the internet, which you pay for each draft" : "A free model that runs on your graphics card and sends nothing"}
                onClick={() => {
                  if (where === options.where) return;
                  setEstimate(null); // it is about the other models
                  setNote("");
                  change({ where });
                }}
              >
                {where === "online" ? "Online model" : "Model on this computer"}
              </button>
            ))}
          </div>
        </div>
        <p className="quiet" id="where-hint">
          {local ? "Free, and your text stays on this computer. It needs an NVIDIA graphics card and takes longer than most online models." : "A choice of many models, for any computer. You pay for each draft, and the introductions of your papers are sent to the company that runs the model."}
        </p>
        {local && <LocalModels found={here} chosen={file?.id} choose={(name) => change({ here: name })} />}
      </section>
      {estimate && !local && ready > 0 && (
        <section className="panel">
          <h2>Model</h2>
          <p className="quiet">
            {level === 0 ? "These models are good for their price and within your limit." : "Click a column title to sort."} Quality is a general score, the Intelligence Index of Artificial Analysis; there is no current public ranking for writing introductions.
          </p>
          <table className="models">
            <thead>
              <tr>
                {heading("name", "Model", "The model that writes the drafts")}
                {heading("quality", "Quality", "General score of the model. Higher is better.", true)}
                <th className="number"><span data-tip="What OpenRouter asks for the text that the model reads and writes">Price per million tokens, read / written</span></th>
                {heading("cost", `Total cost of ${drafts}`, "What this run will cost with each model, estimated", true)}
              </tr>
            </thead>
            <tbody>
              {rows.map((one) => (
                <tr key={one.id} className={one === model ? "ticked" : undefined}>
                  <td>
                    <label>
                      <input type="radio" name="model" checked={one === model} disabled={!one.fits} data-tip={one.fits ? `Write the drafts with ${one.name}` : "Your papers are too much text for this model"} onChange={() => change({ model: one.id })} />
                      <span>
                        {one.name}
                        {one === suggested && <span className="tag good" data-tip="The best of the first choices that costs less than your limit">Best within your limit</span>}
                        {one.best_value && <span className="tag" data-tip="No cheaper model is as good">Best for its price</span>}
                        {!one.fits && <span className="tag" data-tip="Choose another model, or leave out some papers">Too much text for it</span>}
                      </span>
                    </label>
                  </td>
                  <td className="number">{one.quality}</td>
                  <td className="number quiet">
                    {money(one.read_price)} / {money(one.write_price)}
                  </td>
                  <td className={one.cost > estimate.limit ? "number dear" : "number"} data-tip={one.cost > estimate.limit ? "More than your limit for one run" : undefined}>{money(one.cost)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="row more-models">
            {level < 2 && (
              <button type="button" onClick={() => show(level + 1)} data-tip={level === 0 ? "Also show the strongest models of the well-known companies" : "Show every model that can be used"}>
                <Icon name="down" /> {level === 0 ? "More frontier models" : `All ${models.length} models`}
              </button>
            )}
            {level > 0 && (
              <button type="button" onClick={() => show(0)} data-tip="Show only the models that are good for their price">
                Show only the first choices
              </button>
            )}
          </div>
        </section>
      )}
      {estimate && model && local && ready > 0 && (
        <section className="panel" aria-live="polite">
          <h2>Total cost: nothing</h2>
          <p>
            {model.name} reads {estimate.papers === 1 ? "1 paper" : `${estimate.papers} papers`} and writes {drafts} on this computer. Each draft takes several minutes. If your graphics cards have room, several drafts are written at the same time.
          </p>
          <p className="quiet">Nothing is sent over the internet. You can use the app meanwhile, but other programs that need the graphics card may be slow.</p>
          {!model.fits && <p className="notice bad">This is too much text for the graphics memory of this computer. Leave out some papers, or choose another model.</p>}
          {estimate.to_review > 0 && <p className="notice warn">Papers still to review: {estimate.to_review}. They are not used.</p>}
          {list?.busy && <p className="notice warn">Drafts are being written. You can start new ones when they are finished.</p>}
          {refused && <p className="notice bad" role="alert">{refused}</p>}
          <button className="main" data-tip={obstacle || "Start the model on this computer and let it write"} onClick={write} disabled={sending || !list || obstacle !== ""}>
            Write {drafts} on this computer
          </button>
        </section>
      )}
      {estimate && model && !local && ready > 0 && (
        <section className="panel" aria-live="polite">
          <h2>Total cost: about {money(model.cost)}</h2>
          <p>
            For {drafts} by {model.name}. This is an estimate in US dollars, which OpenRouter charges. The app counts a little more text than it expects.
          </p>
          <table className="costs">
            <thead>
              <tr>
                <th>What you pay for</th>
                <th className="number"><span data-tip="A token is about three quarters of an English word">Tokens per draft</span></th>
                <th className="number">Price per million</th>
                <th className="number">Cost of {drafts}</th>
              </tr>
            </thead>
            <tbody>
              {model.parts.map((part) => (
                <tr key={part.name}>
                  <td>
                    {["draft", "thinking", "rewriting", "checking", "wordings", "questions"].includes(part.name) ? "Written: " : "Read: "}
                    {PARTS[part.name]}
                    <span className="quiet">{part.name === "introductions" ? ` (${estimate.papers} papers)` : part.name === "works" ? ` (${estimate.works.toLocaleString()} works)` : part.name === "draft" ? ` (${options.words.toLocaleString()} words)` : ""}</span>
                  </td>
                  <td className="number">{part.tokens.toLocaleString()}</td>
                  <td className="number">{money(part.price)}</td>
                  <td className="number">{money(part.cost)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <th>Total</th>
                <td className="number">{model.parts.reduce((sum, part) => sum + part.tokens, 0).toLocaleString()}</td>
                <td />
                <td className="number">{money(model.cost)}</td>
              </tr>
            </tfoot>
          </table>
          <p className="quiet">Models count text in tokens. A token is about three quarters of an English word. The model reads all introductions again for each draft.</p>
          {!model.fits && <p className="notice bad">This is too much text for this model. Choose another one, or leave out some papers.</p>}
          {model.cost > estimate.limit && <p className="notice warn">This is more than your limit of {money(estimate.limit)} per run. Choose fewer drafts or a cheaper model, or change the limit in the settings.</p>}
          {estimate.to_review > 0 && <p className="notice warn">Papers still to review: {estimate.to_review}. They are not used.</p>}
          {key && !key.saved && <p className="notice warn">You need an OpenRouter key to write drafts. <a href="#/settings" data-tip="Open the settings">Add it in the settings</a>.</p>}
          <p className="quiet">When you write drafts, the introductions of these papers, their reference details and your text are sent to OpenRouter and to the company that runs the model. Your PDFs stay here.</p>
          {list?.busy && <p className="notice warn">Drafts are being written. You can start new ones when they are finished.</p>}
          {refused && <p className="notice bad" role="alert">{refused}</p>}
          <button className="main" data-tip={obstacle || "Send your papers' introductions to the model and pay for the drafts"} onClick={write} disabled={sending || !list || list.busy || !key?.saved || !model.fits || model.cost > estimate.limit}>
            Write {drafts} for about {money(model.cost)}
          </button>
        </section>
      )}
    </main>
  );
}
