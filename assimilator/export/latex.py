"""A draft as a LaTeX file, with its references as a BibTeX file."""
import re
import unicodedata

from .references import BOOKS, details, is_range, link_of

HEADINGS = {1: "section", 2: "subsection", 3: "subsubsection"}
SPECIAL = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "%": r"\%", "#": r"\#", "_": r"\_", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "<": r"\textless{}", ">": r"\textgreater{}", "|": r"\textbar{}"}
SIGNS = {"–": "--", "—": "---", "‐": "-", "‑": "-", "‒": "--", "“": "``", "”": "''", "„": r"\quotedblbase{}", "‘": "`", "’": "'", "…": r"\ldots{}", "\u00a0": "~", "\u202f": "~", "\u2009": r"\,", "\u200b": "", "\ufeff": "", "\u00ad": r"\-",
         "®": r"\textregistered{}", "©": r"\textcopyright{}", "™": r"\texttrademark{}", "•": r"\textbullet{}", "°": r"\textdegree{}", "€": r"\texteuro{}", "£": r"\pounds{}", "§": r"\S{}", "´": r"\textasciiacute{}", "¨": r"\textasciidieresis{}"}
LETTERS = {"ß": r"\ss", "ø": r"\o", "Ø": r"\O", "æ": r"\ae", "Æ": r"\AE", "œ": r"\oe", "Œ": r"\OE", "å": r"\aa", "Å": r"\AA", "ł": r"\l", "Ł": r"\L", "ı": r"\i", "đ": r"\dj", "Đ": r"\DJ", "ð": r"\dh", "Ð": r"\DH", "þ": r"\th", "Þ": r"\TH"}
ACCENTS = {"\u0300": "`", "\u0301": "'", "\u0302": "^", "\u0303": "~", "\u0304": "=", "\u0306": "u", "\u0307": ".", "\u0308": '"', "\u030a": "r", "\u030b": "H", "\u030c": "v", "\u0323": "d", "\u0327": "c", "\u0328": "k", "\u0331": "b"}
_GREEK = "alpha beta gamma delta varepsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho varsigma sigma tau upsilon varphi chi psi omega".split()
MATH = {chr(0x3b1 + place): f"\\{name}" for place, name in enumerate(_GREEK)} | {chr(0x391 + place): f"\\{name.removeprefix('var').title()}" for place, name in enumerate(_GREEK) if name.removeprefix("var") in "gamma delta theta lambda xi pi upsilon phi psi omega".split()}
MATH |= {"ο": "o", "ϕ": r"\phi", "ϵ": r"\epsilon", "ϑ": r"\vartheta", "µ": r"\mu", "∆": r"\Delta", "Ω": r"\Omega", "×": r"\times", "÷": r"\div", "±": r"\pm", "∓": r"\mp", "·": r"\cdot", "⋅": r"\cdot", "−": "-", "≤": r"\leq", "≥": r"\geq", "≈": r"\approx", "≠": r"\neq",
         "≡": r"\equiv", "∼": r"\sim", "≪": r"\ll", "≫": r"\gg", "→": r"\rightarrow", "←": r"\leftarrow", "↔": r"\leftrightarrow", "⇒": r"\Rightarrow", "∞": r"\infty", "∈": r"\in", "∑": r"\sum", "∏": r"\prod", "∫": r"\int", "∂": r"\partial", "∇": r"\nabla", "√": r"\surd",
         "∝": r"\propto", "〈": r"\langle", "〉": r"\rangle", "\u3008": r"\langle", "\u3009": r"\rangle", "⟨": r"\langle", "⟩": r"\rangle", "′": "'", "½": r"\frac{1}{2}", "¼": r"\frac{1}{4}", "¾": r"\frac{3}{4}"}
MATH |= {sign: f"^{{{digit}}}" for sign, digit in zip("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ", "0123456789+-n")} | {sign: f"_{{{digit}}}" for sign, digit in zip("₀₁₂₃₄₅₆₇₈₉", "0123456789")}


def _letter(sign, ascii_only):
    """A letter with an accent as a command, or None if there is no command for it."""
    if not ascii_only and ord(sign) <= 0x17F or sign in "ȘșȚț" and not ascii_only:
        return sign  # LaTeX reads these as they are
    if sign in LETTERS:
        return f"{{{LETTERS[sign]}}}"
    base, *marks = unicodedata.normalize("NFD", sign)
    if not marks or not base.isascii() or any(mark not in ACCENTS for mark in marks):
        return {"Ș": r"\c{S}", "ș": r"\c{s}", "Ț": r"\c{T}", "ț": r"\c{t}"}.get(sign)
    for mark in marks:
        base = f"\\{ACCENTS[mark]}{{{base}}}"
    return f"{{{base}}}"


def escape(text, strange, ascii_only=False):
    """The text for LaTeX. ascii_only: accents as commands, because BibTeX cuts other letters apart when it shortens names. strange: gets the signs that LaTeX may not know."""
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r'(^|[\s(\[])"', r"\1“", text).replace('"', "”")
    parts = []
    for sign in text:
        if sign in SPECIAL:
            parts.append(SPECIAL[sign])
        elif sign.isascii():
            parts.append(sign)
        elif sign in SIGNS:
            parts.append(SIGNS[sign])
        elif sign in MATH:
            parts.append(f"${MATH[sign]}$")
        else:
            letter = f"\\{ACCENTS[sign]}{{}}" if sign in ACCENTS else _letter(sign, ascii_only)
            if letter is None:
                strange.add(sign)
            parts.append(letter or sign)
    return "".join(parts)


def formula(text, strange):
    parts = []
    for sign in re.sub(r"(?<!\\)([%#&])", r"\\\1", text) if "\\begin" not in text else text:
        if not sign.isascii():
            if sign in MATH:
                sign = f"{MATH[sign]} "
            elif sign in SIGNS:
                sign = {"–": "-", "—": "-", "\u00a0": " ", "°": r"^{\circ}"}.get(sign, sign)
            else:
                strange.add(sign)
        parts.append(sign)
    return f"${''.join(parts).strip()}$"


def keys(works):
    """A key for each work, such as kim2019automated. Each one is there only once."""
    found = []
    for work in works:
        record = details(work)
        if record:
            family = record["authors"][0][0] if record["authors"] else ""
            word = next((word for word in re.findall(r"[^\W\d_]+", record["title"]) if len(word) > 3), "")
            name = "".join(_letters(part) for part in (family, record["year"], word))
        else:
            name = ""
        name = name or f"work{work.get('id', len(found) + 1)}"
        key, number = name, 1
        while key in found:
            number += 1
            key = f"{name}-{number}"
        found.append(key)
    return found


def _letters(text):
    text = "".join(LETTERS[sign][1:] if sign in LETTERS else sign for sign in text)
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower())


def _with_links(text, strange):
    parts, at = [], 0
    for match in re.finditer(r"https?://[^\s{}\\]*[^\s{}\\.,;:)\]]", text):
        parts += [escape(text[at:match.start()], strange, True), f"\\url{{{match[0]}}}"]
        at = match.end()
    return "".join(parts) + escape(text[at:], strange, True)


def entry(work, key, strange):
    """One work for the BibTeX file, with only what is known about it."""
    record = details(work)
    if not record:
        text = " ".join((work.get("text") or "").split())
        return f"% The details were not found online. This is how it stands in your papers. Complete it yourself.\n@misc{{{key},\n  note = {{{_with_links(text, strange) or 'The details of this work are missing.'}}}\n}}"
    kind = record["type"]
    fields = {"author": " and ".join(f"{escape(family, strange, True)}, {escape(given, strange, True)}" if given else f"{{{escape(family, strange, True)}}}" for family, given in record["authors"]),
              "title": f"{{{escape(record['title'], strange, True)}}}"}  # twice in braces, so that no style changes its capital letters
    container, publisher = (escape(record[name], strange, True) for name in ("container", "publisher"))
    if record["arxiv"] and not record["doi"]:
        name, own = "article", {"journal": f"arXiv preprint arXiv:{escape(record['arxiv'], strange, True)}"}
    elif kind == "journal-article" and container:
        name, own = "article", {"journal": container}
    elif kind == "proceedings-article" and container:
        name, own = "inproceedings", {"booktitle": container, "publisher": publisher}
    elif kind in ("book-chapter", "book-section", "reference-entry") and container:
        name, own = "incollection", {"booktitle": container, "publisher": publisher}
    elif kind in BOOKS and publisher:
        name, own = "book", {"publisher": publisher, "series": container}
    elif kind == "report" and publisher:
        name, own = "techreport", {"institution": publisher}
    else:
        name, own = "misc", {"howpublished": container or publisher}
    pages = re.sub(r"\s*[-–—]+\s*", "--", record["pages"]) if is_range(record["pages"]) else record["pages"]
    fields |= own | {"volume": escape(record["volume"], strange, True), "number": escape(record["issue"], strange, True), "pages": escape(pages, strange, True), "year": record["year"], "doi": record["doi"]}
    if not record["doi"]:
        fields["url"] = link_of(record)
    lines = ",\n".join(f"  {field} = {{{value}}}" for field, value in fields.items() if value)
    return (f"% {' '.join(record['check'].split())}\n" if record["check"] else "") + f"@{name}{{{key},\n{lines}\n}}"


def document(blocks, numbers, works, bibliography):
    """The LaTeX file, the BibTeX file and notes for the user."""
    strange, names = set(), dict(zip(numbers, keys(works)))
    lines = []
    for block in blocks:
        text = ""
        for kind, content in block.parts:
            if kind == "cite":
                text = f"{text.rstrip(' ~')}~" if text.endswith((" ", "~")) else text
                text += f"\\cite{{{','.join(names[work] for work in content)}}}"
            else:
                text += formula(content, strange) if kind == "math" else escape(content, strange)
        lines.append(f"\\{HEADINGS[block.level]}{{{text.strip()}}}" if block.level else text.strip())
    entries = "\n\n".join(entry(work, names[number], strange) for number, work in zip(numbers, works))
    tex = "\n\n".join([PREAMBLE, *lines, *([f"\\bibliographystyle{{IEEEtran}}\n\\bibliography{{{bibliography}}}"] if works else []), "\\end{document}"]) + "\n"
    notes = [f"LaTeX may not know these signs: {' '.join(sorted(strange))}. If they are missing in the PDF, use XeLaTeX or LuaLaTeX."] if strange else []
    return tex, entries + "\n" if entries else "", notes


PREAMBLE = r"""% To make a PDF: pdflatex, bibtex, pdflatex, pdflatex. Or upload this file and the .bib file to Overleaf.
\documentclass{article}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{amsmath,amssymb}
\usepackage{cite}
\usepackage{url}

\begin{document}"""
