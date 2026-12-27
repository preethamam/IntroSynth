import { Fragment, useEffect, useRef, useState } from "react";
import { SUBTITLE } from "./view";

interface Topic {
  id: string;
  hint: string; // one line under the title, and the tooltip in the list of topics
  title: string;
  text: (string | string[])[]; // paragraphs and lists; **bold** for the words on the buttons
  go?: [string, string]; // a button to the page that the topic is about
}

/** The guide. Keep it in step with the app and with docs/APP.md. */
const TOPICS: Topic[] = [
  {
    id: "start",
    hint: "What the app does, in five steps",
    title: "Get started",
    text: [
      "IntroSynth reads the introductions of your research papers, links every citation to its reference, and writes drafts of your own introduction from them. Reading runs on your own computer.",
      ["On the first start, the app installs its reading tools by itself. This takes about 15 minutes, or longer with a slow internet connection.", "**Make a project** from a folder of PDFs. You can do this while the tools are being installed.", "Press **Start** and let the app read the papers.", "**Review** the papers that the app has doubts about.", "Press **New drafts** to let a model write introductions from your papers."],
      "Rest the mouse on a button, a field or a column title to see what it does. With the keyboard, go there with the Tab key.",
      "Press **Next** below to go through the guide, or choose a topic.",
    ],
  },
  {
    id: "project",
    hint: "Turn a folder of PDFs into a project",
    title: "Make a project",
    text: [
      "A project is one folder of PDFs on the same topic.",
      ["Open **All projects** and press **New project**.", "Press **Choose folder** and select the folder with your PDFs. PDFs in subfolders are not used.", "Change the name if you like, then press **Create project**."],
      "The app never changes, moves or deletes your PDFs. If you move or rename the folder later, the app can't find the papers any more.",
    ],
    go: ["#/", "Go to All projects"],
  },
  {
    id: "read",
    hint: "Start, stop and continue, and the reading modes",
    title: "Read the papers",
    text: [
      "Open the project and press **Start**. In a project that you have used before, the button is at the top left and is called **Update** or **Continue**. The app works in three steps: it reads the introductions, links the citations, and looks up the reference details online.",
      ["The progress is shown at the top of the project. On other pages, it is near the bottom of the left pane.", "You can review finished papers meanwhile.", "**Stop** keeps everything that is finished. Press **Continue** later to do the rest.", "After you add PDFs to the folder, press **Update** to read only the new ones."],
      "The reading mode, on the project's **Overview**, decides which tool reads the papers:",
      ["**Automatic** uses the accurate tool if your graphics card is suitable, and the faster one if not. This is the best choice for most people.", "**Best accuracy** always uses the accurate tool. It is slow without a suitable graphics card.", "**Faster** makes more mistakes."],
    ],
  },
  {
    id: "lists",
    hint: "Where everything is in an open project",
    title: "The project page",
    text: [
      "A project looks like an editor: your papers are on the left, the PDF is in the middle and the introduction on the right. It opens with the paper that you had open last.",
      ["**Overview**, above the papers, shows the folder, the reading mode and a table of all papers.", "**Outline**, below the papers, shows how each paragraph starts. Click one to go there. A dot marks a paragraph with a citation to check.", "The three buttons at the top right show only the PDF, both, or only the text.", "Drag the lines between the parts to change their width. The cross hides the list of papers."],
      "The papers are in four lists. Click the name of a list to fold it:",
      ["**To review:** the app has a doubt about the text or a citation. The doubt is shown under the title.", "**Ready:** the app has no doubts, or you accepted the paper.", "**Failed:** no introduction was found. If the PDF has one, open the paper, press **Edit** and paste it in.", "**Left out:** papers that you don't want to use."],
      "Click a paper to open it.",
    ],
  },
  {
    id: "review",
    hint: "Compare an introduction with its PDF",
    title: "Review a paper",
    text: [
      "Compare the introduction with the PDF, then use the buttons above the text:",
      ["**Looks right** accepts the paper and opens the next one.", "**Edit** lets you correct the text. Leave an empty line between paragraphs, then press **Save changes**. **Undo my edits** brings the app's text back.", "**Leave out** sets the paper aside."],
      "The arrows above the text go to the previous and the next paper. They also show the papers that you have just settled, so you can go back to a mistake. **Undo “Looks right”** takes your approval back.",
      "**Removed from the text**, below the introduction, lists what the app took out, such as captions and page headers.",
    ],
  },
  {
    id: "citations",
    hint: "Make sure that every citation has the right reference",
    title: "Check the citations",
    text: [
      "Click a citation in the text to see the works that it cites. **Change** lets you pick others.",
      "An amber citation could not be linked with certainty. Click it, tick the right references and press **Save choice**. If none of them fits, press **None of these**.",
      "**References cited**, above the text, lists every reference of the introduction. Click a citation there to see it in the text.",
      "If a citation was unclear at first, the app looked for evidence in the PDF and online. It gives its reason in the list, so you can check it.",
    ],
  },
  {
    id: "drafts",
    hint: "Let a model write introductions from your papers",
    title: "Write drafts",
    text: [
      "You choose who writes:",
      ["**Online model:** a choice of many models, for any computer. You pay the company OpenRouter for each draft and need an OpenRouter key, which you enter once on the **Settings** page.", "**Model on this computer:** free, and nothing is sent. It needs an NVIDIA graphics card. **Gemma 4 E4B** is small: it needs a card with 6 to 8 GB of memory and a download of 5 GB. **Qwen3.8 27B** is larger: it needs about 21 GB, on one card or several together, and a download of 17 GB."],
      ["Press **New drafts**, above the list of papers.", "Describe your topic, your contributions, and what to stress or leave out.", "Choose the number of drafts and their length.", "Choose who writes. For online models, the app shows what the drafts will cost. For the model on this computer, press **Download** the first time.", "Press **Write**. Nothing is sent or paid before that."],
      "Only papers in the list **Ready** are used. The drafts appear in the list **Drafts**, and you can read them while they are being written. **Stop** ends the run; what is written so far is kept. An online model must be paid for it.",
    ],
  },
  {
    id: "check-draft",
    hint: "Compare a draft with its sources",
    title: "Check a draft",
    text: [
      "Models make mistakes, so check a draft before you use it.",
      ["Click a citation to see what your papers say about that work. The PDF opens beside the draft. The sentences most like the draft come first.", "**To check in this draft** lists what the app found by itself: citations of works that the model invented, citations in a form that the app can't check, citations that may not fit their sentence, sentences that are too close to a paper, and sentences that the app had corrected or rewritten.", "**References**, above the text, lists all cited works.", "**Delete** removes the draft forever."],
      "The app compares every sentence with the introductions of your papers. It finds copied words and also sentences in which only some words were swapped or moved. The model writes these anew, and the app checks them again. This is part of the cost that you saw before the run.",
      "The app knows only your papers. Before you submit the text, have it checked with the plagiarism service of your university or journal.",
      "The app also compares every citation with what your papers say about the cited work. If the work does not support the sentence, the model corrects the sentence or takes the citation out. What is still in doubt is listed with the reason.",
      "This check is good, but not perfect: it can miss a wrong citation or doubt a right one. So compare the sentences with their sources yourself. The check is free if a model for this computer is downloaded, also for online drafts. Otherwise the online model does it, and the cost is part of what you saw before the run.",
    ],
  },
  {
    id: "organise",
    hint: "Sort, rename, archive and delete projects",
    title: "Organise your projects",
    text: [
      "**All projects** shows your projects in a table. Click **Title**, **Papers** or **Last modified** to sort it.",
      "The **⋯** button, or a click with the right mouse button, offers:",
      ["**Rename**", "**Open the folder with the PDFs**", "**Archive**, for projects that you don't need every day", "**Move to trash**"],
      "Tick several projects to move them together. You can move them back from the archive or the trash at any time.",
      "**Delete forever**, in the trash, deletes your reviews, edits and choices in that project. Your PDFs stay.",
    ],
    go: ["#/", "Go to All projects"],
  },
  {
    id: "settings",
    hint: "What each setting does, and light or dark colours",
    title: "Settings and look",
    text: [
      "On the **Settings** page:",
      ["**Email for Crossref** is optional. Crossref, the service that supplies the reference details, answers faster if it has a contact address. The address goes only to Crossref.", "**Processor use** says how much of your processor the app may use. Lower it if the computer is slow while papers are being read.", "**Graphics cards:** untick a card that the app should not use.", "**Highest cost of one run of drafts:** the app does not start a run whose estimated cost is higher. All amounts in the app are in US dollars.", "**OpenRouter key:** needed only for online models. The app keeps it in the password store of your computer.", "**Model on this computer:** download or delete it. Before the download, you can choose a folder on a drive with more space. Uninstalling the app does not delete a model in such a folder, so delete it here first."],
      "The buttons with the sun, the screen and the moon, at the bottom of the left pane, switch between light, dark and the same as the computer. The button at the top of the pane makes it narrow or wide.",
    ],
    go: ["#/settings", "Go to Settings"],
  },
  {
    id: "problems",
    hint: "What to do when something goes wrong",
    title: "Solve a problem",
    text: [
      ["**The installation was stopped or failed:** check your internet connection and that 17 GB of disk space are free. Then press **Try again** on the All projects page. It continues where it stopped.", "**Papers can't be read any more:** press **Repair** on the Settings page. Your projects stay as they are.", "**The folder was not found:** move the folder with the PDFs back to its old place, or give it its old name.", "**Reference details could not be looked up:** check your internet connection, then press **Continue**.", "**The model on this computer does not start:** close other programs that use the graphics card, and wait until your papers are read. Then try again.", "**You closed the app by accident:** start it again. It opens where you were, also with changes that you had not saved yet."],
    ],
    go: ["#/settings", "Go to Settings"],
  },
  {
    id: "privacy",
    hint: "What stays on your computer and what is sent",
    title: "Your data",
    text: [
      "Your projects and settings are kept on this computer. Your PDFs are never uploaded.",
      "To look up the references, the app sends details from the papers' reference lists, such as titles and authors, to the free services Crossref, arXiv and OpenAlex. Your email address is sent only to Crossref, and only if you enter it in the settings.",
      "With the model on this computer, nothing of your drafts is sent. With an online model, when you press **Write**, the introductions of the papers that are ready, their reference details and your request go to OpenRouter and to the company that runs the model. The app uses only companies that say they do not collect this data.",
    ],
  },
];

export function HelpPage({ topic }: { topic?: string }) {
  const [search, setSearch] = useState("");
  const words = search.toLowerCase().split(/\s+/);
  const found = TOPICS.filter(({ title, text }) => words.every((word) => `${title} ${text.flat().join(" ")}`.replaceAll("**", "").toLowerCase().includes(word)));
  const at = Math.max(0, TOPICS.findIndex(({ id }) => id === topic));
  const { id, title, hint, text, go } = TOPICS[at];
  const [before, after] = [TOPICS[at - 1], TOPICS[at + 1]];
  const heading = useRef<HTMLHeadingElement>(null);
  const first = useRef(true);
  useEffect(() => {
    if (!first.current) heading.current?.focus({ preventScroll: true }); // so that a screen reader reads the new topic
    first.current = false;
    window.scrollTo(0, 0);
  }, [id]);

  return (
    <main className="page help">
      <header>
        <strong>IntroSynth</strong>
        <span className="quiet">{SUBTITLE}</span>
      </header>
      <nav aria-label="Help topics">
        <h1>Help</h1>
        <input type="search" placeholder="Search in the help" aria-label="Search in the help" data-tip="Show only topics with these words" value={search} onChange={(event) => setSearch(event.target.value)} />
        {found.map((one) => (
          <a key={one.id} href={`#/help/${one.id}`} aria-current={one.id === id ? "page" : undefined} data-tip={one.hint}>
            {one.title}
          </a>
        ))}
        {found.length === 0 && <p className="quiet">Nothing was found. Try another word.</p>}
      </nav>
      <section className="panel">
        <h2 ref={heading} tabIndex={-1}>{title}</h2>
        <p className="quiet">{hint}</p>
        {text.map((part, i) => (typeof part === "string" ? <p key={i}><Words text={part} /></p> : <ul key={i}>{part.map((line, k) => <li key={k}><Words text={line} /></li>)}</ul>))}
        {go && <p><a className="button" href={go[0]} data-tip="Leave the guide and open this page">{go[1]}</a></p>}
        <div className="row steps">
          {before && <a className="button" href={`#/help/${before.id}`} data-tip={before.hint}>← {before.title}</a>}
          {after && <a className="button push" href={`#/help/${after.id}`} data-tip={after.hint}>Next: {after.title} →</a>}
        </div>
      </section>
    </main>
  );
}

function Words({ text }: { text: string }) {
  return text.split("**").map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : <Fragment key={i}>{part}</Fragment>));
}
