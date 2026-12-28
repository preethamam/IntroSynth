# Milestones: IntroSynth v2

Progress towards v2.0. The full scope is in [REQUIREMENTS.md](REQUIREMENTS.md).

**Now:** Milestone 5, drafting, is in progress. Last updated: 2026-12-27.

| #  | Milestone         | Status      |
| -- | ----------------- | ----------- |
| 1  | Extraction test   | Done        |
| 2  | Extraction engine | Done        |
| 3  | References        | Done        |
| 4  | First GUI         | Done        |
| 5  | Drafting          | In progress |
| 6  | Edit and export   | Not started |
| 7  | Release           | Not started |

## 1. Extraction test

Find the best tool for reading introductions from PDFs.

- [x] Choose 20 test papers, including theses, scans and unusual layouts
- [x] Set up Docling, GROBID, PaddleOCR-VL and OvisOCR3
- [x] Write the scoring program
- [x] Time the tools with and without a GPU
- [x] Write rules that remove captions, tables, contact details and page headers
- [x] Write rules for missing or misplaced "Introduction" headings
- [x] Compare the tools on the first 10 checked papers
- [x] Choose the tools: PaddleOCR-VL, plus Docling for computers without a GPU
- [x] Check all 20 introductions by hand
- [x] Score all 20 papers (PaddleOCR-VL passes 20 of 20 after rule fixes)
- [x] Test the rules on 20 papers that were not used to write them (PaddleOCR-VL passed 17 of 20, and 20 of 20 after rule fixes)
- [x] Document the results in [EXTRACTION-RESULTS.md](EXTRACTION-RESULTS.md)

## 2. Extraction engine

Turn the test scripts into a reliable part of the app.

- [x] Extract full introductions from a folder of PDFs
- [x] Offer the Automatic, Best accuracy and Faster choices
- [x] Check the VLM's words against the text stored in the PDF, to catch invented words
- [x] Flag doubtful papers for review
- [x] Process papers in parallel (target: 50 papers in 5 to 10 minutes; about 8 minutes on one GPU)
- [x] Use every GPU, or 80% of the processor threads when there is no GPU
- [x] Run on a folder of 66 papers (58 ok, 8 to review, 0 failed)
- [x] Check 17 of those papers by hand (16 correct, including all 10 picked at random from those marked ok; the other one was flagged and is now fixed)

## 3. References

Fix the wrong citations in v1.

- [x] Read the reference list of every paper, including scans
- [x] Give every reference an ID that is unique across the project
- [x] Merge duplicate references (3,180 references in 66 papers are 1,971 different works)
- [x] Complete reference details by online lookup (found for 991 of the 1,140 works that the introductions cite)
- [x] Link each sentence to the works it cites (citations in 1,342 places, 14 marked for checking)
- [x] Check a sample of 20 citations by hand (all 20 correct)
- [x] Settle unclear citations with the links in the PDF, the names and the abstracts (1 of the 14 is left for the user)

How it works: [REFERENCES.md](REFERENCES.md)

## 4. First GUI

- [x] Open a folder of papers and follow the progress
- [x] Review introductions beside the PDF
- [x] Settings: optional email for Crossref, processor use and graphics cards
- [x] Check the seven papers marked for review in the app (5 correct, 2 with a few stray words, which the app had pointed out)
- [x] Try a basic installer
- [x] Install PaddleOCR-VL and Docling automatically on the first start (Windows)
- [x] Give the app its own window instead of a browser tab (tested on Windows)
- [x] Add a left pane with the projects, archive, trash and lists, a project table, and a light and dark look
- [x] Make the project page an editor: papers and outline, PDF, introduction, with movable dividers
- [x] Add a guide inside the app (Help button)
- [x] Extend the guide for new users: a first project step by step, pictures, common questions, and a video with voice and captions that plays without the internet
- [x] Explain every button, field and column with a tooltip, and every page and field with a short grey text

How to use it: [APP.md](APP.md)

## 5. Drafting

- [x] Collect the introductions with project-wide citation IDs as the material for the model
- [x] Save an OpenRouter key safely and list the models with their prices
- [x] Show the estimated cost before each run (four drafts from 66 papers: about $2.30)
- [x] Rank the models by quality and by the cost of the run, with a few first choices, an option to show the others, and a breakdown of the cost
- [x] Write drafts with the chosen model through OpenRouter
- [x] Add a **Drafts** list above the papers. A draft opens in the editor
- [x] Remove invented citations and point out copied passages
- [x] Try it with real models
- [x] Show the cited paper's PDF beside the draft when a citation is clicked, to check each claim against its source
- [x] Keep the versions of each draft, to compare them and go back
- [ ] Generate 3 to 5 drafts from the papers and the user's prompt, for at most $3 to $5 in total
- [x] Tune drafts with follow-up prompts in a box below the draft, with a separate spending limit (tested with the two models on this computer and with two online models)
- [ ] Test the best models on the task itself: the same papers for each, scored on correct citations, coverage and writing. Show this score in the app
- [ ] Match the author's writing style
- [x] Check every citation against its source, correct what the source does not support, and show what is still in doubt (in a test with 152 citations marked by hand, 16 of 17 wrong ones found and 17 of 107 right ones doubted)
- [x] **Very important:** find sentences that copy a source or stay too close to it, have them rewritten and check again
- [x] **Very important:** test the rewriting with real models (14 introductions: 77 of about 820 sentences were too close to a source, 21 after the rewriting; all citations and numbers kept)
- [ ] **Very important:** get the sentences that are still too close down to as near to none as possible
- [ ] **Very important:** write drafts offline and free, without an online model: original sentences with right citations, no copied text. 
  - [x] Compare free models. The encoder-decoder models for long texts (LED, LongT5, PRIMERA) copied sentences and cited nothing, so they are out. Of eight open language models, only Qwen3.8 27B was good enough: with 15 and 66 papers, 37 of 45 checked citations right, 4 partly, 4 wrong, and no copied sentence left
  - [x] A model for ordinary computers, with less than 16 GB of graphics memory: Gemma 4 E4B, about 5 GB. It writes part by part, each part with a fixed task and from only the papers it needs, and a part that repeats earlier text is written again. After the citation check, 37 of 46 citations from two sets of papers were right, 7 partly and 2 wrong; the app had pointed out both wrong ones
- [x] Let the user choose on the **New drafts** page who writes: an online model, or a model on this computer. The app downloads the local model after one click

## 6. Edit and export

- [ ] Edit drafts and save the changes
- [ ] Review citations
- [ ] Export to LaTeX (`.tex` with `.bib`) and Word (`.docx`)

## 7. Release

- [ ] Combine drafts from several subjects
- [ ] Build installers for Windows, macOS and Linux, and test the app's window on each
- [ ] Install PaddleOCR-VL automatically on macOS and Linux too
- [ ] Update the app from inside: show "A new version of IntroSynth is available" with a button that downloads the setup file to a temporary folder, checks that it is genuine and complete, installs it and opens the app again. Never during a run or with unsaved changes. Optional setting: update silently
- [ ] Before each release, test new versions of PaddleOCR-VL and Docling: automatic tests, the 40 checked papers and the installed app. Take them only if the results are at least as good
- [ ] Test accuracy on at least 100 papers (target: 98%)
- [ ] Record the final tutorial video, which shows everything that the finished app can do, also editing and export. Use it in the guide and in the README ([steps](APP.md#make-the-video-again))
- [ ] Release `v2.0.0`
