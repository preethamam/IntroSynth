"""How the user writes: measured in their own papers, on this computer, and put into a few plain sentences.

Only these sentences go to a model, never the papers. So a draft can't repeat the user's old sentences or findings, nothing
private is sent, and the user can read and change what the app has understood.
"""
import json
import re
from collections import Counter

from pypdfium2 import PdfiumError

from ..extraction.pdf import stored_text
from ..references.citations import split_sentences
from ..settings import settings_file

PAGES = 60  # of one paper that are looked at
FROM_EACH = 80  # sentences of one paper at most, so that a long one does not count more
MOST_PAPERS = 20
LEAST = 25  # sentences: with fewer, the numbers mean little
LEAST_INTRODUCTION = 10  # sentences; a shorter introduction was not found completely
LONGEST = 3_000  # letters of the description
TITLE = "# How the researcher writes"
TASK = "Write the text in this way. It concerns only how the text sounds: it changes no claim, no citation and none of the rules."

LINKS = ("however", "therefore", "moreover", "furthermore", "in addition", "additionally", "thus", "hence", "consequently", "as a result", "in contrast", "on the other hand", "nevertheless", "nonetheless", "similarly", "for example", "for instance",
         "in particular", "specifically", "recently", "finally", "overall", "also", "besides", "meanwhile", "although", "while", "despite", "due to", "to address", "to this end", "in this paper", "in this study", "in this work")
_LINK = re.compile(rf"(?:{'|'.join(LINKS)})\b", re.I)
_PASSIVE = re.compile(r"\b(?:is|are|was|were|been|being|be)\s+(?:\w+ly\s+|not\s+|also\s+)?(?:\w{2,}ed|known|shown|given|made|done|seen|found|built|chosen|taken|written|driven|drawn|held|kept|left|lost|met|put|set|used)\b", re.I)
_WE = re.compile(r"\b(?:we|our|us)\b", re.I)
_THIS = re.compile(r"\b(?:this|the present|the current) (?:study|paper|work|article|research)\b|\bthe authors\b", re.I)
_CAREFUL = re.compile(r"\b(?:may|might|could|can|likely|possibl[ey]|suggests?|appears?|seems?|tends?|often|generally|typically)\b", re.I)
_AMERICAN = re.compile(r"\b(?:\w{3,}(?:iz(?:e[sd]?|ing|ation)|yz(?:e[sd]?|ing))|(?:col|behavi|fav|neighb|lab)or\w*|model(?:ed|ing)|label(?:ed|ing)|centers?|gray|fibers?|meters?|artifacts?|program)\b", re.I)
_BRITISH = re.compile(r"\b(?:\w{3,}(?:is(?:ed|ing|ation)|ys(?:e[sd]|ing))|(?:col|behavi|fav|neighb|lab)our\w*|model(?:led|ling)|label(?:led|ling)|centres?|grey|fibres?|metres?|artefacts?|programme)\b", re.I)
_NOT_BRITISH = re.compile(r"(?:ra|prom|surpr|adv|rev|exerc|superv|comprom|prec|dev|no|po|ari|w|d)is(?:ed|ing)$|raising$|comprising$|comprised$|rising$", re.I)
_CITATION = re.compile(r"\s*(?:\[[\d,;\s–-]+\]|\((?:[^()]*\b(?:19|20)\d\d[a-z]?[^()]*)\))")
_NAMED = re.compile(r"\b[A-Z][\w’'-]+ (?:et al\.?|and [A-Z][\w’'-]+)(?=\s*(?:\[|\((?:19|20)\d\d))")
_WORD = re.compile(r"[A-Za-z][\w’'-]*")


def sentences_of(text):
    """The whole sentences of a text that was copied from a page or a PDF, and how many of them name the authors that they cite."""
    text = re.sub(r"[\ufffe\u00ad\x02]\s*|(?<=[a-z])-\s*\n\s*(?=[a-z])", "", text)  # words that a line break has split
    text = re.sub(r"\bet al\.", "et al", re.sub(r"\s+", " ", text))
    kept, named = [], 0
    for sentence in split_sentences(text):
        bare = _CITATION.sub("", sentence).strip()
        words = bare.split()
        proper = sum(bool(re.fullmatch(r"[(“\"]?[A-Za-z][\w’'/-]*[,;:.)”\"]*", word)) for word in words)
        if 6 <= len(words) <= 80 and bare[0].isupper() and bare.endswith(".") and proper >= 0.85 * len(words):  # no headings, captions, formulas and lines of a table
            kept.append(bare)
            named += bool(_NAMED.search(sentence))
    return kept, named


def introduction_of(text):
    """The introduction, whose style counts. If it is not found, the text up to the references."""
    text = re.split(r"\n\s*(?:\d+\.?\s*)?R\s?EFERENCES\b|\n\s*(?:\d+\.?\s*)?References\s*\n", text)[0]
    begin = re.search(r"\n\s*(?:(?:1|I)\s*[.|]?\s*)?(?:Introduction|INTRODUCTION|I\s?NTRODUCTION)\b", text)
    if begin:
        rest = text[begin.end():]
        end = re.search(r"\n\s*(?:2|II)\s*[.|]?\s+[A-Z][A-Za-z]+", rest)
        if end and len(sentences_of(rest[:end.start()])[0]) >= LEAST_INTRODUCTION:
            return rest[:end.start()]
        return rest
    return text


def _often(share, much, some):
    return "often" if share >= much else "sometimes" if share >= some else "rarely"


def measure(sentences, named=0):
    """The numbers behind the description."""
    count = max(1, len(sentences))
    lengths = sorted(len(sentence.split()) for sentence in sentences) or [0]
    whole = "\n".join(sentences)
    share = lambda found: sum(bool(found.search(sentence)) for sentence in sentences) / count
    british = [word for word in _BRITISH.findall(whole) if not _NOT_BRITISH.search(word)]
    links = Counter(found[0].lower() for sentence in sentences if (found := _LINK.match(sentence)))
    return {"sentences": len(sentences), "words": sum(lengths), "mean": sum(lengths) / count, "short": lengths[len(lengths) // 10], "long": lengths[len(lengths) * 9 // 10],
            "passive": share(_PASSIVE), "we": share(_WE), "this": share(_THIS), "careful": share(_CAREFUL), "named": named / count, "links": sum(links.values()) / count, "favourites": [link for link, number in links.most_common(6) if number >= 2],
            "american": len(_AMERICAN.findall(whole)), "british": len(british), "semicolons": whole.count(";") / count, "dashes": len(re.findall(r"—| – ", whole)) / count,
            "oxford": len(re.findall(r"\w, (?:[\w-]+ ){1,4}?(?:and|or) \w", whole)), "plain_list": len(re.findall(r"\w, [\w-]+(?: [\w-]+)? (?:and|or) \w", whole))}


def describe(found):
    """What the numbers mean, for the model and for the user, who can change it."""
    lines = [f"Sentences have about {found['mean']:.0f} words on average. Short ones have {found['short']} and long ones {found['long']}."]
    lines.append({"often": "The passive voice is common.", "sometimes": "Most sentences are active, with a passive one now and then.", "rarely": "Nearly all sentences are active."}[_often(found["passive"], 0.4, 0.15)])
    if found["we"] >= 0.03:
        lines.append("Own work is told with “we” and “our”.")
    elif found["this"] >= 0.02:
        lines.append("Own work is told with “this study” or “this paper”, not with “we”.")
    favourites = ", ".join(f"“{link}”" for link in found["favourites"])
    if found["links"] >= 0.08 and favourites:
        lines.append(f"Most sentences begin without a linking word. Only about one in {round(1 / found['links'])} begins with one, such as {favourites}.")
    elif favourites:
        lines.append(f"Few sentences begin with a linking word. The usual ones are {favourites}.")
    else:
        lines.append("Sentences hardly ever begin with a linking word.")
    if found["named"] >= 0.08:
        lines.append("Earlier work is often introduced by the names of its authors.")
    if found["careful"] >= 0.3:
        lines.append("Claims are careful, with words such as “may”, “can” and “often”.")
    lines.append("Semicolons and dashes are " + ("rare." if found["semicolons"] + found["dashes"] < 0.05 else "used now and then."))
    if found["american"] + found["british"] >= 5 and max(found["american"], found["british"]) >= 2 * min(found["american"], found["british"]):
        lines.append("The spelling is American: “color”, “analyze”, “modeling”." if found["american"] > found["british"] else "The spelling is British: “colour”, “analyse”, “modelling”.")
    return "\n".join(lines)



class NoStyle(Exception):
    """Nothing could be learned. The message can be shown to the user."""


def learn(paths):
    """{text, papers: [names], unread: [names]}. paths: PDFs that the user has written."""
    sentences, named, papers, unread = [], 0, [], []
    for path in sorted(paths, key=lambda path: -path.stat().st_mtime)[:MOST_PAPERS]:  # the newest, because a style changes
        try:
            found, names = sentences_of(introduction_of(stored_text(path, PAGES)))
        except (PdfiumError, OSError):
            found, names = [], 0
        if len(found) < LEAST_INTRODUCTION:  # for example a scan, which has no text
            unread.append(path.name)
            continue
        named += names * min(1, FROM_EACH / len(found))
        sentences += found[:FROM_EACH]
        papers.append(path.name)
    if len(sentences) < LEAST:
        raise NoStyle("The app found too little text in these PDFs. Scanned papers have no text that it can read here. Choose a folder with other papers of yours.")
    return {"text": describe(measure(sentences, named)), "papers": papers, "unread": unread}


def _file():
    return settings_file().with_name("style.json")


def saved():
    try:
        found = json.loads(_file().read_text(encoding="utf-8"))
        return {"text": str(found["text"]), "papers": list(found["papers"]), "unread": list(found["unread"])}
    except (OSError, ValueError, KeyError, TypeError):
        return {"text": "", "papers": [], "unread": []}


def save(style):
    _file().parent.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(style, ensure_ascii=False, indent=2), encoding="utf-8")


def forget():
    _file().unlink(missing_ok=True)


def with_style(request, text):
    """The request with the description of the style, which is kept with the draft."""
    return f"{request.strip()}\n\n{TITLE}\n\n{TASK}\n{text.strip()}".strip() if text.strip() else request


def apart(request):
    """The request, and the part of it about the style."""
    before, title, after = request.partition(TITLE)
    return before.strip(), f"{title}{after}".strip()
