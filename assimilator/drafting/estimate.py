"""What a run will cost. It must not promise too little, so every guess is on the high side."""
import math

LETTERS_PER_TOKEN = 3.2  # about 4 in plain English, but fewer with many names and IDs
TOKENS_PER_WORD = 1.7  # of a draft, with its citations
THINKING = 10_000  # tokens per draft, for models that think before they write
INSTRUCTIONS = 1_500  # tokens of the app's own rules
ROUNDS = 2  # so often, sentences that are too close to a source are rewritten
REWRITE_READS = 3_000  # tokens per round
REWRITE_THINKING = 3_000
FIRST = 20  # points of quality below the best model that a first choice may have


def tokens(text):
    return math.ceil(len(text) / LETTERS_PER_TOKEN)


def rewrite_words(words):
    """How many words of a draft may be rewritten in one round. In the tests, about a tenth of the sentences had to be."""
    return max(150, words // 5)


def price(model, sent):
    """Dollars per token to read and to write. Some models cost more when much is sent."""
    prices = model["prices"][0]
    for step in model["prices"]:
        if sent >= step["from"]:
            prices = step
    return prices["read"], prices["write"]


def estimate(model, material, prompt, drafts, words):
    """The cost of the whole run, and its parts. The tokens are those of one draft, because each draft reads everything again."""
    reads = {"introductions": tokens(material.introductions), "works": tokens(material.list), "prompt": tokens(prompt) + INSTRUCTIONS, "close": ROUNDS * REWRITE_READS}
    writes = {"draft": math.ceil(words * TOKENS_PER_WORD), "thinking": THINKING if model["thinks"] else 0,
              "rewriting": ROUNDS * (math.ceil(rewrite_words(words) * TOKENS_PER_WORD) + (REWRITE_THINKING if model["thinks"] else 0))}
    read, write = price(model, sum(reads.values()))  # the rewriting reads less at a time, so this is on the high side
    parts = [{"name": name, "tokens": count, "price": each * 1e6, "cost": drafts * count * each}
             for group, each in ((reads, read), (writes, write)) for name, count in group.items() if count]
    return {"cost": sum(part["cost"] for part in parts), "parts": parts, "read_price": read * 1e6, "write_price": write * 1e6,
            "fits": sum(part["tokens"] for part in parts) <= model["context"]}


def rank(models, material, prompt, drafts, words, limit):
    """The cost of the run with each model. best_value: no cheaper model is as good. first: what most users should choose from."""
    rows = [{**{key: model[key] for key in ("id", "name", "quality", "frontier")}, **estimate(model, material, prompt, drafts, words)} for model in models]
    best = max((row["quality"] for row in rows), default=0)
    for row in rows:
        row["best_value"] = row["fits"] and not any(
            other["fits"] and other["quality"] >= row["quality"] and (other["cost"], -other["quality"]) < (row["cost"], -row["quality"]) for other in rows)
        row["first"] = row["best_value"] and row["cost"] <= limit and row["quality"] >= best - FIRST
    return rows
