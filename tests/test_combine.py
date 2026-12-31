"""Projects made from several others: no ID may lead to a work of another project."""
import json

import pytest

from assimilator.combine import behind, combine, pdf_path
from assimilator.drafting.material import collect
from assimilator.drafting.parts import FEW
from assimilator.drafting.prompts import messages
from assimilator.store import Project
from fake import make_pdf
from test_drafting import add, client, library, project, store  # noqa: F401

RECORD = {"title": "A long title about the corrosion of steel", "authors": [["Brown", "B."]], "year": 2002, "source": "crossref", "doi": "10.1/x", "arxiv": "", "type": "journal-article"}


@pytest.fixture
def other(library, tmp_path):  # noqa: F811
    """Another subject. Its [1] is a work that the first project does not know, and [2] is one that both know."""
    (tmp_path / "wood").mkdir()
    found = library.get(library.create("Wood/Timber", tmp_path / "wood"))
    a = add(found, "w.pdf", "Wood rots [1]. Nails rust [2]. Beams bend [3].", ["Evans. Rot. 1999.", "B. Brown, Corrosion, 2002.", "Frank. Beams. 1998."])
    add(found, "c.pdf", "Nothing new [1].", ["Green. News. 2004."])
    entries = found.entries()
    found.save_works([{"entries": [entry["id"]], "papers": [], "record": RECORD if "Corrosion" in entry["text"] else None, "text": entry["text"]} for entry in entries]
                     + [{"entries": [], "papers": [paper["id"]], "record": None, "text": f"Wood paper {paper['file']}"} for paper in found.overview()])
    found.set_text(a, "Wood rots [1]. Nails rust [2]. Beams bend [3].")
    found.set_review(a, "accepted")
    return found


def ready(found):
    return [paper["id"] for paper in found.overview()]


def known(project, number):  # noqa: F811
    """The printed text of a work of the first project, by entry."""
    entry = project.entries()[number]
    return project.some_works([entry["work_id"]])[entry["work_id"]]


@pytest.fixture
def both(library, project, other):  # noqa: F811
    entry = project.entries()[1]  # Brown, with the same record as in the other project
    works = [{"entries": [one["id"] for one in project.entries() if one["work_id"] == work["id"]], "papers": [paper["id"] for paper in project.papers() if paper["work_id"] == work["id"]],
              "record": RECORD if work["id"] == entry["work_id"] else work["record"] or None, "text": work["text"]} for work in project.works()]
    project.save_works(works)
    made = library.get(library.create("both", ""))
    combine(made, [(project, ready(project)), (other, ready(other))])
    return made


def texts(project, file):  # noqa: F811
    """For each citation of a paper, what its works are."""
    paper = next(paper["id"] for paper in project.overview() if paper["file"].endswith(file))
    works = {work["id"]: work["text"] for work in project.works()}
    return [(sentence["text"], [works[work] for citation in sentence["citations"] for work in citation["works"]]) for sentence in project.sentences(paper)]


def test_every_citation_still_leads_to_its_own_work(both, project, other):  # noqa: F811
    assert texts(both, "p/a.pdf") == [("Cracks matter [1].", ["Adams. Cracks. 2001."]), ("Steel rusts [1, 2].", ["Adams. Cracks. 2001.", texts(both, "p/a.pdf")[1][1][1]])]
    assert texts(both, "Wood-Timber/w.pdf")[0] == ("Wood rots [1].", ["Evans. Rot. 1999."])
    assert texts(project, "a.pdf")[0][1] == ["Adams. Cracks. 2001."] and texts(other, "w.pdf")[0][1] == ["Evans. Rot. 1999."]  # the others are as they were
    ids = [work["id"] for work in both.works()]
    assert len(ids) == len(set(ids)) and all(entry["work_id"] in ids for entry in both.entries())


def test_a_work_that_both_know_is_there_once(both):
    brown = [work for work in both.works() if work["doi"] == "10.1/x"]
    assert len(brown) == 1 and brown[0]["cited_by"] == 2
    assert len(both.works()) == 5 + 6 - 1  # both lists without the second Brown


def test_reviews_and_edits_come_along_but_not_the_full_text(both):
    paper = next(paper for paper in both.papers() if paper["file"] == "Wood-Timber/w.pdf")
    assert paper["review"] == "accepted" and paper["edited"].startswith("Wood rots") and paper["markdown"] == ""
    assert json.loads(both.info()["subjects"])[1]["name"] == "Wood-Timber"


def test_a_pdf_in_two_projects_is_taken_once(library, project, other):  # noqa: F811
    double = library.get(library.create("double", "x"))
    add(double, "a.pdf", "Cracks matter.", [])  # the same content as a.pdf of both
    made = library.get(library.create("made", ""))
    combine(made, [(project, ready(project)), (double, ready(double))])
    assert [paper["file"] for paper in made.overview()] == ["p/a.pdf", "p/b.pdf"]


def test_pdfs_are_found_in_their_own_folders(both, tmp_path):
    assert pdf_path(both.info(), "p/a.pdf") == tmp_path / "a.pdf" and pdf_path(both.info(), "Wood-Timber/w.pdf") == tmp_path / "wood" / "w.pdf"
    assert pdf_path({"folder": str(tmp_path)}, "a.pdf") == tmp_path / "a.pdf"


def test_a_combined_project_can_be_combined_again(library, both):  # noqa: F811
    third = library.get(library.create("p", "elsewhere"))
    add(third, "z.pdf", "More [1].", ["Zorn. More. 2009."])
    entry = third.entries()[0]
    third.save_works([{"entries": [entry["id"]], "papers": [], "record": None, "text": entry["text"]}])
    made = library.get(library.create("all", ""))
    combine(made, [(both, ready(both)), (third, ready(third))])
    assert {subject["name"] for subject in json.loads(made.info()["subjects"])} == {"p", "Wood-Timber", "p 2"}
    assert texts(made, "p 2/z.pdf") == [("More [1].", ["Zorn. More. 2009."])]


def test_the_papers_behind_a_draft(project):  # noqa: F811
    a, b = ready(project)
    works = [entry["work_id"] for entry in project.entries()]  # Adams and Brown in a, Clark in b
    own = project.paper(b)["work_id"]
    assert behind(project, f"One [W{works[0]}, W{works[1]}].", [a, b]) == [a]
    assert behind(project, f"One [W{own}].", [a, b]) == [b] and behind(project, f"One [W{works[0]}]. Two [W{works[2]}].", [a, b]) == [a, b]
    assert behind(project, f"One [W{works[0]}].", [b]) == [] and behind(project, "None.", [a, b]) == []


def test_the_model_learns_the_subjects(both, project):  # noqa: F811
    material = collect(both, ready(both))
    assert list(material.subjects) == ["p", "Wood-Timber"] and "Subject: Wood-Timber\n\n" in material.introductions
    asked = messages(material, "My topic", 500, 1, 1)[1]["content"][1]["text"]
    assert "2 subjects: p; Wood-Timber" in asked and "do not claim" in asked
    alone = collect(project, ready(project))
    assert alone.together == "" and "Subject:" not in alone.text and "subjects" not in messages(alone, "", 500, 1, 1)[1]["content"][1]["text"]


def test_a_small_model_sees_every_subject(both):
    material = collect(both, ready(both))
    works = sorted(material.sections)
    first, second = material.subjects.values()
    chosen = material.mixed(works, 2)
    assert chosen[0] in first and chosen[1] in second and sorted(material.mixed(works, FEW)) == works


def test_over_the_server(client, library, project, other, tmp_path):  # noqa: F811
    first, second = library.ids()  # b.pdf has a citation to check, so it is not ready
    make_pdf(tmp_path / "wood" / "w.pdf")
    ask = lambda *parts, name="Both": client.post("/api/combine", json={"name": name, "parts": [{"project": one, "draft": draft} for one, draft in parts]})
    assert ask((first, None)).status_code == 422 and ask((first, None), (first, None)).status_code == 400
    assert ask((first, None), (second, 99)).status_code == 409 and library.ids() == [first, second]
    made = ask((first, None), (second, None)).json()["id"]
    found = client.get(f"/api/projects/{made}").json()
    assert found["counts"]["ready"] == len(found["papers"]) == 3 and found["folder_found"] and found["waiting"] == 0 and len(found["subjects"]) == 2
    paper = next(paper for paper in found["papers"] if paper["file"] == "Wood-Timber/w.pdf")
    assert client.get(f"/api/projects/{made}/papers/{paper['id']}/pdf").content.startswith(b"%PDF")
    assert client.post(f"/api/projects/{made}/run", json={}).status_code == 409
    assert client.post(f"/api/projects/{made}/open-folder").status_code == 400
    assert client.post(f"/api/projects/{made}/estimate", json={"prompt": "", "where": "local"}).json()["papers"] == 3


def test_only_the_papers_behind_a_draft(client, library, project, other):  # noqa: F811
    draft = project.add_drafts(1, prompt="", length=500, model="m", model_name="M")[0]
    project.save_draft(draft, text=f"One [W{project.entries()[0]['work_id']}].", state="done")
    names = {library.get(name).info()["name"]: name for name in library.ids()}
    made = client.post("/api/combine", json={"name": "Both", "parts": [{"project": names["p"], "draft": draft}, {"project": names["Wood/Timber"], "draft": None}]}).json()["id"]
    assert [paper["file"] for paper in library.get(made).overview()] == ["Wood-Timber/c.pdf", "Wood-Timber/w.pdf", "p/a.pdf"]


def test_a_copy_opens_again(library, both):  # noqa: F811
    path = next(library.path(name) for name in library.ids() if library.get(name) is both)
    with Project(path) as again:
        assert len(again.overview()) == 4
