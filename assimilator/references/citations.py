"""Split an introduction into sentences and find the reference entries that each one cites.

A citation is linked only when it fits exactly one entry. Anything else is kept as a problem for the user to see.
"""
import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher

SUP = r"(?:\$ ?\^\s?\{?\s?[^${}]{1,60}\}?\s?[A-Za-z]* ?\$|<sup>[^<]{1,60}</sup>)"
BRACKET = r"\[[\d,;\s\u2010-\u2015-]+\](?:\s?[\u2010-\u2015-]\s?\[\d{1,3}\])?"
ABBREVIATION = re.compile(
    r"(?:\b(?:et al|e\.g|i\.e|cf|vs|fig|figs|eq|eqs|ref|refs|no|vol|pp|dr|prof|mr|ms|st|jr|sr|approx|resp|sec|dept|inc|ltd|co|corp|viz|ca|etc|proc|univ)|\b[A-Z])\.$", re.I)
SENTENCE_END = re.compile(rf"[.!?][\"'\u201d\u2019)]*(?:\s?(?:{SUP}|{BRACKET}(?=\s+[A-Z]|\s*$)))*(?=\s+[\"'\u201c\u2018(]*[A-Z\d\[\u00c0-\u017d]|\s*$)")

YEAR = r"(?:1[89]|20)\d\d[a-z]?"
NAME = r"(?:(?:van|von|de|der|den|del|della|di|da|dos|la|le|el|al|ter)[ -])*[A-Z\u00c0-\u017d][\w\u00c0-\u017f'\u2019\u2010-]*(?: (?:Jr|Sr)\.?)?"
NARRATIVE = re.compile(rf"(?P<names>{NAME}(?:(?:,? (?:and|&) |, | ){NAME})*(?:,? et al\.?,?)?(?:['\u2019]s?)?)\s*[(\[](?P<years>{YEAR}(?:\s*[,;&]\s*(?:and )?{YEAR})*)[)\]]")
PARENTHESES = re.compile(rf"[(\[]([^()\[\]]*\b{YEAR}\b[^()\[\]]*)[)\]]")
IN_PARENTHESES = re.compile(rf"(?P<names>[^;]*?)[,\s]*\b(?P<year>{YEAR})(?!\d)")
NOT_NAMES = {"see", "eg", "ie", "also", "and", "et", "al", "in", "the", "of", "for", "from", "since", "until", "by", "cf", "as", "reviewed", "etc", "among", "others"}


@dataclass
class Citation:
    marker: str  # as printed
    entries: list = field(default_factory=list)  # positions in the reference list
    problem: str = ""


@dataclass
class Sentence:
    text: str
    paragraph: int
    citations: list = field(default_factory=list)


def split_sentences(paragraph):
    """Split after a full stop, but not after "et al." or an initial. A citation after the full stop belongs to the sentence before it."""
    sentences, start = [], 0
    for match in SENTENCE_END.finditer(paragraph):
        if ABBREVIATION.search(paragraph[start:match.start() + 1]) and match.end() < len(paragraph.rstrip()):
            continue
        sentences.append(paragraph[start:match.end()].strip())
        start = match.end()
    sentences.append(paragraph[start:].strip())
    return [sentence for sentence in sentences if sentence]


def letters(text):
    """Lower-case letters without accents, so that "López-Rubio" equals "LopezRubio"."""
    text = unicodedata.normalize("NFKD", text.replace("\u0131", "i").replace("\u00f8", "o").replace("\u0142", "l").replace("\u00df", "ss"))
    return re.sub(r"[^a-z]", "", text.lower())


def authors_part(entry):
    """The start of an entry, up to its year. In lists sorted by author, the names come first."""
    year = re.search(rf"\b{YEAR}\b", entry.text)
    return entry.text[:year.start()] if year and year.start() > 2 else entry.text[:80]


def surnames(names):
    """["Kim", "Cho"] from "e.g., Kim & Cho"."""
    names = re.sub(r"\bet al\b\.?|['\u2019]s\b", " ", names)
    words = re.findall(r"[^\W\d_][\w'\u2019\u2010-]*\.?", names)
    return [word for word in words if letters(word) and letters(word) not in NOT_NAMES and word[0].isupper() and not re.fullmatch(r"[A-Z]\.?", word)]


def entry_names(entry):
    """The surnames at the start of an entry, in order."""
    words = re.findall(r"[^\W\d_][\w'\u2019\u2010-]*\.?", re.sub(r"\b(?:et al|and)\b", " ", authors_part(entry)))
    return [letters(word) for word in words if len(word) > 1 and not word.endswith(".") and not word.isupper()]


def find_by_author(names, year, entries):
    """Return (positions of the entries that fit "Kim & Cho, 2019", True if the spelling differs). None if there is no name."""
    wanted = [letters(name) for name in surnames(names)]
    if not wanted:
        return None
    several = "et al" in names
    for near in (False, True):
        for skip in range(min(3, len(wanted))):  # words before the name, such as "Moreover, Jin et al. (2017)"
            found = _fitting(wanted[skip:], several, year, entries, near)
            if len(found) > 1 and (initial := re.match(r"\W*(?:e\.g\.,? |see )?([A-Z])\. ?(?:[A-Z]\. ?)*[A-Z]\w", names)):  # "Z. Li"
                found = [i for i in found if re.match(rf"\W*[\w'\u2019\u2010-]+,? {initial[1]}", entries[i].text)] or found
            if found:
                return found, near
    return [], False


def _fitting(wanted, several, year, entries, near):
    exact, loose = [], []
    for i, entry in enumerate(entries):
        part = letters(authors_part(entry))
        if near:
            first = (entry_names(entry) or [""])[0]
            fits = len(wanted[0]) > 4 and SequenceMatcher(None, wanted[0], first).ratio() >= 0.8
            fits = fits and all(name in part or SequenceMatcher(None, name, other).ratio() >= 0.8 for name, other in zip(wanted[1:], entry_names(entry)[1:]))
        else:
            fits = all(name in part for name in wanted) and part.find(wanted[0]) <= 12
        years = re.findall(rf"\b{YEAR}\b", entry.text)
        if fits and year in years:
            exact.append(i)
        elif fits and year[:4] in {found[:4] for found in years[:2]}:
            loose.append(i)
    found = exact or loose
    in_order = lambda i: entry_names(entries[i])[:len(wanted)] == wanted
    more = lambda i: (len(entry_names(entries[i])) > len(wanted) or "et al" in entries[i].text) == several
    for test in (in_order, more):  # "Li et al. (2019)" is not "Li and Zhao (2019)"
        if len(found) > 1:
            found = [i for i in found if test(i)] or found
    if len(found) > 1 and several and len(wanted) == 1:
        found = [i for i in found if len(entry_names(entries[i])) != 2] or found
    return found


def _numbers(marker):
    """[1, 2, 3, 7] from "[1-3, 7]" or "[1]-[3], [7]"."""
    numbers = []
    for first, last in re.findall(r"(\d{1,3})(?:\s*[\]]?\s*[\u2010-\u2015-]\s*[\[]?\s*(\d{1,3}))?", marker):
        first, last = int(first), int(last or first)
        numbers += range(first, last + 1) if first <= last < first + 60 else (first, last)
    return numbers


class Linker:
    """Finds citations in the style of one paper."""

    def __init__(self, entries, introduction):
        self.entries = entries
        self.labels = {entry.label: i for i, entry in enumerate(entries) if entry.label}
        self.numbered = bool(entries) and all((entry.label or "").isdigit() for entry in entries)
        self.keyed = bool(self.labels) and not self.numbered
        self.pattern = None
        if self.numbered or not entries:
            brackets = [m for m in re.finditer(BRACKET, introduction) if self._valid(m[0])]
            raised = [m for m in re.finditer(SUP, introduction) if self._valid(m[0]) and not self._is_power(introduction, m)]
            round_ones = [m for m in re.finditer(r"\(\*?\d{1,3}(?:\s?[,;\u2010-\u2015-]\s?\d{1,3})*\*?\)", introduction) if self._valid(m[0])]
            if len(raised) > len(brackets):
                self.pattern = re.compile(f"{SUP}|{BRACKET}")
            elif brackets:
                self.pattern = re.compile(rf"\$ ?\^\s?\{{\s?{BRACKET}\s?\}} ?\$|{BRACKET}")
            elif len(round_ones) >= 3:
                self.pattern = re.compile(r"\(\*?\d{1,3}(?:\s?[,;\u2010-\u2015-]\s?\d{1,3})*\*?\)")

    def _valid(self, marker):
        inside = re.sub(r"</?sup>|\}\s?[A-Za-z]+|[\s$^{}\[\]()*,;\u2010-\u2015-]", "", marker)  # a reader may add the next word: ^{15}Nag
        return inside.isdigit() and 0 not in _numbers(marker) and max(_numbers(marker)) <= (len(self.entries) + 5 if self.entries else 300)

    @staticmethod
    def _is_power(text, match):
        """m^2 and 10^3 are not citations."""
        return bool(re.search(r"(?:\d|\b(?:[ckmn]?m|in|ft|s|px|R|x|O\(n))\s?$", text[:match.start()]))

    def find(self, sentence):
        if self.pattern:
            return self._by_number(sentence)
        if self.keyed:
            return self._by_key(sentence)
        return self._by_name(sentence)

    def _by_number(self, sentence):
        found = []
        for match in self.pattern.finditer(sentence):
            if re.fullmatch(r"\[\d{4}\]", match[0]):
                found.append(Citation(match[0], problem=f"Not in the reference list: {match[0][1:-1]}"))
                continue
            if not self._valid(match[0]) or ("[" not in match[0] and "(" not in match[0] and self._is_power(sentence, match)):
                continue
            citation = Citation(match[0])
            missing = []
            for number in _numbers(match[0]):
                if str(number) in self.labels:
                    citation.entries.append(self.labels[str(number)])
                else:
                    missing.append(str(number))
            if missing:
                citation.problem = f"Not in the reference list: {', '.join(missing)}"
            found.append(citation)
        return found

    def _by_key(self, sentence):
        found = []
        for match in re.finditer(r"\[([^\[\]]{3,200})\]", sentence):
            keys = [re.sub(r"[$^{}\s]|\\ast", "", key) for key in re.split(r"[,;]", match[1])]
            if not any(re.fullmatch(r"[A-Z][\w*+\u2217-]{0,9}\d\d[a-z]?", key) for key in keys):
                continue
            plain = {re.sub(r"\W", "", label): i for label, i in self.labels.items()}
            citation = Citation(match[0], [plain[k] for key in keys if (k := re.sub(r"\W", "", key)) in plain])
            missing = [key for key in keys if re.sub(r"\W", "", key) not in plain]
            if missing:
                citation.problem = f"Not in the reference list: {', '.join(missing)}"
            found.append(citation)
        return found

    def _by_name(self, sentence):
        found, taken = [], []
        for match in NARRATIVE.finditer(sentence):
            taken.append(match.span())
            found.append((match.start(), self._name_citation(match[0], [(match["names"], year) for year in re.findall(YEAR, match["years"])])))
        for match in PARENTHESES.finditer(sentence):
            if any(a <= match.start() < b for a, b in taken):
                continue
            pairs, names = [], ""
            for part in match[1].split(";"):
                for m in IN_PARENTHESES.finditer(part):
                    names = m["names"] if surnames(m["names"]) else names
                    pairs.append((names, m["year"]))
            citation = self._name_citation(match[0], pairs)
            if citation.entries or citation.problem:
                found.append((match.start(), citation))
        return [citation for _, citation in sorted(found, key=lambda pair: pair[0])]

    def _name_citation(self, marker, pairs):
        citation, problems = Citation(marker), []
        for names, year in pairs:
            result = find_by_author(names, year, self.entries)
            if result is None:
                continue  # a year without names, such as (2013-2030)
            entries, near = result
            shown = f"{re.sub(r'^[^A-Z]+', '', names).strip(' ,(')} {year}"
            if len(entries) == 1:
                citation.entries += [i for i in entries if i not in citation.entries]
                if near:
                    problems.append(f"Spelled differently in the reference list: {shown}")
            elif entries:
                problems.append(f"Fits {len(entries)} references: {shown}")
            else:
                problems.append(f"Not in the reference list: {shown}")
        citation.problem = "; ".join(problems)
        return citation


def link(introduction, entries):
    """Every sentence of the introduction with its citations."""
    linker = Linker(entries, introduction)
    sentences = []
    for number, paragraph in enumerate(part for part in re.split(r"\n\s*\n", introduction) if part.strip()):
        paragraph = re.sub(r"\s+", " ", paragraph).strip()
        for text in [paragraph] if paragraph.startswith("#") else split_sentences(paragraph):
            sentences.append(Sentence(text, number, linker.find(text)))
    return sentences
