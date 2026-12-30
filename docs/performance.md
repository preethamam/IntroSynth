# Performance

How fast is IntroSynth on an ordinary computer with a graphics card? We timed it on December 30, 2026.

## Summary

- **A project with 14 papers took about 22 minutes** from the PDFs to three finished drafts, without paying for a model: 2 minutes to read the papers, 5 to look up the references and 15 to write.
- **An 8 GB NVIDIA card has enough memory** for reading and for the small local model, Gemma 4 E4B. The app used at most 5.4 GB.
- **Reading works without a graphics card too.** In our test it took about as long, but more papers needed checking.
- **Writing on your own computer is the slowest step.** An online model doesn't use your graphics card to write, but it costs money.

## How we tested

We limited a workstation to resemble an ordinary computer:

| | Used in the test |
|---|---|
| **Graphics card** | One NVIDIA RTX A4500 (20 GB). The app was told that it has 8 GB, so it started only what fits there |
| **Processor** | 8 of the 16 cores of an AMD Threadripper PRO 5955WX. The app used 12 threads |
| **Memory (RAM)** | Not limited |

**A real computer of this kind may be slower.** The test limits the memory that the app plans with and the number of cores, but not the speed of the card, the processor or the disk. If your card is half as fast, expect up to twice the time for reading and writing. We have not tested a real 8 GB computer yet.

Each time comes from one run, so treat it as a rough figure.

## Results

| Step | Time | Most graphics memory |
|---|---|---|
| Read 14 papers with PaddleOCR-VL | 2 min 2 s | 5.4 GB |
| Read 68 papers with PaddleOCR-VL | 10 min 17 s | 5.4 GB |
| Read 68 papers with Docling, without a graphics card | 9 min 35 s | none |
| Read and link the reference lists of 14 papers (654 references) | 2 s | none |
| Look up these references online for the first time | 4 min 58 s | none |
| Write one draft with Gemma 4 E4B, 900 words asked | 3 min 16 s | 4.4 GB |
| Write three drafts with Gemma 4 E4B, 2,000 words asked (the app's standard setting) | 14 min 54 s | 4.4 GB |
| Find other wordings for the close sentences of one draft (19 of 24 found) | 1 min 1 s | 3.4 GB |

- **Reading:** of the 68 papers, 7 needed checking with PaddleOCR-VL and 17 with Docling.
- **Drafts:** the times include the checks for citations and copied text. The first words appeared after about a minute. The drafts were shorter than asked for: 621 words instead of 900, and 1,021 to 1,220 instead of 2,000.
- **Left out:** we repeated the single draft, but another program was using the card at the time, and it took 6 min 43 s. Close other programs that use the graphics card while the app works.

## What else takes time

- **The first start** installs the reading tools. This takes about 15 minutes, or longer with a slow internet connection, and needs 17 GB of free disk space. Gemma 4 E4B is a further download of 5 GB.
- **The first lookup of references** depends on Crossref, which answers one anonymous request at a time. A faster computer does not help. The answers are kept, so this happens only once.
- **Qwen3.8 27B**, the larger local model, needs about 21 GB of graphics memory, so it does not fit on an 8 GB card. In earlier tests with 15 papers, a draft took 5 to 12 minutes.

## What your computer needs

| Your computer | What to expect |
|---|---|
| **NVIDIA card with 8 GB or more** | Everything works except Qwen3.8 27B, which needs about 21 GB |
| **NVIDIA card with 6 GB** | Reading needs 6,000 MB of *free* graphics memory, which such a card rarely has, so papers are usually read on the processor. Gemma may fit if there are few papers |
| **AMD or Intel graphics, or no card** | Papers are read on the processor. Drafts need an online model |

**Memory (RAM):** we suggest 16 GB or more. The app and its tools used up to 12.5 GB in these tests. This figure is on the high side, because it counts shared memory more than once.

## More cards

The app uses every NVIDIA card with enough free memory. Earlier tests on four RTX A4500 cards and all 16 cores, where a card ran up to two workers:

| Papers | Reader | Hardware | Time |
|---|---|---|---|
| 66 | PaddleOCR-VL | one card | 10 min 43 s |
| 66 | PaddleOCR-VL | four cards | 2 min 40 s |
| 66 | Docling | four cards | 1 min 3 s |

Several drafts are also written at the same time, one on each card that can hold the model.
