"""One project is one SQLite file."""
import json
import sqlite3
import threading
from pathlib import Path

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
CREATE TABLE IF NOT EXISTS lookups (  -- answers of online services
    question TEXT PRIMARY KEY,
    answer TEXT NOT NULL
);
"""
VERSION = 2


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
        self._db.execute(f"PRAGMA user_version = {VERSION}")

    def save(self, result):
        """Add a result, or replace the earlier one for the same file. The paper keeps its ID."""
        row = {
            "file": result.file, "sha256": result.sha256, "mode": result.mode, "reader": result.reader,
            "state": result.state, "introduction": result.introduction, "markdown": result.markdown,
            "flags": json.dumps([{"code": flag.code, "message": flag.message} for flag in result.flags]),
            "removed": json.dumps(result.removed), "pages": result.pages, "pages_read": result.pages_read,
            "scanned": int(result.scanned), "seconds": result.seconds,
        }
        names = ", ".join(row)
        marks = ", ".join(f":{name}" for name in row)
        changes = ", ".join(f"{name} = excluded.{name}" for name in row if name != "file")
        with self._lock, self._db:
            self._db.execute(
                f"INSERT INTO papers ({names}) VALUES ({marks}) "
                f"ON CONFLICT(file) DO UPDATE SET {changes}, extracted_at = CURRENT_TIMESTAMP",
                row,
            )

    def papers(self):
        with self._lock:
            rows = self._db.execute("SELECT * FROM papers ORDER BY file").fetchall()
        return [{**row, "flags": json.loads(row["flags"]), "removed": json.loads(row["removed"])} for row in map(dict, rows)]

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
            for sentence in sentences:
                add = "INSERT INTO sentences (paper_id, paragraph, text) VALUES (?, ?, ?)"
                sentence_id = self._db.execute(add, (paper_id, sentence.paragraph, sentence.text)).lastrowid
                for citation in sentence.citations:
                    add = "INSERT INTO citations (sentence_id, marker, problem) VALUES (?, ?, ?)"
                    citation_id = self._db.execute(add, (sentence_id, citation.marker, citation.problem)).lastrowid
                    pairs = [(citation_id, ids[i]) for i in dict.fromkeys(citation.entries)]
                    self._db.executemany("INSERT INTO cited_entries VALUES (?, ?)", pairs)

    def entries(self):
        """All reference list entries, with cited = 1 if an introduction cites them."""
        query = "SELECT *, EXISTS (SELECT 1 FROM cited_entries WHERE entry_id = entries.id) AS cited FROM entries ORDER BY paper_id, position"
        with self._lock:
            return list(map(dict, self._db.execute(query)))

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

    def works(self):
        """All works. collected: it is one of the user's papers. cited_by: how many introductions cite it."""
        query = """
            SELECT works.*, EXISTS (SELECT 1 FROM papers WHERE work_id = works.id) AS collected,
                (SELECT COUNT(DISTINCT entries.paper_id) FROM entries JOIN cited_entries ON entry_id = entries.id WHERE work_id = works.id) AS cited_by
            FROM works ORDER BY id"""
        with self._lock:
            return [{**row, "record": json.loads(row["record"])} for row in map(dict, self._db.execute(query))]

    def sentences(self, paper_id):
        """The sentences of an introduction. Each citation lists the IDs of the works it cites."""
        with self._lock:
            rows = self._db.execute(
                "SELECT s.id, s.paragraph, s.text, c.id AS citation_id, c.marker, c.problem, e.work_id FROM sentences s "
                "LEFT JOIN citations c ON c.sentence_id = s.id LEFT JOIN cited_entries x ON x.citation_id = c.id "
                "LEFT JOIN entries e ON e.id = x.entry_id WHERE s.paper_id = ? ORDER BY s.id, c.id, e.position", (paper_id,)).fetchall()
        sentences = {}
        for row in rows:
            sentence = sentences.setdefault(row["id"], {"id": row["id"], "paragraph": row["paragraph"], "text": row["text"], "citations": {}})
            if row["citation_id"]:
                citation = sentence["citations"].setdefault(row["citation_id"], {"marker": row["marker"], "problem": row["problem"], "works": []})
                if row["work_id"]:
                    citation["works"].append(row["work_id"])
        return [{**sentence, "citations": list(sentence["citations"].values())} for sentence in sentences.values()]

    def get(self, question):
        """A saved answer of an online service, or None."""
        with self._lock:
            row = self._db.execute("SELECT answer FROM lookups WHERE question = ?", (question,)).fetchone()
        return json.loads(row["answer"]) if row else None

    def put(self, question, answer):
        with self._lock, self._db:
            self._db.execute("INSERT OR REPLACE INTO lookups VALUES (?, ?)", (question, json.dumps(answer, ensure_ascii=False)))

    def close(self):
        self._db.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
