"""What a run will cost. It must not promise too little, so every guess is on the high side."""
import math

LETTERS_PER_TOKEN = 3.2  # about 4 in plain English, but fewer with many names and IDs
TOKENS_PER_WORD = 1.7  # of a draft, with its citations
THINKING = 10_000  # tokens per draft, for models that think before they write
INSTRUCTIONS = 1_500  # tokens of the app's own rules
ROUNDS = 2  # so often, sentences that are too close to a source are rewritten
PROPOSALS = 3  # for each of these sentences in one round
REWRITE_READS = 3_000  # tokens per round
REWRITE_THINKING = 3_000
SAME_WRITES = 2_000  # tokens per round, to say which new sentences mean the same as the old ones
CHECK_BATCH = 20  # citations in one question to an online model
CHECK_READS = 450  # tokens of evidence for each citation
HELP_THINKING = 1_500  # tokens, for other wordings and for questions: small tasks
WORDINGS_WORDS = 500  # of the wordings to choose from in one draft
QUESTIONS_WORDS = 300
FIRST = 20  # points of quality below the best model that a first choice may have


def tokens(text):
    return math.ceil(len(text) / LETTERS_PER_TOKEN)


def rewrite_words(words):
    """How many words of a draft may be rewritten in one round. In the tests, about a tenth of the sentences had to be."""
    return max(150, words // 5)


def checks(words):
    """How many citations are checked with an online model, and how many words of doubtful sentences are corrected."""
    return max(20, words // 12), max(200, words // 4)


def price(model, sent):
    """Dollars per token to read and to write. Some models cost more when much is sent."""
    prices = model["prices"][0]
    for step in model["prices"]:
        if sent >= step["from"]:
            prices = step
    return prices["read"], prices["write"]


def help_cost(model, words, what):
    """Dollars for wordings to choose from, or for questions, about a finished draft."""
    thinking = HELP_THINKING if model["thinks"] else 0
    if what == "questions":
        reads, writes = math.ceil(words * TOKENS_PER_WORD) + 2 * INSTRUCTIONS, QUESTIONS_WORDS * TOKENS_PER_WORD + thinking
    else:
        reads, writes = 2 * REWRITE_READS, WORDINGS_WORDS * TOKENS_PER_WORD + SAME_WRITES // 2 + 2 * thinking
    read, write = price(model, reads)
    return reads * read + writes * write


def estimate(model, material, prompt, drafts, words, old="", questions=False):
    """The cost of the whole run, and its parts. The tokens are those of one draft, because each draft reads everything again.
    old: the draft that is changed, if it is not a new one. questions: whether the model also asks questions about the draft."""
    reads = {"introductions": tokens(material.introductions), "works": tokens(material.list), "prompt": tokens(prompt) + INSTRUCTIONS, "old": tokens(old), "close": ROUNDS * REWRITE_READS}
    paid = not (model.get("local") or model.get("checker"))  # a model on this computer checks for nothing
    if paid:
        reads["close"] *= 2  # the meaning of the new sentences is compared with that of the old ones
    proposals = 1 if model.get("local") else PROPOSALS  # a model on this computer gets only a few sentences at a time, so it needs no more room
    writes = {"draft": math.ceil(words * TOKENS_PER_WORD), "thinking": THINKING if model["thinks"] else 0,
              "rewriting": ROUNDS * (math.ceil(proposals * rewrite_words(words) * TOKENS_PER_WORD) + (SAME_WRITES if paid else 0) + ((1 + paid) * REWRITE_THINKING if model["thinks"] else 0))}
    read, write = price(model, sum(reads.values()))  # the rewriting reads less at a time, so this is on the high side
    fits = sum(reads.values()) + sum(writes.values()) <= model["context"]
    if paid:
        citations, corrected = checks(words)
        batches = math.ceil(citations / CHECK_BATCH)
        reads["evidence"] = 2 * (citations * CHECK_READS + batches * INSTRUCTIONS)  # the second half is for the corrections, which are judged again
        writes["checking"] = 2 * citations * 40 + math.ceil(corrected * TOKENS_PER_WORD) + (2 * batches + 1) * (REWRITE_THINKING if model["thinks"] else 0)
        thinking = HELP_THINKING if model["thinks"] else 0
        reads["ideas"] = 2 * REWRITE_READS + (math.ceil(words * TOKENS_PER_WORD) + INSTRUCTIONS if questions else 0)
        writes["wordings"] = math.ceil(WORDINGS_WORDS * TOKENS_PER_WORD) + SAME_WRITES // 2 + 2 * thinking
        if questions:
            writes["questions"] = math.ceil(QUESTIONS_WORDS * TOKENS_PER_WORD) + thinking
    parts = [{"name": name, "tokens": count, "price": each * 1e6, "cost": drafts * count * each}
             for group, each in ((reads, read), (writes, write)) for name, count in group.items() if count]
    return {"cost": sum(part["cost"] for part in parts), "parts": parts, "read_price": read * 1e6, "write_price": write * 1e6,
            "fits": fits}


def rank(models, material, prompt, drafts, words, limit, old="", questions=False):
    """The cost of the run with each model. best_value: no cheaper model is as good. first: what most users should choose from."""
    rows = [{**{key: model[key] for key in ("id", "name", "quality", "frontier")}, **estimate(model, material, prompt, drafts, words, old, questions)} for model in models]
    best = max((row["quality"] for row in rows), default=0)
    for row in rows:
        row["best_value"] = row["fits"] and not any(
            other["fits"] and other["quality"] >= row["quality"] and (other["cost"], -other["quality"]) < (row["cost"], -row["quality"]) for other in rows)
        row["first"] = row["best_value"] and row["cost"] <= limit and row["quality"] >= best - FIRST
    return rows
