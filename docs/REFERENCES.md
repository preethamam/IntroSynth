# References

This step reads the reference list of every paper, links each sentence of an introduction to the works it cites, and looks up the details of those works. It runs after the [extraction engine](EXTRACTION-ENGINE.md) when you press **Start** in [the app](APP.md), or from a terminal.

## Run

```
python -m assimilator references "folder of PDFs" --project "my project.sqlite"
```

| Option | Meaning |
|---|---|
| `--offline` | Don't look anything up online. The links still work, and the details stay as printed. |

You can run it again at any time, for example after adding papers. Online answers are kept in the project file, so nothing is asked twice.

## How it works

1. **Read the lists.** The text stored in the PDF is used, so no AI model is needed. Scanned papers have no such text, so the extraction reader reads them. Lists can be numbered (`[12]`), labelled (`[BSS01]`) or sorted by author.
2. **Link the sentences.** Citations are found in all common styles: `[1, 3–5]`, raised numbers, `(1, 2)`, `[BSS01]`, `(Kim & Cho, 2019)` and `Kim and Cho (2019)`.
3. **Look up the works.** Printed DOIs and arXiv numbers are looked up first, then the lists that publishers have given to Crossref. Cited works that are still missing are searched for one by one.
4. **Merge duplicates.** A work that several papers cite is stored once.
5. **Settle unclear citations.** See below. Only those that stay unclear are left for you.

## Why citations can't get mixed up

Version 1 used each paper's own numbers for the whole project, so reference 1 of one paper replaced reference 1 of all the others. Version 2 gives every reference its own ID, and every work an ID that never changes and is never used again. The printed number is kept only for display.

The step does not guess:

- A citation is linked only if it fits exactly one reference, or if there is clear evidence for one of them. Otherwise it is marked for checking, with the reason, such as "Fits 2 references: Li et al. 2020".
- Details found online are used only if the title agrees with the printed reference. Without a printed DOI or arXiv number, the first author and the year must agree too.
- If a work isn't found, its reference stays exactly as the paper prints it.

## How unclear citations are settled

The evidence is tried in this order. A settled citation keeps a note that says why, which the app shows.

1. **Small slips.** Initials, the order of the names, a misspelled long name, a missing comma such as `[1819]` for `[18, 19]`, or an event that is named in the title of a reference.
2. **Links in the PDF.** Many publishers link each citation to its reference. The links of a paper are used only if they agree with its clear citations.
3. **The full name** of the first author, compared with the online record.
4. **The meaning.** The words that belong to the citation are compared with the titles and abstracts of the possible references, by a small language model and by the rare words they share. A reference is accepted only if it fits much better than the others.

The last step was tested with 935 citations whose reference was known, each offered together with the most similar other reference of the same paper. It settled 149 of them, 148 correctly, and left the rest open. In 66 papers, 14 citations were unclear at first and 1 is left for the user.

The language model ([ms-marco-MiniLM-L6-v2](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2), 90 MB, Apache 2.0) runs on your computer, in the Python environment of Docling. It is downloaded the first time it is needed. Without it, the fourth step is skipped.

## Privacy and speed

The online lookup uses [Crossref](https://www.crossref.org), [arXiv](https://arxiv.org) and, for the abstracts of unclear citations, [OpenAlex](https://openalex.org). It sends only DOIs, arXiv numbers, the titles of the collected papers and the text of references. It never sends PDFs, introductions or your name. You can enter an email address in the settings of the app; it is sent only to Crossref, which then allows more requests at a time.

Reading and linking take seconds. The first online lookup is slower, because Crossref answers one anonymous request at a time. If the lookup stops early, everything found so far is kept.
