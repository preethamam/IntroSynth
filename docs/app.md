# IntroSynth: cited introductions from your research papers

IntroSynth is a desktop app. It runs on your own computer, in its own window. Your papers stay where they are.

## Start it

### With the installer (Windows)

1. Run the setup file. It needs no administrator rights. Windows may warn about an unknown publisher, because the file is not signed: choose **More info**, then **Run anyway**.
2. Start **IntroSynth** from the Start menu.
3. Wait until the app is ready. On the first start it installs its two reading tools, PaddleOCR-VL and Docling, by itself. This takes about 15 minutes, or longer with a slow internet connection, and needs 17 GB of free disk space. You can already make a project meanwhile.

If the installation is interrupted, it continues the next time you start the app. If papers can't be read later, press **Repair** on the Settings page.

To close the app, close its window. If papers are being processed, it asks first; finished papers are kept. If you start the app twice, the open window comes to the front.

The window uses the Microsoft Edge WebView2 Runtime, which is part of Windows 11. If a Windows 10 computer does not have it, the setup file installs it. If that fails, the app opens in your browser instead, with a **Quit** button in the left pane.

Uninstalling removes the app and the reading tools. Your projects stay.

When there is a new version, a line above the page says so. **Update** downloads its setup file to a temporary folder while you go on working. **Install and restart** then closes the app, installs the new version and opens it again. This is not possible while the app is reading papers or writing, or while a text has unsaved changes. The app takes only a file from the [releases of this project](https://github.com/preethamam/IntroSynth/releases) whose checksum is the one that GitHub gives for it, and compares it again just before the installation. The setup file is not signed, so this does not protect you if someone takes over the GitHub account of the project.

There is no finished setup file for download yet. To build one, you need Python 3.11 or newer, [Node.js](https://nodejs.org) and [Inno Setup 6](https://jrsoftware.org/isdl.php):

```
python scripts/build_web.py
python scripts/build_installer.py
```

### From the code

You need Python 3.11 or newer and [Node.js](https://nodejs.org).

```
pip install -e .
python scripts/build_web.py
python -m introsynth app
```

Run the first two commands only once, or after an update of the code. `python -m introsynth app --browser` opens the app in the browser instead, which helps when you work on the pages. On Linux, the window needs GTK or Qt; see [pywebview](https://pywebview.flowrl.com/guide/installation.html).

## Learn it

**Help** in the app (the question mark at the bottom left, or the **F1** key) is a detailed guide for new users: what you need, a first project step by step, the colours and signs, how to describe your paper to a model, how to get an OpenRouter key, common questions and solutions to problems. It has pictures, a search box and a [video](../web/public/guide/tour.mp4) that shows the whole app in under five minutes, with captions. Everything works without the internet. This page is a shorter version.

## Use it

1. **Make a project.** Choose a folder of PDFs on one topic. Files in subfolders are not used.
2. **Start.** The app reads the introductions, links the citations and looks up the reference details. You can review finished papers meanwhile. **Stop** keeps everything that is finished.
3. **Review.** The PDF is in the middle and the introduction on the right.
   - **Looks right** accepts the paper and opens the next one.
   - The arrows above the text go to the previous and the next paper. They also show the papers that you have just settled, so you can correct a mistake. **Undo “Looks right”** takes your approval back.
   - **Edit** lets you correct the text. **Undo my edits** goes back to the extracted text.
   - **Leave out** keeps the paper out of the drafts.
   - Click a citation to see the works that it cites. **Change** lets you pick others.
   - If a citation is unclear, the app first looks for evidence itself: the links in the PDF, the names, and the abstracts online. What it settled is listed under **References cited**, with the reason.
   - An amber citation could still not be linked with certainty. Click it, or **Show** above the text, tick the right references and press **Save choice**. If the list has no fitting reference, press **None of these**.
   - **References cited** lists every reference of the introduction. Click a citation there to see it in the text.
   - **Removed from the text** lists what the app took out, such as captions and page headers.
4. **Update.** After adding papers to the folder, press **Update** to read only the new ones. Papers that you have reviewed or edited are never read again.

When you start the app again, it opens where you left off: the same page, tab, search and place in the text. Changes to an introduction or a draft that you have not saved yet are kept too.

## Find your way

The pane on the left is always there. In an open project, it is a narrow strip:

- **All projects**, **Archive** and **Trash** show your projects in a table. Click a column title to sort. Tick projects to combine them or to move several at once. The **⋯** button, or the right mouse button, offers **Rename**, **Open the folder with the PDFs**, **Archive** and **Move to trash**.
- **The project that was open last** has its lists of papers below its name.
- **Work in progress** appears near the bottom, whichever page you are on.
- **Settings**.
- **Help** (the question mark, or the F1 key) opens a guide with a search box. Beside it, choose the look: light, the same as the computer, or dark.

The button at the top makes the pane narrow.

Rest the mouse on a button, a field, a citation or a column title to see what it does. With the keyboard, go there with the **Tab** key. **Esc** hides the tip.

An open project looks like an editor:

- **At the top:** the button that reads new papers, the project's name, and buttons to show the PDF only, the PDF and the text, or the text only.
- **On the left:** all papers in their lists, and the outline of the open introduction. **Overview** shows the reading mode and a table of all papers.
- **In the middle:** the PDF.
- **On the right:** the introduction with its tools.

Drag the lines between the parts to change their width.

A project in the trash stays there until you choose **Delete forever**. This deletes your reviews, edits and choices, but never your PDF files.

## Drafts

You choose who writes the drafts:

- **Online model:** a model on the internet, through [OpenRouter](https://openrouter.ai), which you pay directly. You need an OpenRouter key.
- **Model on this computer:** free and without the internet. It needs Windows and NVIDIA graphics cards. You can keep the models on another drive. The app starts the model several times if there is room, so that several drafts are written at the same time. It was tested on four cards of 20 GB. There are two models, both under the Apache 2.0 licence:
  - **Gemma 4 E4B:** a download of 5 GB and about 5 GB of graphics memory for 15 papers. It writes part by part, because small models repeat themselves in a long text. It can't read very many papers at once: 65 were too many.
  - **Qwen3.8 27B:** a download of 17 GB and about 21 GB of graphics memory, on one card or several together.

1. Press **New drafts**, above the list of papers, and describe your topic, your contributions and what to stress. If you like, also name the gap that you see and your main argument: the draft then leads to your point.
   - **Learn my writing style** reads a folder with papers that you wrote and describes your style in a few sentences: sentence length, passive voice, linking words, spelling and so on. You can change the description, and it serves for all projects. This happens on your computer. A model gets only the description, never your papers, so a draft can't repeat your old sentences.
2. Choose the number of drafts, their length and how many citations a claim may have, then who writes. For online models, the app ranks the models by quality and cost and shows what the run will cost. The quality is the general Intelligence Index of [Artificial Analysis](https://artificialanalysis.ai), as published by OpenRouter.
3. Press **Write**. Nothing is sent or paid before that. For an online model, the app sends the introductions of the papers that are ready, their reference details and your request, never the PDFs.
4. Read the drafts in the list **Drafts**. **Stop** ends the run; what is written so far is kept. An online model must be paid for it.
5. Click a citation to see what your papers say about that work, with the PDF beside the draft. A draft opens with its text only, and **Draft**, above the text, goes back to that.
6. Press **Review citations** to go through all citations one by one.

**Issues**, above the text, lists invented works, citations in a form that the app can't check, citations that may not fit their sentence, and sentences that are too close to a paper. They are at the top, under **To fix**, one row for each sentence in the order of the text. Click a row to see what to do: **Edit** opens the text with the sentence selected, **Choose other words** offers other wordings, and **Keep as it is** settles a point, also in later versions. Only copied words and citations that you marked as wrong can't be kept. **Already settled**, below, has what the app corrected or reworded by itself and what you kept.

The app compares every sentence with the introductions of your papers: 8 or more equal words in a row, and sentences in which only some words were swapped or moved. The model proposes three new versions of each such sentence. The app takes one only if it is further from the paper, keeps every number and has each citation behind its own claim, and if the model judges that it still says the same. An online model gets two rounds, and the cost is part of the estimate. A model on your computer costs nothing and gets six. New sentences should be direct, formal and about as long as the old ones. Standard terms keep their names: the app refuses a sentence that drops an abbreviation such as GAN or the main word of your papers, such as "crack". The small model compares each new sentence with the old one twice, once in each direction, because it overlooks changes more often. Below each rewritten sentence, the list shows how it read before, so that you can compare the two: small models sometimes change a detail, and no automatic check finds every case. Sentences that are still too close keep their wording. They are listed and coloured in the text, and you can choose another wording for them. Mostly these are short statements with many technical terms, for which every other wording would have changed the meaning. The app knows only your papers, so have the final text checked with the plagiarism service of your university or journal.

**Colours in the text** show how close a sentence is to a paper: yellow is a little close, orange is close, and red is very close or copied. Green sentences were too close and have been reworded. Rest the mouse on a coloured sentence, or click it, to see what the paper says and to read the sentence in four tones: **Rephrased**, **Formal**, **Friendlier** and **Shorter**. **Use this** puts it into the text. The app offers a wording only if it keeps the numbers and citations, says the same in the judgement of the model and is not close to a paper. If the sentence itself is close, often because of its technical terms, a wording may be a little close too, and is marked. So a tone can be missing, and the box says why. With a model on this computer, the app fills in missing tones by itself, for the newest draft when a project is opened and for each draft that you open, once, and stops at once when you start something else. **Look for missing tones** tries again. A wording can be read as soon as it has passed the check for originality; **Use this** works when its meaning has been checked too. In a small test with four sentences on four graphics cards, Qwen3.8 27B had 14 of the 16 wordings ready to read after about 30 seconds and finished after about 70. Some changed a detail, such as “precision” for “fidelity”, so read a wording before you use it. The new sentence is saved as your own version, and the same box takes you back. A new draft by an online model without a model on this computer brings its wordings with it. For older drafts and your own sentences, **Suggest other wordings** looks for them. In a small test with 97 sentences that were too close, 11 were left after the rewriting by Gemma 4 E4B and 4 by Qwen3.8 27B. Of 20 sentences, Claude Opus 5.6 left 1.

The line at the bottom of the window shows what the app is doing and for how long, the numbers of the project and of the open text, whether your changes are saved, and how busy the computer is.

**Questions to think about**, below the text, name points that the draft leaves open, for example where two papers disagree. The model can be wrong about your papers, so look at the works that a question names. You can turn the questions off before the run; **Find questions** looks for them later.

A model on this computer looks for other wordings and questions free of charge, also for online drafts. Otherwise the online model does it, and the cost is part of the estimate or on the button. What you ask for later counts towards the limit for the changes of one draft.

The app also compares every citation with what the papers of the project say about the cited work: the introduction of the work itself, if it is one of your papers, and the sentences that cite it. If the evidence does not support the sentence, the model corrects the sentence or takes out the citation, and the app checks the new sentence again. A correction can't add works or numbers. What is still in doubt is listed with the reason. In a test with 152 citations marked by hand, Gemma 4 E4B found 16 of 17 wrong citations and doubted 17 of 107 right ones. So the check can miss a wrong citation: compare important sentences with their sources yourself.

A model on this computer does this check free of charge, also for online drafts, if one is downloaded. Otherwise the online model does it, and the cost is part of the estimate.

### Combine several subjects

For an introduction that joins two or more subjects, tick their projects in **All projects** and press **Combine**. For each project, choose all ready papers or only the papers behind one of its drafts, which are those that support its citations. You get a new project, in which **New drafts** writes one to five introductions that bring the subjects together. The text is written from the papers, never from the earlier drafts, so all checks work as usual.

The new project holds copies: your reviews, edits and chosen references come along, and works that several projects know are merged. Every work gets a new ID, so a citation can't lead to a work of the wrong subject. The other projects stay as they are, and later changes there do not come along. The PDFs stay in their folders. The names of the subjects are part of what the model gets.

### How many citations

Models like to put many citations behind one sentence. With **Only the strongest (automatic)**, the app keeps the works that fit a claim best, usually one or two and at most three. You can also choose at most 1, 2 or 3, or **All that fit**.

The app scores each work by what your papers say about it: how near this is to the claim in meaning and in words. A work that is nearly as strong as the strongest stays. Works that did not pass the citation check go first, and a paper that only repeats another work's finding counts a little less. At least one citation always stays. In a test with 152 citations marked by hand, the score put a right citation above a wrong one in 86 of 100 comparisons. So a good work can go too: earlier versions stay, and **Edit** puts a citation back.

**Fewer citations**, above a finished draft, does the same in a new version. It also looks at the whole text: a work that is cited in more than two places gives some of them to other papers of the project that say the same. For each new source, the smallest downloaded model must name the sentence in the other paper that states the claim, and **Issues** shows it to you. A third place stays only if no other paper says it. A sentence that its source does not support, and no other paper either, loses the citation and is listed as **No source**. New drafts get the same treatment. It is free, takes about half a minute and changes no words. Without a downloaded model, only works in the same brackets can take a place. **Issues** tells you if a work is still cited in more than three sentences, or if a sentence speaks of several papers but cites fewer. Citations that you marked as right stay. When you ask the model for a change, the app keeps all citations of the new sentences, because you may have asked for more.

### Review the citations

**Review citations**, above the text, opens the first citation that you have not checked yet. The sentence is marked in the draft, and below it you see what your papers say about the cited work, with the PDF beside it. If the app has a doubt about this citation, it says why.

Press **Right** or **Wrong**, and the next citation opens. **Previous** and **Next** move without a mark. A second click on a mark takes it away. You can stop at any time: the button shows how many are done, and goes on from there.

In the text, checked citations have a ✓ or a ✗. The wrong ones are listed in **Issues**, so that you can correct them with **Edit**. Your mark takes the place of the app's doubt.

A mark belongs to a sentence and a cited work. It also holds in the other versions of the draft, as long as the sentence is the same. When you or a model change the sentence, its citations must be checked again. **Export** tells you how many citations you have not checked.

### Change a draft

The box below a draft makes a new version of it:

1. To change only a part, select it in the text. Otherwise the request is about the whole draft.
2. Write what should be different, for example "Shorten the second paragraph".
3. Choose the model. The app shows what the change will cost; a model on this computer is free.
4. Press **Make a new version**.

The model gives only the changed paragraphs or the text for the selected sentences, and the app puts them into the draft. So everything else stays word for word the same. The earlier version stays too: the list above the text opens every version with its request, and **Changes** shows what is different. In this list, the bin beside a version deletes it, and **Delete all versions** deletes the whole draft.

The app checks the citations and the originality of every new sentence, and no request can turn this off. A passage that had citations must keep at least one. New sentences that still copy a paper after the rewriting are left out, also if you ask for a quotation. If sentences have lost their citation, they are listed.

A model on this computer first plans which paragraphs to change, and reads at most six papers for each. In small tests with a draft of about 800 words, a change took between 10 seconds and 3 minutes. With online models, three changes of a draft of about 370 words took 21 to 23 seconds each and cost US$ 0.005 to 0.015, much less than the estimates of US$ 0.10 to 0.20.

### Edit a draft yourself

**Edit**, above the text, lets you type in a draft. **Save changes** makes a new version; the one by the model stays. When you edit your own version again, it is saved in place, unless another version was made from it.

While you edit, citations have the numbers that the draft shows, such as [3]. You can move, delete and repeat them. **Add a citation** lists your papers and the works that they cite, and puts the chosen one at the cursor. A number that belongs to no work is refused, so that no citation can lead to a wrong work. Numbers in brackets that are not citations need a `\` in front.

After you save, the app compares your new sentences with the introductions of your papers and lists those that are too close to one. In a test with 26 papers this took 24 seconds, in the background. The app never changes your words, and it does not judge whether a citation that you add fits. A later change by a model starts from your text.

### Use the text

**Export**, above the text, saves the open version in a folder of your choice. The app asks before it replaces a file.

- **Word:** a `.docx` file with the text, the citations and the references in the IEEE style. The references are a numbered list, and the citations are Word's own cross-references to it. After you add or move a reference, press Ctrl+A and F9, and Word counts them again. Simple formulas become Word formulas. Others stay as LaTeX, and the app says how many.
- **LaTeX:** a `.tex` file and a `.bib` file, for BibTeX with the style IEEEtran.

The references have only what the online databases know. A work that was not found there is given as one of your papers prints it, and the app names its number after the export, so that you can complete it. Nothing is made up.

The export was tested with all 2,078 works of a real project: Microsoft Word opened the file and updated every number, and the LaTeX file became a PDF with Tectonic. An exported draft was also compiled with pdfLaTeX.

You can also copy the text and paste it into your document. **References** above the text shows the list of the cited works, with the same numbers.

## Lists of papers

| List | Meaning |
|---|---|
| To review | The app has a doubt about the text or a citation, which is shown above the text and in the overview |
| Ready | No doubts, or accepted by you |
| Failed | No introduction was found. You can paste it in with **Edit** |
| Left out | Not used for drafts |

## Settings

Changes are saved automatically and apply to all projects.

- **Email for Crossref** (optional): Crossref answers faster if it has a contact address. The address goes only to Crossref.
- **Processor use:** 80% unless you change it.
- **Highest cost of one run:** the app does not start a run whose estimated cost is higher.
- **Highest cost of changing one draft:** the limit for the changes in the box below a draft, US$ 2 unless you change it. It is separate from the limit for a run, and deleted versions count too.
- **Models on this computer:** download them, delete them, or choose a folder on another drive before the download.
- **OpenRouter key:** needed only for online models. It is kept in the password store of your computer (on Windows: Credential Manager), not in a file.
- **Citations for each claim:** the choice for new drafts, [only the strongest](#how-many-citations) unless you change it. A project can have its own choice on the **New drafts** page.
- **New versions:** the app tells you about them. It can also install them by itself after you close the app, or not look for them. It asks GitHub once a day and sends nothing about you.
- **Graphics cards:** all cards with enough free memory are used unless you untick them.

## Where things are kept

Projects and settings are in `%APPDATA%\IntroSynth` on Windows, `~/Library/Application Support/IntroSynth` on macOS and `~/.config/IntroSynth` on Linux. Each project is one file, and the folder of PDFs is never changed. The reading tools and their models are in `%LOCALAPPDATA%\IntroSynth\reader` on Windows.

Only your own computer can reach the app, and only through the address that it opens.

## Make the video again

The video and the pictures of the guide (`web/public/guide/`) are recorded from the real app by the scripts in `scripts/guide_video/`. After a change that they show, record them again:

1. Make a folder for the work, and in it a Python environment with `playwright`, `kokoro-onnx`, `soundfile`, `imageio-ffmpeg` and `pillow`. Put the speech model [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) there as `kokoro.onnx` and `voices.bin`. You also need the model Gemma 4 E4B.
2. Make the PDFs of the sample papers with `python sample_papers.py "D:\Papers\Bridge cracks"`.
3. Change the words or the steps in `tour.py`, then run `python record.py voice <work folder>`.
4. Start the app with `python demo_app.py <empty folder> <settings.json>`. It has its own projects and settings, and can't see your key. Leave its window open and don't touch it.
5. Run `python record.py tour <work folder>`, then `python record.py edit <work folder> web/public/guide/tour.mp4`.
6. Look at the video and the pictures. They must not show private names, folders or keys.

`tour.py` does not show these features yet. The final video must show them too:

- combining two projects (**All projects**, tick, **Combine**) and a draft that joins both subjects
- the **+** button beside **New drafts**, and the list titles and letters in the left pane
- **Fewer citations**, and the view **Changes** with the crossed-out citations
- **Review citations**, the colours with other wordings, and the questions to think about
- **Edit**, and the export to Word and LaTeX
- your writing style, the **Settings** page and updates of the app

The pictures `edit`, `export` and `combine` were taken by hand. Take them again too if these screens change.
