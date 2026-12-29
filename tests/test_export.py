"""Editing a draft by hand, and saving it as a Word or LaTeX file. No test here may reach the network or a paid model."""
import io
import re
import xml.etree.ElementTree as ET
import zipfile

import pytest
from fastapi.testclient import TestClient

from assimilator.drafting.edit import Unusable, from_box, to_box
from assimilator.drafting.openrouter import Models
from assimilator.drafting.runs import DraftRuns
from assimilator.export import file_name, make, word
from assimilator.export.formula import for_word
from assimilator.export.latex import entry, escape, keys
from assimilator.export.references import ieee, missing
from assimilator.export.text import parts_of, ranges, read
from assimilator.server import dialog
from assimilator.server.app import create_app
from test_drafting import OFFER, library, project, store  # noqa: F401
from test_original import Fake

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def work(number, text="", **record):
    return {"id": number, "source": "crossref" if record else "", "doi": record.get("doi", ""), "arxiv": "", "text": text, "record": record}


ARTICLE = work(4, title="Cracks &amp; rust: 50% of CNNs_fail?", authors=[["Şahin", "Ömer Can"], ["O'Neil", "Jean-Luc"]], year=2019, type="journal-article", container="Automation &amp;amp; Construction", volume="136", issue="2", pages="10-20", doi="10.1/a_b", publisher="Elsevier")
TALK = work(9, title="Deep nets", authors=[["Li", "Y."]], year=2020, type="proceedings-article", container="2020 IEEE Conference (ICIP)", pages="7", publisher="IEEE")
PREPRINT = work(2, title="Wasserstein GAN", authors=[["A", "B."]] * 7, year=2017, type="preprint", container="arXiv", arxiv="1701.07875")
PRINTED = work(7, "Hinton GE (2006) Reducing dimensions. Science 313:504. https://x.org/a_b?c=1%20.")
BOOK = work(8, title="Steel", authors=[["Doe", ""]], year=2001, type="monograph", publisher="Wiley", check="The online record has no authors.")
WORKS = {str(one["id"]): one for one in (ARTICLE, TALK, PREPRINT, PRINTED, BOOK)}
TEXT = "Cracks & rust cost $5 million [W9, W4]. Then a loss of $L_{i}^{2} \\leq 3\\%$ is used [W2].\n\n## Old methods\n\nBooks [W8, W9, W4, W2] say 50% “more” at 3 µm [W7].\n\n[Your contributions]"


# Editing

def test_the_box_shows_the_numbers_of_the_page():
    text = "A [W9, W4]. An interval [3, 4] and $[0, 1]$. B [W4; W2]."
    box, works = to_box(text)
    assert (box, works) == ("A [1, 2]. An interval \\[3, 4] and $\\[0, 1]$. B [2, 3].", [9, 4, 2])
    assert from_box(box, works, {2, 4, 9}) == text.replace(";", ",")


def test_citations_can_be_typed_moved_and_added():
    assert from_box("A [2-4], [1; 1].\r\n\r\n\r\n\r\nB [3–3].", [5, 6, 7, 8], {5, 6, 7, 8}) == "A [W6, W7, W8], [W5].\n\nB [W7]."


@pytest.mark.parametrize("text", ["A [4].", "A [0].", "A [1, 9].", "A [3-1].", "A [1-9].", "A [2019].", "A [W77].", " \n", "[1]"])
def test_a_citation_that_leads_nowhere_is_refused(text):
    with pytest.raises(Unusable):
        from_box(text, [5, 6, 7], {5, 6, 7})


def test_only_works_of_the_project_can_be_cited():
    with pytest.raises(Unusable):
        from_box("A [1].", [99], {5})


ADDRESS = "/api/projects/p/drafts"


@pytest.fixture
def app(library, store):  # noqa: F811
    app = create_app(library, "secret", models=Models(lambda _: OFFER), drafts=DraftRuns(lambda *_: pytest.fail("A model was asked"), lambda _: Fake()))
    with TestClient(app, base_url="http://127.0.0.1:5000", cookies={"introsynth": "secret"}) as client:
        client.runs = app.state.drafts
        yield client


@pytest.fixture
def draft(project):  # noqa: F811
    first, second = [work["id"] for work in project.works()][:2]
    draft_id = project.add_drafts(1, prompt="", length=500, model="m", model_name="M")[0]
    text = f"Rust is old [W{first}]. Nobody cares [W{second}]."
    project.save_draft(draft_id, text=text, works=project.some_works([first, second]), state="done", cost=0.5, problems=[{"code": "support", "message": "S", "text": "Rust is old."}, {"code": "close", "message": "C", "text": "Nobody cares."}])
    return project.draft(draft_id)


def save(app, draft_id, text, works):
    answer = app.put(f"{ADDRESS}/{draft_id}/text", json={"text": text, "works": works})
    app.runs.wait(10)
    return answer


def test_an_edit_is_a_new_version(app, project, draft):  # noqa: F811
    shown = app.get(f"{ADDRESS}/{draft['id']}").json()["box"]
    assert shown["text"] == "Rust is old [1]. Nobody cares [2]."
    others = [one["id"] for one in app.get("/api/projects/p/citable").json() if one["id"] not in shown["works"]]
    assert others
    new = save(app, draft["id"], "Rust is old [1]. A swapped one [3].", [*shown["works"], others[0]]).json()["id"]
    row, made = app.get(ADDRESS).json()["drafts"][0], project.draft(new)
    assert new != draft["id"] and (row["version"], row["parent"], row["cost"], row["change"], row["checking"], row["state"]) == (2, draft["id"], 0, "", False, "done") and row["edited"]
    assert set(made["works"]) == {str(shown["works"][0]), str(others[0])} and project.draft(draft["id"])["text"] == draft["text"]
    assert [(one["code"], one["text"]) for one in made["problems"]] == [("close", "A swapped one."), ("support", "Rust is old.")]
    again = save(app, new, "Rust is old. A swapped one [2]. More.", [int(work) for work in (shown["works"][0], others[0])]).json()["id"]
    assert again == new and len(project.drafts()) == 2  # the user's own version goes on
    assert {one["code"] for one in project.draft(new)["problems"]} == {"close", "uncited"}  # still compared with the version of the model
    project.add_change(project.draft(new), 0.0, change="Shorter", part="", model="m", model_name="M")
    assert save(app, new, "Rust is new.", []).json()["id"] != new and "Rust is old" in project.draft(new)["text"]


def test_copied_sentences_are_found_at_once_and_the_rest_later(app, project, draft, monkeypatch):  # noqa: F811
    monkeypatch.setattr(app.runs, "edited", lambda *_: None)
    new = app.put(f"{ADDRESS}/{draft['id']}/text", json={"text": "Hello there. Cracks matter. Steel rusts. Bridges fail. ", "works": []}).json()["id"]
    assert [one["code"] for one in project.draft(new)["problems"]] == ["none", "unfinished"]


def test_an_edit_that_changes_nothing_or_can_not_be_saved(app, project, draft):  # noqa: F811
    box = app.get(f"{ADDRESS}/{draft['id']}").json()["box"]
    assert save(app, draft["id"], box["text"], box["works"]).json()["id"] == draft["id"] and len(project.drafts()) == 1
    answer = save(app, draft["id"], "New [7].", box["works"])
    assert answer.status_code == 400 and "[7]" in answer.json()["detail"] and len(project.drafts()) == 1


def test_a_change_knows_the_requests_before_an_edit(app, project, draft):  # noqa: F811
    changed = project.add_change(draft, 0.0, change="Add rust", part="", model="m", model_name="M")
    project.save_draft(changed, text="They grow.", state="done", cost=0.0)
    new = save(app, changed, "They grow fast.", []).json()["id"]
    asked = []
    app.app.state.drafts._write = lambda key, content, *_: asked.append(content) or {"text": "They grow very fast.", "finish": "stop", "cost": 0.0}
    from assimilator.drafting import openrouter
    openrouter.save_key.__globals__["_store"]().set_password(openrouter.SERVICE, openrouter.USER, "sk-or")
    part = {"request": "Faster", "first": 0, "last": 0}
    row = app.post(f"{ADDRESS}/{new}/estimate", json=part).json()["models"][0]
    assert app.post(f"{ADDRESS}/{new}/change", json={**part, "model": row["id"], "cost": row["cost"]}).status_code == 200
    app.runs.wait(10)
    task = asked[0]["messages"][1]["content"][1]["text"]
    assert "- Add rust" in task and "They grow fast." in task


# References

def said(one):
    return "".join(text for text, _ in ieee(one)[0])


def test_ieee():
    assert said(ARTICLE) == "Ö. C. Şahin and J.-L. O'Neil, “Cracks & rust: 50% of CNNs_fail?” Automation & Construction, vol. 136, no. 2, pp. 10–20, 2019, doi: 10.1/a_b."
    assert said(TALK) == "Y. Li, “Deep nets,” in 2020 IEEE Conference (ICIP), 2020, p. 7."
    assert said(PREPRINT) == "B. A et al., “Wasserstein GAN,” 2017, arXiv: 1701.07875."
    assert said(BOOK) == "Doe, Steel. Wiley, 2001."
    assert said(PRINTED) == PRINTED["text"]
    assert said(work(1, title="Only a title")) == "“Only a title.”" or said(work(1, title="Only a title")).startswith("“Only a title")
    assert ("Steel", True) in ieee(BOOK)[0] and ieee(ARTICLE)[1] == "https://doi.org/10.1/a_b"


def test_what_is_missing_is_said():
    notes = missing([ARTICLE, PRINTED, BOOK, work(1)])
    assert "[2], [4]" in notes[0] and "no authors" in notes[1] and "[3]" in notes[1] and missing([ARTICLE]) == []


# The text

def test_headings_and_numbers():
    blocks, numbers = read("# Introduction\n\nA [W5].\n### Deep\nB [W3, W5].\n\n#### Deeper\n\nC")
    assert [(block.level, block.parts[0][1]) for block in blocks] == [(1, "Introduction"), (0, "A "), (2, "Deep"), (0, "B "), (3, "Deeper"), (0, "C")]
    assert numbers == {5: 1, 3: 2} and read("Only text")[0][0].parts == [("text", "Introduction")]


def test_money_is_not_a_formula():
    assert parts_of("It cost $5 million, then $x_1$ and $7 more [W1].") == [("text", "It cost $5 million, then "), ("math", "x_1"), ("text", " and $7 more "), ("cite", [1]), ("text", ".")]
    assert [kind for kind, _ in parts_of(r"$\frac{1}{2$ and $\text{loss} = 1$")] == ["text", "math"]


def test_neighbours_are_joined():
    assert ranges([5, 1, 2, 3, 8, 7]) == [(1, 3), (5, 5), (7, 7), (8, 8)]


# LaTeX

def test_signs_for_latex():
    strange = set()
    assert escape('50% & #1_a {b} ~^\\ “q” "r" α≥2 H₂O 3 µm – é ṣ ḱ', strange) == r"50\% \& \#1\_a \{b\} \textasciitilde{}\textasciicircum{}\textbackslash{} ``q'' ``r'' $\alpha$$\geq$2 H$_{2}$O 3 $\mu$m -- é {\d{s}} {\'{k}}"
    assert not strange and escape("Çelik Łódź İ", strange, True) == r"{\c{C}}elik {\L}{\'{o}}d{\'{z}} {\.{I}}"
    assert escape("裂", strange) == "裂" and strange == {"裂"}


def test_bibtex():
    assert entry(ARTICLE, "k", set()) == ("@article{k,\n  author = {{\\c{S}}ahin, {\\\"{O}}mer Can and O'Neil, Jean-Luc},\n  title = {{Cracks \\& rust: 50\\% of CNNs\\_fail?}},\n  journal = {Automation \\& Construction},\n"
                                          "  volume = {136},\n  number = {2},\n  pages = {10--20},\n  year = {2019},\n  doi = {10.1/a_b}\n}")
    assert entry(TALK, "k", set()).startswith("@inproceedings{k,") and "booktitle = {2020 IEEE" in entry(TALK, "k", set())
    assert "journal = {arXiv preprint arXiv:1701.07875}" in entry(PREPRINT, "k", set()) and "@book{k," in entry(BOOK, "k", set()) and "author = {{Doe}}" in entry(BOOK, "k", set())
    printed = entry(PRINTED, "k", set())
    assert "@misc{k," in printed and "author" not in printed and "\\url{https://x.org/a_b?c=1%20}." in printed


def test_every_work_has_a_key_of_its_own():
    assert keys([ARTICLE, ARTICLE, PRINTED, work(3, title="Of")]) == ["sahin2019cracks", "sahin2019cracks-2", "work7", "work3"]


def test_latex_file():
    files, notes = make({"text": TEXT, "works": WORKS}, "latex", "My draft: é")
    assert list(files) == ["My-draft-e.tex", "My-draft-e.bib"]
    tex, bib = (content.decode() for content in files.values())
    assert r"Cracks \& rust cost \$5 million~\cite{li2020deep,sahin2019cracks}. Then a loss of $L_{i}^{2} \leq 3\%$ is used~\cite{a2017wasserstein}." in tex
    assert "\\section{Introduction}" in tex and "\\subsection{Old methods}" in tex and "\\bibliography{My-draft-e}" in tex
    used = {key for found in re.findall(r"\\cite\{([^}]*)\}", tex) for key in found.split(",")}
    assert used == set(re.findall(r"^@\w+\{([^,]+),", bib, re.M)) and len(used) == 5 and len(notes) == 2


# Word

def test_word_file():
    files, notes = make({"text": TEXT, "works": WORKS}, "word", "Draft")
    archive = zipfile.ZipFile(io.BytesIO(files["Draft.docx"]))
    parts = {name: ET.fromstring(archive.read(name)) for name in archive.namelist()}
    body = parts["word/document.xml"]
    paragraphs = ["".join(text.text for text in paragraph.iter(f"{W}t")) for paragraph in body.iter(f"{W}p")]
    assert paragraphs[0] == "Introduction" and "million\u00a0[1], [2]. Then" in paragraphs[1] and paragraphs[2] == "Old methods" and "Books\u00a0[1]–[4] say" in paragraphs[3]
    assert paragraphs[5] == "References" and len(paragraphs) == 11 and paragraphs[7].startswith("Ö. C. Şahin")
    marks = {mark.get(f"{W}name") for mark in body.iter(f"{W}bookmarkStart")}
    assert {re.search(r"ref\d+", code.text)[0] for code in body.iter(f"{W}instrText")} <= marks and len(marks) == 5
    links = {one.get("Id"): one.get("Target") for one in parts["word/_rels/document.xml.rels"]}
    assert "https://doi.org/10.1/a_b" in links.values() and "https://arxiv.org/abs/1701.07875" in links.values()
    assert len(notes) == 2


def test_a_formula_that_word_does_not_know_stays_and_is_reported():
    assert "<m:sSubSup>" in for_word("L_i^{2}") and "<m:f>" in for_word(r"\frac{1}{2} \times \text{two words}") and ">3.14<" in for_word("3.14") and "<m:sSup>" in for_word(r"\mathbb{R}^{n}")
    for bad in (r"\underset{a}{b}", "{a", "a}", "a^", r"\sqrt[3]{a}", "a^b^c", ""):
        assert for_word(bad) is None
    content, notes = word.document(*read(r"A $\foo{b}$ and $^{2}$."), [])
    text = zipfile.ZipFile(io.BytesIO(content)).read("word/document.xml").decode()
    assert r"$\foo{b}$" in text and "superscript" in text and "1" in notes[0]


@pytest.mark.parametrize("name, kind, wanted", [("a/b: c?.docx", "word", "a b c"), ("..", "word", "introduction"), ("CON", "word", "CON text"), ("Größe & Ziel", "latex", "Groe-Ziel"), ("裂", "latex", "introduction"), ("a_b.tex", "latex", "a_b")])
def test_file_names(name, kind, wanted):
    assert re.sub(" +", " ", file_name(name, kind)) == wanted


def test_export_over_the_server(app, draft, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(dialog, "open_folder", opened.append)
    folder = tmp_path / "out"
    folder.mkdir()
    order = {"kind": "word", "folder": str(folder), "name": "My draft"}
    address = f"{ADDRESS}/{draft['id']}/export"
    assert app.post("/api/exported/file").status_code == 404
    assert app.post(address, json=order).json()["files"] == ["My draft.docx"] and [path.name for path in folder.iterdir()] == ["My draft.docx"]
    (folder / "My draft.docx").write_text("mine")
    assert app.post(address, json=order).json() == {"there": ["My draft.docx"], "files": [], "notes": []} and (folder / "My draft.docx").read_text() == "mine"
    assert app.post(address, json={**order, "replace": True}).json()["files"] and zipfile.is_zipfile(folder / "My draft.docx")
    assert app.post("/api/exported/file").status_code == app.post("/api/exported/folder").status_code == 200 and opened == [folder / "My draft.docx", folder]
    assert app.post(address, json={**order, "folder": str(tmp_path / "no")}).status_code == app.post(address, json={**order, "folder": "out"}).status_code == 400
    assert app.post(address, json={**order, "kind": "latex"}).json()["files"] == ["My-draft.tex", "My-draft.bib"] and len(list(folder.iterdir())) == 3


def test_a_file_that_is_open_elsewhere(app, draft, tmp_path, monkeypatch):
    def locked(*_):
        raise PermissionError

    monkeypatch.setattr("assimilator.export.os.replace", locked)
    answer = app.post(f"{ADDRESS}/{draft['id']}/export", json={"kind": "latex", "folder": str(tmp_path), "name": "x"})
    assert answer.status_code == 409 and "open in another program" in answer.json()["detail"] and list(tmp_path.glob(".introsynth-*")) == []
