"""Scores how well works fit a sentence, with a small language model that runs on this computer.

Runs in its own process, in the Python environment that has Docling, because the model needs PyTorch.
Reads [[sentence, work], ...] as JSON and prints one score per pair.
"""
import json
import os
import subprocess
import sys

from ..settings import SOURCE

MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"  # 90 MB, Apache 2.0, quick on any processor
SECONDS = 900  # the first time, the model is downloaded
BATCH = 32


def score(pairs, settings, log=None):
    """One score per pair, or None if the model can't be used on this computer."""
    environment = {**os.environ, "PYTHONPATH": str(SOURCE), "PYTHONUTF8": "1", "HF_HUB_DISABLE_TELEMETRY": "1", "CUDA_VISIBLE_DEVICES": "", **settings.environment(settings.docling_python)}
    hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    command = [settings.docling_python, "-m", "assimilator.references.judge", str(settings.threads())]
    try:
        answer = subprocess.run(command, input=json.dumps(pairs), stdout=subprocess.PIPE, stderr=log or subprocess.DEVNULL,
                                env=environment, encoding="utf-8", timeout=SECONDS, check=True, **hidden)
        return json.loads(answer.stdout.splitlines()[-1])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def main():
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    torch.set_num_threads(int(sys.argv[1]))
    pairs = json.load(sys.stdin)
    tokenizer = AutoTokenizer.from_pretrained(MODEL)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL).eval()
    scores = []
    with torch.no_grad():
        for i in range(0, len(pairs), BATCH):
            sentences, works = zip(*pairs[i:i + BATCH])
            tokens = tokenizer(list(sentences), list(works), padding=True, truncation=True, max_length=512, return_tensors="pt")
            scores += model(**tokens).logits[:, 0].tolist()
    print("\n" + json.dumps(scores))


if __name__ == "__main__":
    main()
