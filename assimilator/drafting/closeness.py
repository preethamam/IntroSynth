"""Measures how closely a sentence follows a source, with a small language model that runs on this computer.

Counting equal words is not enough: a sentence stays too close when only some words were replaced by others with the same
meaning, or its parts were moved around. So the words are compared by their meaning, and what counts is the share of a
sentence that says the same as one sentence of a source: in the same order, or in any order, which must then be a larger
share. A sentence with the same idea in words and a structure of its own scores low.

The model runs in its own process, in the Python environment that has Docling, because it needs PyTorch. It reads a line of
JSON with the source sentences, then lines with the sentences to compare, and answers each with [[score, source, matching words], ...].
"""
import json
import os
import re
import subprocess
import sys
import threading

from ..settings import SOURCE

MODEL = "sentence-transformers/all-MiniLM-L6-v2"  # 90 MB, Apache 2.0, quick on any processor
SECONDS = 900  # the first time, the model is downloaded
BATCH = 64
CANDIDATES = 12  # the sources most like the sentence, which are compared word by word
SAME = 0.6  # two words that are at least so alike count as the same
MOVED = 0.15  # taken off if the order is not the same, because papers on one subject share many terms
LEAST = 5  # so many words must be the same: shorter matches are common phrases
COMMON = set("""a about after all also an and any are as at be because been before being between both but by can could do does during each either for from had has have
how however if in into is it its may might more most no nor not of on only or other our over own same should since so some still such than that the their them then
there these they this those through thus to under up use used using very via was we were what when where whether which while who will with within would yet""".split())


class Closeness:
    """One process for a whole run. compare gives None if the model can't be used on this computer."""

    def __init__(self, sources, settings):
        self._sources, self._settings = sources, settings
        self._lock, self._process, self._failed = threading.Lock(), None, not settings.has_docling()
        self._turn, self._gate, self._waiting = threading.Lock(), threading.Lock(), []

    def _start(self):
        settings = self._settings
        environment = {**os.environ, "PYTHONPATH": str(SOURCE), "PYTHONUTF8": "1", "HF_HUB_DISABLE_TELEMETRY": "1", "CUDA_VISIBLE_DEVICES": "", **settings.environment(settings.docling_python)}
        hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        self._process = subprocess.Popen([settings.docling_python, "-m", "assimilator.drafting.closeness", str(settings.threads())], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, env=environment, encoding="utf-8", **hidden)
        self._send(self._sources)

    def alike(self, sentences):
        """A table of how much each two sentences say the same, from 0 to 1, or None if the model can't be used."""
        return self._ask({"alike": sentences}, len(sentences)) if sentences else []

    def likeness(self, claims, others):
        """The same between each claim and each of the other sentences."""
        return self._ask({"alike": claims, "to": others}, len(claims)) if claims and others else [[] for _ in claims]

    def _send(self, content):
        self._process.stdin.write(json.dumps(content) + "\n")
        self._process.stdin.flush()

    def compare(self, sentences):
        """[(share of the sentence that follows a source, number of that source, the words that match it), ...]"""
        if not sentences or not self._sources:
            return [(0.0, None, [])] * len(sentences)
        mine = {"sentences": sentences}
        with self._gate:
            self._waiting.append(mine)
        with self._turn:  # what has come while the program was busy goes to it in one piece
            if "found" not in mine:
                with self._gate:
                    together, self._waiting = self._waiting, []
                found = self._ask([sentence for one in together for sentence in one["sentences"]], sum(len(one["sentences"]) for one in together))
                at = 0
                for one in together:
                    one["found"] = None if found is None else [tuple(row) for row in found[at:at + len(one["sentences"])]]
                    at += len(one["sentences"])
        return mine["found"]

    def _ask(self, question, count):
        with self._lock:
            if self._failed:
                return None
            timer = None
            try:
                if self._process is None:
                    self._start()
                timer = threading.Timer(SECONDS, self._process.kill)
                timer.daemon = True
                timer.start()
                self._send(question)
                answer = json.loads(self._process.stdout.readline())
                if len(answer) != count:
                    raise ValueError
                return answer
            except (OSError, ValueError):
                self._failed = True
                return None
            finally:
                if timer:
                    timer.cancel()

    def close(self):
        with self._lock:
            self._failed = True
            if self._process:
                self._process.kill()
                self._process.communicate()


def in_order(alike):
    """The best total of a table of likenesses (sentence by source) without going back in either, and how many words it took."""
    best = [(0.0, 0)] * (len(alike[0]) + 1)
    for row in alike:
        before = best[0]
        for column, value in enumerate(row, 1):
            above = best[column]
            best[column] = max(above, best[column - 1], (before[0] + value, before[1] + 1) if value >= SAME else (0.0, 0))
            before = above
    return best[-1]


def in_any_order(alike):
    """The same without regard to the order, and the numbers of these words. Each word is used once, the most alike first."""
    pairs = sorted(((value, row, column) for row, values in enumerate(alike) for column, value in enumerate(values) if value >= SAME), reverse=True)
    rows, columns, total = set(), set(), 0.0
    for value, row, column in pairs:
        if row not in rows and column not in columns:
            rows.add(row)
            columns.add(column)
            total += value
    return total, len(rows), sorted(rows)


def main():
    import torch
    from torch.nn.functional import normalize
    from transformers import AutoModel, AutoTokenizer

    torch.set_num_threads(int(sys.argv[1]))
    answers, sys.stdout = sys.stdout, sys.stderr  # nothing else may come between the answers
    tokenizer = AutoTokenizer.from_pretrained(MODEL)
    model = AutoModel.from_pretrained(MODEL).eval()

    def read(sentences):
        """For each sentence its meaning, the meanings of its words without the common ones, and these words."""
        words = [re.findall(r"[^\W_]+", sentence.lower()) or ["-"] for sentence in sentences]
        order, found = sorted(range(len(words)), key=lambda i: len(words[i])), {}
        for at in range(0, len(order), BATCH):
            batch = order[at:at + BATCH]
            tokens = tokenizer([words[i] for i in batch], is_split_into_words=True, padding=True, truncation=True, max_length=256, return_tensors="pt")
            with torch.no_grad():
                states = model(**tokens).last_hidden_state
            for row, i in enumerate(batch):
                places = {}
                for place, word in enumerate(tokens.word_ids(row)):
                    if word is not None:
                        places.setdefault(word, []).append(place)
                kept = [word for word in places if words[i][word] not in COMMON and len(words[i][word]) > 1]
                whole = states[row][tokens["attention_mask"][row].bool()].mean(0)
                found[i] = normalize(whole, dim=0), normalize(torch.stack([states[row][places[word]].mean(0) for word in kept]), dim=1) if kept else None, [words[i][word] for word in kept]
        return [found[i] for i in range(len(words))]

    sources = read(json.loads(sys.stdin.readline()))
    wholes = torch.stack([whole for whole, *_ in sources])
    for line in sys.stdin:
        question = json.loads(line)
        if isinstance(question, dict):
            each = torch.stack([whole for whole, *_ in read(question["alike"])])
            to = torch.stack([whole for whole, *_ in read(question["to"])]) if "to" in question else each
            print(json.dumps([[round(value, 3) for value in row] for row in (each @ to.T).tolist()]), file=answers, flush=True)
            continue
        results = []
        for whole, words, spelled in read(question):
            best = (0.0, 0, [])
            for source in (wholes @ whole).topk(min(CANDIDATES, len(sources))).indices.tolist() if words is not None else []:
                if sources[source][1] is not None:
                    alike = (words @ sources[source][1].T).tolist()
                    *loose, matching = in_any_order(alike)
                    for (total, count), less in ((in_order(alike), 0.0), (loose, MOVED)):
                        if count >= LEAST:
                            best = max(best, (total / len(words) - less, source, matching))
            results.append((round(best[0], 3), best[1], list(dict.fromkeys(spelled[place] for place in best[2]))))
        print(json.dumps(results), file=answers, flush=True)


if __name__ == "__main__":
    main()
