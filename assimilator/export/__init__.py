"""Saves a draft as a Word or LaTeX file with its references."""
import os
import re
import tempfile
import unicodedata
from pathlib import Path

from . import latex, word
from .references import missing
from .text import read

RESERVED = re.compile(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)", re.I)


class ExportError(Exception):
    """The message can be shown to the user."""


def file_name(name, kind):
    """The name as every computer accepts it. LaTeX does not work well with spaces and accents."""
    name = re.sub(r"\.(docx|tex|bib)$", "", name.strip(), flags=re.I)
    if kind == "latex":
        name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
        name = re.sub(r"[^A-Za-z0-9_]+", "-", name).strip("-")
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name).strip(" .")[:100].strip(" .")
    return f"{name or 'introduction'}{' text' if RESERVED.match(name) else ''}".replace(" ", "-" if kind == "latex" else " ")


def files_of(name, kind):
    base = file_name(name, kind)
    return [f"{base}.docx"] if kind == "word" else [f"{base}.tex", f"{base}.bib"]


def make(draft, kind, name):
    """The files of a draft as {name: content}, and what the user should know about them."""
    blocks, numbers = read(draft["text"])
    works = [draft["works"].get(str(work)) or {"record": {}, "text": "", "id": work} for work in numbers]
    names = files_of(name, kind)
    if kind == "word":
        content, notes = word.document(blocks, numbers, works)
        contents = [content]
    else:
        text, bibliography, notes = latex.document(blocks, numbers, works, names[1].removesuffix(".bib"))
        contents = [text.encode("utf-8"), bibliography.encode("utf-8")]
    return dict(zip(names, contents)), missing(works) + notes


def save(files, folder):
    """Write all files or none. Files with the same names are replaced, so ask the user before."""
    folder, made = Path(folder), []
    try:
        for name, content in files.items():
            handle, path = tempfile.mkstemp(prefix=".introsynth-", dir=folder)
            made.append(path)
            with os.fdopen(handle, "wb") as file:
                file.write(content)
        for path, name in zip(made, files):
            os.replace(path, folder / name)
    except PermissionError:
        raise ExportError("The file could not be saved. If it is open in another program, close it there. Otherwise choose another folder.") from None
    except OSError as error:
        raise ExportError(f"The file could not be saved: {error.strerror or error}. Choose another folder.") from None
    finally:
        for path in made:
            Path(path).unlink(missing_ok=True)
