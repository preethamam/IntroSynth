# Requirements: IntroSynth v2

## 1. Goal

A lightweight app with a graphical interface that turns a folder of research papers into a well-written, correctly cited draft introduction, ready to paste into LaTeX or Word.

v2 must fix three problems in v1:

1. **Extraction:** introduction extraction was about 86% accurate, and some text was missing.
2. **Citations:** references were attached to the wrong sentences.
3. **Ease of use:** v1 needs a terminal and Python knowledge.

**Success means:** a user with no programming experience can go from a folder of 50 PDFs to a cited draft without opening a terminal.

## 2. Users

- The author, lab members, and anyone in academia and research, from beginners to professors.
- Most are not comfortable with Python or a terminal.
- Most do not have a powerful GPU.
- Platforms: Windows, macOS and Linux.

## 3. The app

- **Type:** a desktop app with its own window. It runs on the user's computer and does not open in the web browser.
- **Project size:** designed for up to 500 papers per project. A user can have many projects on different subjects.

### Workflow

1. Open a folder of PDFs on one subject.
2. Extract the introduction from each paper.
3. Review any papers flagged as doubtful.
4. Write a prompt that describes the introduction wanted.
5. Generate several draft introductions that follow the prompt, with correct citations.
6. Tune a draft with further prompts until it is right.
7. Optionally combine drafts from several subjects into 1 to N final introductions.
8. Edit the chosen draft, check its citations, and export it.

### Screens

| Screen                     | What the user sees and does                                    |
| -------------------------- | -------------------------------------------------------------- |
| Navigation bar             | Open projects and import folders of papers                     |
| Paper viewer               | Read individual PDFs                                           |
| Statistics and metadata    | See the metadata and extraction status of every paper          |
| Extraction                 | Start extraction, follow a progress bar, review flagged papers |
| Draft synthesis            | Write prompts, then read, tune and edit drafts                 |
| Final drafts               | Compare the 1 to N final introductions                         |
| Citation review and export | Check each citation against its source, then export            |

## 4. Requirements for v2.0

### Most important: original text and right citations

These rules apply to every draft and every version of it, whether an online model or the offline mode wrote it. No other requirement, setting or prompt can weaken them.

- **Original sentences.** Every sentence is newly written from an understanding of several papers. Never copy a sentence or a passage from a source, and never only swap words or change their order (patchwriting). Names, fixed technical terms and formulas may stay as they are.
- **Direct and formal.** A sentence that is written anew names who or what acts, prefers the active voice, is about as long as the old one and keeps the standard terms, such as "generative adversarial networks" or "crack". A detour is not a better sentence. If no good wording is far enough from the source, show the sentence to the user instead.
- **Free of plagiarism.** Ideas, findings and numbers from a source always carry its citation. New wording alone is not enough.
- **Right citations.** Each citation points to a work that supports the sentence. Never invent a work, and never cite on a guess.
- **Checked, not assumed.** Compare every draft with all introductions of the project, for copied passages and for sentences that stay too close to a source. Rewrite such passages and check them again. Show the user what is left; never hide it.
- **Tested before release.** A way of writing drafts is offered only after a test on real papers shows no copied passages and correct citations.
- **Honest.** The app can compare only with the texts that it has. Tell the user this, and recommend a plagiarism check of the final text by their university or journal.
- **A tool for thinking, not for plagiarism.** The README of version 2.0.0 must say, near its top, that IntroSynth was designed for brainstorming and developing ideas, not for plagiarism, and that it does not replace the thinking of the author. The app supports this by useful features, such as fields for the user's own ideas and questions to think about. It does not lecture: texts that tell users how to behave put them off.

### Extraction

- Handle single-column and double-column layouts, unusual title pages, and scanned papers.
- Correctly extract at least 98% of introductions on a hand-checked test set. "Correct" means the full introduction, with no missing text and no text from other sections.
- Flag doubtful extractions for the user to review. Never fail silently.
- Use fast text extraction first, and a vision language model (VLM) only for pages that need it.
- Work without a GPU. The VLM can run locally or online.
- Let the user choose how papers are read:
  - **Automatic** (default): the app picks the best option for the user's computer.
  - **Best accuracy:** PaddleOCR-VL for every page.
  - **Faster:** Docling, with PaddleOCR-VL only for scanned papers.
- Process papers in parallel. Target: 50 papers in 5 to 10 minutes.

### Citations

- Give every reference an ID that is unique across the whole project. v1 reused IDs such as `b0` in every paper, which mixed up references.
- Merge entries for the same work when several papers cite it.
- Cite both the collected papers and the works they cite, and label the two kinds separately.
- Check every citation against its source text. Show the user any that are not supported.
- Offer two modes: **tight** (remove unsupported citations) and **flexible** (keep them, but mark them).
- Build an accurate BibTeX bibliography, using online lookup. Never invent reference details.

### Drafting

- Produce 3 to 5 versions per run, with an adjustable length (default 1,500 to 2,500 words).
- Write coherent, natural academic prose that matches the style of the author's five or samples published papers.
- Offer an offline mode that needs no online model, no API key and no payment, and sends nothing over the internet. It uses only free, open-source tools, such as classical language processing or a small open model on the user's computer. It must write original sentences with right citations, like the online models. It must not put together sentences copied from the papers.
- The user chooses in the app who writes: an online model, or a model on this computer. The local model must read long texts, is downloaded by the app after one click, and is chosen by a test on real papers. The tests left Qwen3.8 27B and, for ordinary graphics cards, Gemma 4 E4B, which writes part by part; encoder-decoder models such as LongT5 and LED copied sentences and cited nothing. Sentence transformers help to find and check sentences; they and BERT cannot write text themselves.
- Let the user edit drafts. Save the edits and take them into account in later generations.
- Process several folders in one run.

### Prompt-guided synthesis

- After extraction, collect the information from all the papers in the project (for example, 50) and send it to the LLM API together with the user's prompt.
- Let the user describe the introduction in their own words, such as the topic, research gap, contributions, emphasis, structure, tone and length.
- Synthesize across the papers: group related work, compare findings and lead to the research gap. Do not summarise the papers one by one.
- Let the user tune a draft with follow-up prompts, such as "shorten the second paragraph" or "say more about GAN methods", for the whole draft or a selected part.
- Keep each version with the prompt that produced it, so that the user can compare versions and go back.
- Provide a default prompt that works without changes, and let the user save and reuse prompts.
- Use only information from the papers and the user's prompt. The citation rules above apply to every version, including tuned ones, and a prompt cannot turn them off.
- Show an estimated cost before each tuning request, as for a full run.
- Let the user set a separate spending limit for tuning. Tuning does not count towards the $3 to $5 limit for a run.

### Models, cost and privacy

- Connect to online models through OpenRouter.
- Cost at most $3 to $5 **in total** for a run of 3 to 5 versions.
- Show an estimated cost before each run.
- Prefer local processing. Sending paper text online is allowed when it improves quality.
- Keep API keys out of project files and Git.

### Projects and export

- Save projects and reopen them later.
- Export to LaTeX (`.tex` with `.bib`) and Word (`.docx`) with a complete bibliography, both in the IEEE style.

### Other

- Start without a terminal. Docker is optional, for experts only.
- Keep the PowerShell launchers for expert users.
- English papers only.
- Use only free components whose licences suit the way the app will be shared.

## 5. Not in v2.0

Planned for later versions:

- Input from DOCX, BibTeX, DOI or Zotero
- Direct connections to other AI providers
- Export to Markdown and PDF
- A wide choice of citation styles

Not planned:

- A hosted website or user accounts
- Papers in languages other than English

## 6. Schedule

Target: a working v2.0 in 3 to 4 weeks, built in small milestones.

## 7. Test material

- Four folders with 148 papers in total, already processed by v1.
- Six v1 drafts with acceptable text but wrong citations.
- Five published papers as style references.

File locations are in `docs/local/TEST-MATERIAL.md`, which is not tracked by Git. Never commit papers to the repository.

Check first: in v1's results, 12 introductions are under 1,500 characters and 14 have no citations.

## 8. Open questions

- Which GUI framework should the app use?
- Which online VLM should be offered? PaddleOCR-VL is the local one.
- How will users without Python install and start the app?
- Can the 5 to 10 minute target be met on a computer without a GPU, especially for scanned papers?
- What licence should this project have? v1 uses PyMuPDF, which is AGPL or commercial.
