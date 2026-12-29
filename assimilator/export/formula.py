"""Turns simple LaTeX formulas into formulas that Word can edit."""
import re
from xml.sax.saxutils import escape

from .latex import MATH

SIGNS = {command: sign for sign, command in reversed(MATH.items()) if re.fullmatch(r"\\[A-Za-z]+", command)}
SIGNS |= {"\\epsilon": "ϵ", "\\varepsilon": "ε", "\\phi": "ϕ", "\\varphi": "φ", "\\varsigma": "ς", "\\le": "≤", "\\ge": "≥", "\\ne": "≠", "\\to": "→", "\\ldots": "…", "\\dots": "…", "\\cdots": "⋯", "\\ast": "∗", "\\star": "⋆", "\\circ": "∘", "\\prime": "′", "\\ell": "ℓ", "\\simeq": "≃", "\\cup": "∪", "\\cap": "∩",
          "\\subset": "⊂", "\\subseteq": "⊆", "\\notin": "∉", "\\forall": "∀", "\\exists": "∃", "\\mid": "|", "\\vert": "|", "\\Vert": "‖", "\\|": "‖", "\\{": "{", "\\}": "}", "\\%": "%", "\\#": "#", "\\&": "&", "\\_": "_", "\\$": "$", "\\langle": "⟨", "\\rangle": "⟩", "\\lfloor": "⌊", "\\rfloor": "⌋", "\\lceil": "⌈", "\\rceil": "⌉", "\\odot": "⊙", "\\otimes": "⊗", "\\oplus": "⊕"}
SPACES = {"\\,": "\u2009", "\\:": "\u2005", "\\;": "\u2004", "\\ ": " ", "~": " ", "\\quad": "\u2003", "\\qquad": "\u2003\u2003", "\\!": ""}
WORDS = set("log ln exp sin cos tan max min arg lim sup inf det dim gcd Pr mod".split())
STYLES = {"text": "p", "mathrm": "p", "rm": "p", "operatorname": "p", "textrm": "p", "mathbf": "b", "boldsymbol": "bi", "bm": "bi", "textbf": "b", "mathit": "i"}
SCRIPTS = {"mathbb": "double-struck", "mathcal": "script", "mathfrak": "fraktur"}
ACCENTS = {"hat": "\u0302", "widehat": "\u0302", "tilde": "\u0303", "widetilde": "\u0303", "bar": "\u0305", "overline": "\u0305", "vec": "\u20d7", "dot": "\u0307", "ddot": "\u0308"}
IGNORED = {"\\left", "\\right", "\\big", "\\Big", "\\bigl", "\\bigr", "\\Bigl", "\\Bigr", "\\displaystyle", "\\textstyle", "\\limits", "\\nolimits"}


class Unknown(Exception):
    """The formula has a command that is not known here."""


def _run(text, style="", script=""):
    about = (f'<m:scr m:val="{script}"/>' if script else "") + (f'<m:sty m:val="{style}"/>' if style else "")
    return f'<m:r>{f"<m:rPr>{about}</m:rPr>" if about else ""}<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/></w:rPr><m:t xml:space="preserve">{escape(text)}</m:t></m:r>' if text else ""


class _Reader:
    def __init__(self, text):
        self.tokens, self.at = re.findall(r"\\[A-Za-z]+\*?|\\.|\s+|[^\\]", text), 0

    def next(self):
        while self.at < len(self.tokens) and self.tokens[self.at].isspace():
            self.at += 1
        return self.tokens[self.at] if self.at < len(self.tokens) else None

    def take(self):
        token = self.next()
        if token is None:
            raise Unknown
        self.at += 1
        return token

    def raw(self):
        """The plain text of an argument, with its spaces."""
        if self.take() != "{":
            return self.tokens[self.at - 1]
        begin, depth = self.at, 1
        while depth:
            if self.at >= len(self.tokens):
                raise Unknown
            depth += {"{": 1, "}": -1}.get(self.tokens[self.at], 0)
            self.at += 1
        text = "".join(SPACES.get(token, SIGNS.get(token, token)) for token in self.tokens[begin:self.at - 1] if token not in "{}")
        if "\\" in text:
            raise Unknown
        return text

    def argument(self):
        if self.next() == "{":
            self.take()
            return self.row("}")
        return self.atom()

    def row(self, end=None):
        """Everything up to the end, with powers and indices at what they belong to."""
        parts = []
        while (token := self.next()) != end:
            if token is None:
                raise Unknown
            if token in "^_" and token:
                base, low, high = parts.pop() if parts else "", "", ""
                while (mark := self.next()) in ("^", "_"):
                    self.take()
                    if low if mark == "_" else high:
                        raise Unknown
                    low, high = (self.argument(), high) if mark == "_" else (low, self.argument())
                base = base or _run("\u200b")  # Word shows a box where nothing is
                name = "sSubSup" if low and high else "sSub" if low else "sSup"
                parts.append(f"<m:{name}><m:e>{base}</m:e>{f'<m:sub>{low}</m:sub>' if low else ''}{f'<m:sup>{high}</m:sup>' if high else ''}</m:{name}>")
            else:
                parts.append(self.atom())
        if end:
            self.take()
        return "".join(parts)

    def atom(self):
        token = self.take()
        if token == "{":
            return self.row("}")
        if token in SPACES:
            return _run(SPACES[token])
        if token in IGNORED:
            return ""
        if token in SIGNS:
            return _run(SIGNS[token])
        if token == "'":
            return _run("′")
        if not token.startswith("\\"):
            if token in "}&":
                raise Unknown
            if token.isdigit():  # a number stays together
                while self.at < len(self.tokens) and re.fullmatch(r"[\d.,]", self.tokens[self.at]) and re.match(r"[.,]?\d", "".join(self.tokens[self.at:self.at + 2])):
                    token += self.take()
            return _run("−" if token == "-" else token)
        name = token[1:].rstrip("*")
        if name in WORDS:
            return _run(name, "p")
        if name in STYLES:
            return _run(self.raw(), STYLES[name])
        if name in SCRIPTS:
            return _run(self.raw(), script=SCRIPTS[name])
        if name in ACCENTS:
            return f'<m:acc><m:accPr><m:chr m:val="{ACCENTS[name]}"/></m:accPr><m:e>{self.argument()}</m:e></m:acc>'
        if name in ("frac", "dfrac", "tfrac"):
            return f"<m:f><m:num>{self.argument()}</m:num><m:den>{self.argument()}</m:den></m:f>"
        if name == "sqrt" and self.next() != "[":
            return f'<m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/><m:e>{self.argument()}</m:e></m:rad>'
        raise Unknown


def for_word(text):
    """The formula for Word, or None if it has something that is not known here."""
    try:
        inside = _Reader(text).row()
    except Unknown:
        return None
    return f"<m:oMath>{inside}</m:oMath>" if inside else None
