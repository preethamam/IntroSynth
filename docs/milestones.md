# Milestones: IntroSynth v2

Progress towards v2.0. The full scope is in [requirements.md](requirements.md).

**Now:** Milestones 5 and 7 are in progress: the drafts are being rated, and the release is being prepared. Last updated: 2026-12-30.

| # | Milestone         | Status      |
| - | ----------------- | ----------- |
| 1 | Extraction test   | Done        |
| 2 | Extraction engine | Done        |
| 3 | References        | Done        |
| 4 | First GUI         | Done        |
| 5 | Drafting          | In progress |
| 6 | Edit and export   | Done        |
| 7 | Release           | In progress |

## 1. Extraction test

Find the best tool for reading introductions from PDFs.

- [X] Choose 20 test papers, including theses, scans and unusual layouts
- [X] Set up Docling, GROBID, PaddleOCR-VL and OvisOCR3
- [X] Write the scoring program
- [X] Time the tools with and without a GPU
- [X] Write rules that remove captions, tables, contact details and page headers
- [X] Write rules for missing or misplaced "Introduction" headings
- [X] Compare the tools on the first 10 checked papers
- [X] Choose the tools: PaddleOCR-VL, plus Docling for computers without a GPU
- [X] Check all 20 introductions by hand
- [X] Score all 20 papers (PaddleOCR-VL passes 20 of 20 after rule fixes)
- [X] Test the rules on 20 papers that were not used to write them (PaddleOCR-VL passed 17 of 20, and 20 of 20 after rule fixes)
- [X] Document the results in [extraction-results.md](extraction-results.md)

## 2. Extraction engine

Turn the test scripts into a reliable part of the app.

- [X] Extract full introductions from a folder of PDFs
- [X] Offer the Automatic, Best accuracy and Faster choices
- [X] Check the VLM's words against the text stored in the PDF, to catch invented words
- [X] Flag doubtful papers for review
- [X] Process papers in parallel (target: 50 papers in 5 to 10 minutes; about 8 minutes on one GPU)
- [X] Use every GPU, or 80% of the processor threads when there is no GPU
- [X] Run on a folder of 66 papers (58 ok, 8 to review, 0 failed)
- [X] Check 17 of those papers by hand (16 correct, including all 10 picked at random from those marked ok; the other one was flagged and is now fixed)

## 3. References

Fix the wrong citations in v1.

- [X] Read the reference list of every paper, including scans
- [X] Give every reference an ID that is unique across the project
- [X] Merge duplicate references (3,180 references in 66 papers are 1,971 different works)
- [X] Complete reference details by online lookup (found for 991 of the 1,140 works that the introductions cite)
- [X] Link each sentence to the works it cites (citations in 1,342 places, 14 marked for checking)
- [X] Check a sample of 20 citations by hand (all 20 correct)
- [X] Settle unclear citations with the links in the PDF, the names and the abstracts (1 of the 14 is left for the user)

How it works: [references.md](references.md)

## 4. First GUI

- [X] Open a folder of papers and follow the progress
- [X] Review introductions beside the PDF
- [X] Settings: optional email for Crossref, processor use and graphics cards
- [X] Check the seven papers marked for review in the app (5 correct, 2 with a few stray words, which the app had pointed out)
- [X] Try a basic installer
- [X] Install PaddleOCR-VL and Docling automatically on the first start (Windows)
- [X] Give the app its own window instead of a browser tab (tested on Windows)
- [X] Add a left pane with the projects, archive, trash and lists, a project table, and a light and dark look
- [X] Make the project page an editor: papers and outline, PDF, introduction, with movable dividers
- [X] Add a guide inside the app (Help button)
- [X] Extend the guide for new users: a first project step by step, pictures, common questions, and a video with voice and captions that plays without the internet
- [X] Explain every button, field and column with a tooltip, and every page and field with a short grey text

How to use it: [app.md](app.md)

## 5. Drafting

- [X] Collect the introductions with project-wide citation IDs as the material for the model
- [X] Save an OpenRouter key safely and list the models with their prices
- [X] Show the estimated cost before each run (four drafts from 66 papers: about US$ 2.30)
- [X] Rank the models by quality and by the cost of the run, with a few first choices, an option to show the others, and a breakdown of the cost
- [X] Write drafts with the chosen model through OpenRouter
- [X] Add a **Drafts** list above the papers. A draft opens in the editor
- [X] Remove invented citations and point out copied passages
- [X] Try it with real models
- [X] Show the cited paper's PDF beside the draft when a citation is clicked, to check each claim against its source
- [X] Keep the versions of each draft, to compare them and go back
- [ ] Generate 3 to 5 drafts from the papers and the user's prompt, for at most $3 to $5 in total
- [X] Tune drafts with follow-up prompts in a box below the draft, with a separate spending limit (tested with the two models on this computer and with two online models)
- [ ] Test the best models on the task itself: the same papers for each, scored on correct citations, coverage and writing. Show this score in the app
- [X] Match the author's writing style: the app describes it from the author's own papers, on this computer, and only this description goes to the model. In test drafts, sentence length, “we” and spelling followed it mostly; Gemma 4 E4B still used too many linking words
- [X] Keep only the strongest citations behind each claim, by itself or with a limit that the user chooses, also for finished drafts (two test drafts: from up to 6 works behind a claim to 3 at most, and from 27 and 28 cited works to 18)
- [X] Check every citation against its source, correct what the source does not support, and show what is still in doubt (in a test with 152 citations marked by hand, 16 of 17 wrong ones found and 17 of 107 right ones doubted)
- [X] **Very important:** find sentences that copy a source or stay too close to it, have them rewritten and check again
- [X] **Very important:** test the rewriting with real models (14 introductions: 77 of about 820 sentences were too close to a source, 21 after the rewriting; all citations and numbers kept)
- [ ] **Very important:** get the sentences that are still too close down to as near to none as possible
  - [X] With the models on this computer: several proposals for each sentence, the reason for each refusal, and a check that the meaning, the numbers and the place of every citation stay. Of 97 close sentences from the 14 introductions, 11 are left with Gemma 4 E4B and 4 with Qwen3.8 27B. Read by hand, about 7 of the rewritten sentences of each model still changed a detail, so the app shows the old wording below each
  - [X] Test the same with an online model (paid): Claude Opus 5.6 left 1 of 20 sentences, for US$ 0.16
  - [X] Colour the sentences that are still too close, from yellow to red, and offer other wordings in several tones
  - [X] Compare 52 new sentences by three models with the old ones by hand. 25 were accepted. Most of the others were roundabout or had lost a standard term
  - [X] Make new sentences direct, formal and brief, and keep the standard terms. This leaves more sentences too close, because fewer wordings are allowed: 31 of the 97 with Gemma 4 E4B, and 5 of the 20 reviewed ones with Qwen3.8 27B
  - [X] Test the new rules with an online model (paid): Claude Opus 5.6 left 1 of 20 sentences again, for US$ 0.18
  - [ ] Review these new sentences by hand
- [X] Write drafts offline and free, with a model on this computer instead of an online one
  - [X] Compare free models. The encoder-decoder models for long texts (LED, LongT5, PRIMERA) copied sentences and cited nothing, so they are out. Of eight open language models, only Qwen3.8 27B was good enough: with 15 and 66 papers, 37 of 45 checked citations right, 4 partly, 4 wrong, and no copied sentence left
  - [X] A model for ordinary computers, with less than 16 GB of graphics memory: Gemma 4 E4B, about 5 GB. It writes part by part, each part with a fixed task and from only the papers it needs, and a part that repeats earlier text is written again. After the citation check, 37 of 46 citations from two sets of papers were right, 7 partly and 2 wrong; the app had pointed out both wrong ones
- [ ] **Very important:** confirm the quality of the offline drafts: no copied text, no wrong citation left unmarked in a new test, and a rating of the introductions by hand
- [X] Let the user choose on the **New drafts** page who writes: an online model, or a model on this computer. The app downloads the local model after one click

## 6. Edit and export

- [X] Edit drafts and save the changes as a version. Citations can be moved, deleted and added, but never lead to a wrong work, and new sentences are compared with the papers
- [X] Export to LaTeX (`.tex` with `.bib`) and Word (`.docx`) in the IEEE style (tested with 2,078 works in Microsoft Word and with the LaTeX program Tectonic)
- [X] Try an exported file with pdfLaTeX, and look at the Word file (both checked by hand and good)
- [X] Review citations: go through the citations of a draft one by one, compare each with its source and mark it as right or wrong. A mark stays in later versions until its sentence changes

## 7. Release

- [X] Combine drafts from several subjects: a new project with the papers behind one draft of each project, or with all ready papers. In a test with two real projects, all 2,279 citations still led to the same work
- [ ] Build installers for Windows, macOS and Linux, and test the app's window on each
- [ ] Install PaddleOCR-VL automatically on macOS and Linux too
- [X] Update the app from inside (tested with an installed copy and a made-up release on the same computer; still to try with the first real release): show "A new version of IntroSynth is available" with a button that downloads the setup file to a temporary folder, checks that it is genuine and complete, installs it and opens the app again. Never during a run or with unsaved changes. Optional setting: update silently
- [ ] Before each release, test new versions of PaddleOCR-VL and Docling: automatic tests, the 40 checked papers and the installed app. Take them only if the results are at least as good
- [ ] Test accuracy on at least 100 papers (target: 98%)
- [ ] Record the final tutorial video, which shows everything that the finished app can do, including editing and export. Use it in the guide and in the README ([steps](app.md#make-the-video-again))
- [X] **Most important for the README:** say near the top that IntroSynth is for brainstorming ideas, not for plagiarism, and does not replace human thinking ([requirement](requirements.md#most-important-original-text-and-right-citations))
- [X] Support the user's own thinking in the app by useful features, not by reminders: fields for the gap and the main argument, questions to think about, and a list of what is still open at the export
- [ ] Change the version from `2.0.0.dev0` to `2.0.0` in `assimilator/__init__.py`, then build the setup file. Settings shows this number, and the updates compare it with the tag of the release
- [ ] Release `v2.0.0`
