"""One project is one SQLite file."""
import json
import sqlite3
import threading
import time
from difflib import SequenceMatcher
from pathlib import Path

from .extraction.slicer import title_of

SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
    id INTEGER PRIMARY KEY,
    file TEXT NOT NULL UNIQUE,     -- file name inside the folder of papers
    sha256 TEXT NOT NULL,
    mode TEXT NOT NULL,            -- the user's choice: auto, best or faster
    reader TEXT NOT NULL,          -- the reader that was used
    state TEXT NOT NULL,           -- ok, review or failed
    introduction TEXT NOT NULL,
    flags TEXT NOT NULL,           -- JSON: [{code, message}]
    removed TEXT NOT NULL,         -- JSON: [[reason, line]], what the clean-up took out
    markdown TEXT NOT NULL,        -- the reader's full output
    pages INTEGER NOT NULL,
    pages_read INTEGER NOT NULL,
    scanned INTEGER NOT NULL,
    seconds REAL NOT NULL,
    extracted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS works (  -- each work once, however many papers cite it
    id INTEGER PRIMARY KEY AUTOINCREMENT,  -- unique in the project and never used again
    source TEXT NOT NULL,          -- where the details come from: crossref, arxiv or printed
    doi TEXT NOT NULL,
    arxiv TEXT NOT NULL,
    record TEXT NOT NULL,          -- JSON: title, authors, year and so on; {} if only the printed text is known
    text TEXT NOT NULL             -- the reference as one of the papers prints it
);
CREATE TABLE IF NOT EXISTS entries (  -- one line of one paper's reference list
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    paper_id INTEGER NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    label TEXT,                    -- as printed, such as 12; the same label means something else in another paper
    text TEXT NOT NULL,
    work_id INTEGER REFERENCES works(id)
);
CREATE INDEX IF NOT EXISTS entries_paper ON entries(paper_id);
CREATE TABLE IF NOT EXISTS sentences (
    id INTEGER PRIMARY KEY,
    paper_id INTEGER NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    paragraph INTEGER NOT NULL,
    text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS sentences_paper ON sentences(paper_id);
CREATE TABLE IF NOT EXISTS citations (
    id INTEGER PRIMARY KEY,
    sentence_id INTEGER NOT NULL REFERENCES sentences(id) ON DELETE CASCADE,
    marker TEXT NOT NULL,          -- as printed, such as [3, 4]
    problem TEXT NOT NULL          -- what the user should check, or empty
);
CREATE INDEX IF NOT EXISTS citations_sentence ON citations(sentence_id);
CREATE TABLE IF NOT EXISTS cited_entries (
    citation_id INTEGER NOT NULL REFERENCES citations(id) ON DELETE CASCADE,
    entry_id INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    PRIMARY KEY (citation_id, entry_id)
);
CREATE INDEX IF NOT EXISTS cited_entries_entry ON cited_entries(entry_id);
CREATE TABLE IF NOT EXISTS choices (  -- the references that the user chose for a citation; kept when the paper is linked again
    paper_id INTEGER NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    sentence TEXT NOT NULL,
    marker TEXT NOT NULL,
    entries TEXT NOT NULL,         -- JSON: [[label, text]], empty if none fits
    PRIMARY KEY (paper_id, sentence, marker)
);
CREATE TABLE IF NOT EXISTS settled (  -- unclear citations that the app has settled itself
    paper_id INTEGER NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    sentence TEXT NOT NULL,
    marker TEXT NOT NULL,
    entries TEXT NOT NULL,         -- JSON: [[label, text]]
    note TEXT NOT NULL,            -- why
    problem TEXT NOT NULL,         -- what is still unclear, or empty
    PRIMARY KEY (paper_id, sentence, marker)
);
CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prompt TEXT NOT NULL,          -- the user's request
    length INTEGER NOT NULL,       -- the words that the user asked for
    model TEXT NOT NULL,
    model_name TEXT NOT NULL,
    created INTEGER NOT NULL,      -- seconds since 1970
    state TEXT NOT NULL DEFAULT 'writing',  -- writing, done, stopped or failed
    error TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL DEFAULT '', -- cites works by ID, such as [W12, W40]
    works TEXT NOT NULL DEFAULT '{}',  -- JSON: the cited works as they were then, so that the draft stays complete
    problems TEXT NOT NULL DEFAULT '[]',  -- JSON: [{code, message, text}]
    cost REAL                      -- dollars; NULL if it is not known
);
CREATE TABLE IF NOT EXISTS marks (  -- citations of drafts that the user has compared with their source
    family INTEGER NOT NULL,       -- the draft, with all its versions
    work INTEGER NOT NULL,
    claim TEXT NOT NULL,           -- the sentence without its citations
    fits INTEGER NOT NULL,         -- 1, or 0 if the source does not support the sentence
    PRIMARY KEY (family, work, claim)
);
CREATE TABLE IF NOT EXISTS kept (  -- what the app found in a draft and the user wants to keep as it is
    family INTEGER NOT NULL,       -- the draft, with all its versions
    code TEXT NOT NULL,            -- what was found, such as close
    claim TEXT NOT NULL,           -- the sentence without its citations
    PRIMARY KEY (family, code, claim)
);
CREATE TABLE IF NOT EXISTS info (  -- about the project: name and folder
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lookups (  -- answers of online services
    question TEXT PRIMARY KEY,
    answer TEXT NOT NULL
);
"""
VERSION = 8
SAME_SENTENCE = 0.7  # a sentence that the user has corrected is still the same one


class Project:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        if version > VERSION:
            self._db.close()
            raise ValueError("This project was made with a newer version of the app.")
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.executescript(SCHEMA)
        if version < 2:
            self._db.execute("ALTER TABLE papers ADD COLUMN work_id INTEGER REFERENCES works(id)")
        if version < 3:
            with self._db:
                self._db.execute("ALTER TABLE papers ADD COLUMN title TEXT NOT NULL DEFAULT ''")
                self._db.execute("ALTER TABLE papers ADD COLUMN review TEXT NOT NULL DEFAULT ''")  # the user's decision: accepted or excluded
                self._db.execute("ALTER TABLE papers ADD COLUMN edited TEXT")  # the introduction as corrected by the user, or NULL
                rows = self._db.execute("SELECT id, markdown FROM papers").fetchall()
                self._db.executemany("UPDATE papers SET title = ? WHERE id = ?", [(title_of(row["markdown"]), row["id"]) for row in rows])
        if version < 4:
            self._db.execute("ALTER TABLE citations ADD COLUMN chosen INTEGER NOT NULL DEFAULT 0")  # 1: linked by the user
        if version < 5:
            self._db.execute("ALTER TABLE citations ADD COLUMN note TEXT NOT NULL DEFAULT ''")  # why the app linked an unclear citation
        if version < 6:  # follow-up changes: each one makes a new version of the draft
            self._db.execute("ALTER TABLE drafts ADD COLUMN family INTEGER")  # the ID of the first version, or NULL if it is this one
            self._db.execute("ALTER TABLE drafts ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
            self._db.execute("ALTER TABLE drafts ADD COLUMN parent INTEGER")  # the version that was changed
            self._db.execute("ALTER TABLE drafts ADD COLUMN change TEXT NOT NULL DEFAULT ''")  # what the user asked for
            self._db.execute("ALTER TABLE drafts ADD COLUMN part TEXT NOT NULL DEFAULT ''")  # the selected sentences, or empty: the whole draft
            self._db.execute("ALTER TABLE drafts ADD COLUMN planned REAL NOT NULL DEFAULT 0")  # the estimated cost, for a change whose cost is not known
        if version < 7:
            self._db.execute("ALTER TABLE drafts ADD COLUMN edited INTEGER NOT NULL DEFAULT 0")  # when the user edited this version by hand, or 0
        if version < 8:
            self._db.execute("ALTER TABLE drafts ADD COLUMN questions TEXT NOT NULL DEFAULT '[]'")  # JSON: questions about the draft for the user to think about
        self._db.execute(f"PRAGMA user_version = {VERSION}")

    def save(self, result):
        """Add a result, or replace the earlier one for the same file, with its review. The paper keeps its ID."""
        row = {
            "file": result.file, "sha256": result.sha256, "mode": result.mode, "reader": result.reader,
            "state": result.state, "introduction": result.introduction, "markdown": result.markdown,
            "flags": json.dumps([{"code": flag.code, "message": flag.message} for flag in result.flags]),
            "removed": json.dumps(result.removed), "pages": result.pages, "pages_read": result.pages_read,
            "scanned": int(result.scanned), "seconds": result.seconds, "title": title_of(result.markdown),
        }
        names = ", ".join(row)
        marks = ", ".join(f":{name}" for name in row)
        changes = ", ".join(f"{name} = excluded.{name}" for name in row if name != "file")
        with self._lock, self._db:
            self._db.execute(
                f"INSERT INTO papers ({names}) VALUES ({marks}) "
                f"ON CONFLICT(file) DO UPDATE SET {changes}, review = '', edited = NULL, extracted_at = CURRENT_TIMESTAMP",
                row,
            )

    def papers(self):
        with self._lock:
            rows = self._db.execute("SELECT * FROM papers ORDER BY file").fetchall()
        return [{**row, "flags": json.loads(row["flags"]), "removed": json.loads(row["removed"])} for row in map(dict, rows)]

    def overview(self):
        """What a list of papers shows, without the long texts. cited: different references, so [1-4] counts as four."""
        query = """
            SELECT p.id, p.file, p.title, p.reader, p.state, p.review, p.flags, p.pages, p.scanned, p.edited IS NOT NULL AS edited,
                COALESCE(p.edited, p.introduction) AS text,
                (SELECT COUNT(DISTINCT x.entry_id) FROM cited_entries x JOIN entries e ON e.id = x.entry_id WHERE e.paper_id = p.id) AS cited,
                (SELECT COUNT(*) FROM sentences s JOIN citations c ON c.sentence_id = s.id WHERE s.paper_id = p.id AND c.problem != '') AS unclear,
                EXISTS (SELECT 1 FROM sentences s JOIN citations c ON c.sentence_id = s.id WHERE s.paper_id = p.id AND c.chosen) AS chosen
            FROM papers p ORDER BY p.file"""
        with self._lock:
            rows = list(map(dict, self._db.execute(query)))
        return [{**row, "words": len(row.pop("text").split()), "flags": json.loads(row["flags"])} for row in rows]

    def paper(self, paper_id):
        """One paper, or None."""
        with self._lock:
            row = self._db.execute("SELECT * FROM papers WHERE id = ?", (paper_id,)).fetchone()
        return {**row, "flags": json.loads(row["flags"]), "removed": json.loads(row["removed"])} if (row := row and dict(row)) else None

    def text(self, paper_id):
        """The introduction, as corrected by the user if they did."""
        with self._lock:
            row = self._db.execute("SELECT COALESCE(edited, introduction) FROM papers WHERE id = ?", (paper_id,)).fetchone()
        return row[0] if row else ""

    def set_review(self, paper_id, review):
        """Save the user's decision: accepted, excluded or "" for none."""
        with self._lock, self._db:
            self._db.execute("UPDATE papers SET review = ? WHERE id = ?", (review, paper_id))

    def set_text(self, paper_id, text):
        """Save the user's version of an introduction. None goes back to the extracted text."""
        with self._lock, self._db:
            self._db.execute("UPDATE papers SET edited = ? WHERE id = ?", (text, paper_id))

    def info(self):
        with self._lock:
            return dict(map(tuple, self._db.execute("SELECT key, value FROM info")))

    def set_info(self, **values):
        with self._lock, self._db:
            self._db.executemany("INSERT OR REPLACE INTO info VALUES (?, ?)", values.items())

    def touch(self):
        """Remember when the user or a run changed the project last. The date of the file also changes when the project is only opened."""
        self.set_info(changed=str(int(time.time())))

    def save_references(self, paper_id, entries, sentences):
        """Save a paper's reference list and its linked sentences. Unchanged entries keep their IDs."""
        with self._lock, self._db:
            old = self._db.execute("SELECT id, label, text FROM entries WHERE paper_id = ? ORDER BY position", (paper_id,)).fetchall()
            self._db.execute("DELETE FROM sentences WHERE paper_id = ?", (paper_id,))
            if [(row["label"], row["text"]) for row in old] == [(entry.label, entry.text) for entry in entries]:
                ids = [row["id"] for row in old]
            else:
                self._db.execute("DELETE FROM entries WHERE paper_id = ?", (paper_id,))
                add = "INSERT INTO entries (paper_id, position, label, text) VALUES (?, ?, ?, ?)"
                ids = [self._db.execute(add, (paper_id, i, entry.label, entry.text)).lastrowid for i, entry in enumerate(entries)]
            choices = self._saved(paper_id, "SELECT sentence, marker, entries, '' AS note, '' AS problem FROM choices WHERE paper_id = ?", entries, sentences)
            settled = self._saved(paper_id, "SELECT sentence, marker, entries, note, problem FROM settled WHERE paper_id = ?", entries, sentences)
            for sentence in sentences:
                add = "INSERT INTO sentences (paper_id, paragraph, text) VALUES (?, ?, ?)"
                sentence_id = self._db.execute(add, (paper_id, sentence.paragraph, sentence.text)).lastrowid
                for citation in sentence.citations:
                    choice = choices(sentence.text, citation.marker)
                    other = choice or (settled(sentence.text, citation.marker) if citation.problem else None)
                    linked, note, problem = other or (citation.entries, citation.note, citation.problem)
                    add = "INSERT INTO citations (sentence_id, marker, problem, chosen, note) VALUES (?, ?, ?, ?, ?)"
                    citation_id = self._db.execute(add, (sentence_id, citation.marker, problem, choice is not None, note)).lastrowid
                    pairs = [(citation_id, ids[i]) for i in dict.fromkeys(linked)]
                    self._db.executemany("INSERT INTO cited_entries VALUES (?, ?)", pairs)

    def _saved(self, paper_id, query, entries, sentences):
        """A function that gives what was saved for a citation, (entries, note, problem), or None."""
        places = {(entry.label, entry.text): i for i, entry in enumerate(entries)}
        saved = {}
        for row in self._db.execute(query, (paper_id,)):
            chosen = [places.get(tuple(entry)) for entry in json.loads(row["entries"])]
            if None not in chosen:  # otherwise the reference list has changed, and it has to be decided again
                saved[row["sentence"], row["marker"]] = chosen, row["note"], row["problem"]
        now = {sentence.text for sentence in sentences}
        changed = [key for key in saved if key[0] not in now]

        def find(sentence, marker):
            if (sentence, marker) in saved:
                return saved[sentence, marker]
            like = [key for key in changed if key[1] == marker and SequenceMatcher(None, key[0], sentence, autojunk=False).ratio() >= SAME_SENTENCE]
            return saved[like[0]] if len(like) == 1 else None

        return find

    def save_settled(self, paper_id, entries, settled):
        """Replace what the app has settled in a paper. It takes effect when the paper is linked again."""
        rows = [
            (paper_id, item.sentence, item.marker, json.dumps([[entries[i].label, entries[i].text] for i in item.entries], ensure_ascii=False), item.note, item.problem)
            for item in settled]
        with self._lock, self._db:
            self._db.execute("DELETE FROM settled WHERE paper_id = ?", (paper_id,))
            self._db.executemany("INSERT OR REPLACE INTO settled VALUES (?, ?, ?, ?, ?, ?)", rows)

    def set_choice(self, paper_id, sentence, marker, entry_ids):
        """Keep the user's choice for a citation. None forgets it. It takes effect when the paper is linked again."""
        with self._lock, self._db:
            for row in self._db.execute("SELECT sentence FROM choices WHERE paper_id = ? AND marker = ?", (paper_id, marker)).fetchall():
                if SequenceMatcher(None, row["sentence"], sentence, autojunk=False).ratio() >= SAME_SENTENCE and (
                        row["sentence"] == sentence or not self._db.execute("SELECT 1 FROM sentences WHERE paper_id = ? AND text = ?", (paper_id, row["sentence"])).fetchone()):
                    self._db.execute("DELETE FROM choices WHERE paper_id = ? AND marker = ? AND sentence = ?", (paper_id, marker, row["sentence"]))
            if entry_ids is not None:
                rows = {row["id"]: [row["label"], row["text"]] for row in self._db.execute("SELECT id, label, text FROM entries WHERE paper_id = ?", (paper_id,))}
                chosen = json.dumps([rows[i] for i in entry_ids], ensure_ascii=False)
                self._db.execute("INSERT INTO choices VALUES (?, ?, ?, ?)", (paper_id, sentence, marker, chosen))

    def entries(self, paper_id=None):
        """The reference list entries of one paper or of all, with cited = 1 if an introduction cites them."""
        query = "SELECT *, EXISTS (SELECT 1 FROM cited_entries WHERE entry_id = entries.id) AS cited FROM entries WHERE :id IS NULL OR paper_id = :id ORDER BY paper_id, position"
        with self._lock:
            return list(map(dict, self._db.execute(query, {"id": paper_id})))

    def save_works(self, works):
        """Save the works and connect entries and papers to them. A work that is already known keeps its ID."""
        with self._lock, self._db:
            by_entry = dict(self._db.execute("SELECT id, work_id FROM entries").fetchall())
            by_paper = dict(self._db.execute("SELECT id, work_id FROM papers").fetchall())
            taken = set()
            for work in works:
                old = {by_entry.get(i) for i in work["entries"]} | {by_paper.get(i) for i in work["papers"]}
                work_id = min(old - taken - {None}, default=None)
                record = work["record"] or {}
                row = (record.get("source", "printed"), record.get("doi", ""), record.get("arxiv", ""), json.dumps(record, ensure_ascii=False), work["text"])
                if work_id is None:
                    work_id = self._db.execute("INSERT INTO works (source, doi, arxiv, record, text) VALUES (?, ?, ?, ?, ?)", row).lastrowid
                else:
                    self._db.execute("UPDATE works SET source = ?, doi = ?, arxiv = ?, record = ?, text = ? WHERE id = ?", (*row, work_id))
                taken.add(work_id)
                self._db.executemany("UPDATE entries SET work_id = ? WHERE id = ?", [(work_id, i) for i in work["entries"]])
                self._db.executemany("UPDATE papers SET work_id = ? WHERE id = ?", [(work_id, i) for i in work["papers"]])
            self._db.execute("DELETE FROM works WHERE id NOT IN (SELECT work_id FROM entries WHERE work_id IS NOT NULL UNION SELECT work_id FROM papers WHERE work_id IS NOT NULL)")

    def rows_of(self, paper_ids):
        """Everything that is known about these papers, to copy it into another project."""
        marks = ", ".join("?" * len(paper_ids))
        parts = {
            "papers": f"SELECT * FROM papers WHERE id IN ({marks}) ORDER BY id",
            "entries": f"SELECT * FROM entries WHERE paper_id IN ({marks}) ORDER BY id",
            "sentences": f"SELECT * FROM sentences WHERE paper_id IN ({marks}) ORDER BY id",
            "citations": f"SELECT * FROM citations WHERE sentence_id IN (SELECT id FROM sentences WHERE paper_id IN ({marks})) ORDER BY id",
            "cited_entries": f"SELECT x.* FROM cited_entries x JOIN entries e ON e.id = x.entry_id WHERE e.paper_id IN ({marks}) ORDER BY x.rowid",
            "choices": f"SELECT * FROM choices WHERE paper_id IN ({marks})",
            "settled": f"SELECT * FROM settled WHERE paper_id IN ({marks})",
        }
        with self._lock:
            found = {table: list(map(dict, self._db.execute(query, tuple(paper_ids)))) for table, query in parts.items()}
            works = {row["work_id"] for table in ("papers", "entries") for row in found[table]} - {None}
            return {**found, "works": [row for row in map(dict, self._db.execute("SELECT * FROM works ORDER BY id")) if row["id"] in works]}

    def add_papers(self, rows, files):
        """Copy papers of another project, rows from rows_of. files: their new file names by ID. Everything gets a new ID here."""
        ids = {"works": {}, "papers": {}, "entries": {}, "sentences": {}, "citations": {}}
        links = {"work_id": "works", "paper_id": "papers", "entry_id": "entries", "sentence_id": "sentences", "citation_id": "citations"}
        with self._lock, self._db:
            for table in ("works", "papers", "entries", "sentences", "citations", "cited_entries", "choices", "settled"):
                for row in rows[table]:
                    new = {name: ids[links[name]][value] if name in links and value is not None else value for name, value in row.items() if name != "id"}
                    if table == "papers":
                        new.update(file=files[row["id"]], markdown="")  # the reader's full text stays in the first project, to save space
                    number = self._db.execute(f"INSERT INTO {table} ({', '.join(new)}) VALUES ({', '.join('?' * len(new))})", tuple(new.values())).lastrowid
                    if table in ids:
                        ids[table][row["id"]] = number

    def works(self):
        """All works. collected: it is one of the user's papers. cited_by: how many introductions cite it."""
        query = """
            SELECT works.*, EXISTS (SELECT 1 FROM papers WHERE work_id = works.id) AS collected,
                (SELECT COUNT(DISTINCT entries.paper_id) FROM entries JOIN cited_entries ON entry_id = entries.id WHERE work_id = works.id) AS cited_by
            FROM works ORDER BY id"""
        with self._lock:
            return [{**row, "record": json.loads(row["record"])} for row in map(dict, self._db.execute(query))]

    def some_works(self, ids):
        """{ID: what is needed to show the work}."""
        marks = ", ".join("?" * len(ids))
        with self._lock:
            rows = self._db.execute(f"SELECT id, source, doi, arxiv, record, text FROM works WHERE id IN ({marks})", tuple(ids)).fetchall()
        return {row["id"]: {**dict(row), "record": json.loads(row["record"])} for row in rows}

    def sentences(self, paper_id):
        """The sentences of an introduction. Each citation lists the IDs of the entries and the works it cites."""
        with self._lock:
            rows = self._db.execute(
                "SELECT s.id, s.paragraph, s.text, c.id AS citation_id, c.marker, c.problem, c.chosen, c.note, e.id AS entry_id, e.work_id FROM sentences s "
                "LEFT JOIN citations c ON c.sentence_id = s.id LEFT JOIN cited_entries x ON x.citation_id = c.id "
                "LEFT JOIN entries e ON e.id = x.entry_id WHERE s.paper_id = ? ORDER BY s.id, c.id, e.position", (paper_id,)).fetchall()
        sentences = {}
        for row in rows:
            sentence = sentences.setdefault(row["id"], {"id": row["id"], "paragraph": row["paragraph"], "text": row["text"], "citations": {}})
            if row["citation_id"]:
                citation = sentence["citations"].setdefault(row["citation_id"], {"marker": row["marker"], "problem": row["problem"], "chosen": bool(row["chosen"]), "note": row["note"], "id": row["citation_id"], "entries": [], "works": []})
                if row["entry_id"]:
                    citation["entries"].append(row["entry_id"])
                if row["work_id"]:
                    citation["works"].append(row["work_id"])
        return [{**sentence, "citations": list(sentence["citations"].values())} for sentence in sentences.values()]

    def evidence(self, work_id):
        """What the introductions say about a work: {papers: the user's papers that are this work, sentences: those that cite it}."""
        with self._lock:
            papers = self._db.execute("SELECT id, file, title FROM papers WHERE work_id = ?", (work_id,)).fetchall()
            sentences = self._db.execute(
                "SELECT DISTINCT s.id, s.paper_id AS paper, p.title, p.file, s.text FROM sentences s JOIN papers p ON p.id = s.paper_id JOIN citations c ON c.sentence_id = s.id "
                "JOIN cited_entries x ON x.citation_id = c.id JOIN entries e ON e.id = x.entry_id WHERE e.work_id = ? AND c.problem = '' ORDER BY p.file, s.id", (work_id,)).fetchall()
        return {"papers": list(map(dict, papers)), "sentences": list(map(dict, sentences))}

    def add_drafts(self, count, **values):
        """Add empty drafts and give their IDs."""
        names = ("prompt", "length", "model", "model_name")
        with self._lock, self._db:
            return [self._db.execute("INSERT INTO drafts (prompt, length, model, model_name, created) VALUES (?, ?, ?, ?, ?)", (*(values[name] for name in names), int(time.time()))).lastrowid for _ in range(count)]

    def add_change(self, parent, planned, **values):
        """Add an empty new version of a draft and give its ID. values: change, part, model and model_name; for an edit by hand, change is empty."""
        family = parent["family"]
        with self._lock, self._db:
            version = 1 + self._db.execute("SELECT MAX(version) FROM drafts WHERE COALESCE(family, id) = ?", (family,)).fetchone()[0]
            row = {**values, "prompt": parent["prompt"], "length": parent["length"], "created": int(time.time()), "family": family, "version": version, "parent": parent["id"], "planned": planned, "questions": json.dumps(parent["questions"], ensure_ascii=False)}
            return self._db.execute(f"INSERT INTO drafts ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", tuple(row.values())).lastrowid

    def spent_on_changes(self, family):
        """Dollars for all changes of a draft, also for versions that were deleted since."""
        with self._lock:
            return self._spent(family)

    def add_cost(self, draft_id, cost):
        """What help with a finished draft has cost. For a first version, it is also counted as a change."""
        with self._lock, self._db:
            self._db.execute("UPDATE drafts SET cost = cost + ? WHERE id = ?", (cost, draft_id))
            row = self._db.execute("SELECT family FROM drafts WHERE id = ?", (draft_id,)).fetchone()
            if row and not row["family"]:
                name = f"changes:{draft_id}"
                gone = self._db.execute("SELECT value FROM info WHERE key = ?", (name,)).fetchone()
                self._db.execute("INSERT OR REPLACE INTO info VALUES (?, ?)", (name, str(cost + (float(gone[0]) if gone else 0.0))))

    def _spent(self, family):
        kept = self._db.execute("SELECT COALESCE(SUM(COALESCE(cost, planned)), 0) FROM drafts WHERE family = ?", (family,)).fetchone()[0]
        gone = self._db.execute("SELECT value FROM info WHERE key = ?", (f"changes:{family}",)).fetchone()
        return kept + (float(gone[0]) if gone else 0.0)

    def save_draft(self, draft_id, **changes):
        for name in ("works", "problems", "questions"):
            if name in changes:
                changes[name] = json.dumps(changes[name], ensure_ascii=False)
        assert set(changes) <= {"text", "state", "error", "cost", "works", "problems", "questions", "edited"}
        with self._lock, self._db:
            self._db.execute(f"UPDATE drafts SET {', '.join(f'{name} = ?' for name in changes)} WHERE id = ?", (*changes.values(), draft_id))

    def drafts(self):
        """All drafts, the newest first."""
        with self._lock:
            rows = map(dict, self._db.execute("SELECT * FROM drafts ORDER BY id DESC").fetchall())
        return [{**row, "family": row["family"] or row["id"], "works": json.loads(row["works"]), "problems": json.loads(row["problems"]), "questions": json.loads(row["questions"])} for row in rows]

    def draft(self, draft_id):
        return next((draft for draft in self.drafts() if draft["id"] == draft_id), None)

    def delete_draft(self, draft_id):
        with self._lock, self._db:
            row = self._db.execute("SELECT family, COALESCE(cost, planned) AS cost FROM drafts WHERE id = ?", (draft_id,)).fetchone()
            if row and row["family"]:  # what it has cost still counts towards the limit
                gone = self._db.execute("SELECT value FROM info WHERE key = ?", (f"changes:{row['family']}",)).fetchone()
                self._db.execute("INSERT OR REPLACE INTO info VALUES (?, ?)", (f"changes:{row['family']}", str(row["cost"] + (float(gone[0]) if gone else 0.0))))
            self._db.execute("DELETE FROM drafts WHERE id = ?", (draft_id,))
            for table in ("marks", "kept"):
                self._db.execute(f"DELETE FROM {table} WHERE family NOT IN (SELECT COALESCE(family, id) FROM drafts)")

    def marks(self, family):
        """{(work, claim): whether it fits}, as the user has marked the citations of a draft."""
        with self._lock:
            return {(row["work"], row["claim"]): bool(row["fits"]) for row in self._db.execute("SELECT * FROM marks WHERE family = ?", (family,))}

    def mark(self, family, work, claim, fits):
        """fits: True, False, or None to take the mark away."""
        with self._lock, self._db:
            if fits is None:
                self._db.execute("DELETE FROM marks WHERE family = ? AND work = ? AND claim = ?", (family, work, claim))
            else:
                self._db.execute("INSERT OR REPLACE INTO marks VALUES (?, ?, ?, ?)", (family, work, claim, int(fits)))

    def kept(self, family):
        """{(code, claim)}: what the user wants to keep as it is in a draft."""
        with self._lock:
            return {(row["code"], row["claim"]) for row in self._db.execute("SELECT code, claim FROM kept WHERE family = ?", (family,))}

    def keep(self, family, codes, claim, kept):
        with self._lock, self._db:
            self._db.executemany("INSERT OR IGNORE INTO kept VALUES (?, ?, ?)" if kept else "DELETE FROM kept WHERE family = ? AND code = ? AND claim = ?", [(family, code, claim) for code in codes])

    def end_drafts(self):
        """Drafts that were being written when the app ended."""
        with self._lock, self._db:
            self._db.execute("UPDATE drafts SET state = 'stopped', error = 'The app was closed while this draft was being written.' WHERE state = 'writing'")

    def get(self, question):
        """A saved answer of an online service, or None."""
        with self._lock:
            row = self._db.execute("SELECT answer FROM lookups WHERE question = ?", (question,)).fetchone()
        return json.loads(row["answer"]) if row else None

    def put(self, question, answer):
        with self._lock, self._db:
            self._db.execute("INSERT OR REPLACE INTO lookups VALUES (?, ?)", (question, json.dumps(answer, ensure_ascii=False)))

    def close(self):
        with self._lock:  # not while another thread is reading
            self._db.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
