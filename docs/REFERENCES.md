# References

This step reads the reference list of every paper, links each sentence of an introduction to the works it cites, and looks up the details of those works. It runs after the [extraction engine](EXTRACTION-ENGINE.md) and, like it, from a terminal for now.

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

## Why citations can't get mixed up

Version 1 used each paper's own numbers for the whole project, so reference 1 of one paper replaced reference 1 of all the others. Version 2 gives every reference its own ID, and every work an ID that never changes and is never used again. The printed number is kept only for display.

The step does not guess:

- A citation is linked only if it fits exactly one reference. Otherwise it is marked for checking, with the reason, such as "Fits 2 references: Li et al. 2020".
- Details found online are used only if the title agrees with the printed reference. Without a printed DOI or arXiv number, the first author and the year must agree too.
- If a work isn't found, its reference stays exactly as the paper prints it.

## Privacy and speed

The online lookup uses [Crossref](https://www.crossref.org) and [arXiv](https://arxiv.org). It sends only DOIs, arXiv numbers, the titles of the collected papers and the text of references. It never sends PDFs, introductions or your name.

Reading and linking take seconds. The first online lookup is slower, because Crossref answers one anonymous request at a time.
