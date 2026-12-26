import json

import pytest

from assimilator.engine import Result
from assimilator.references.bibliography import Entry, Line, join, read_bibliography, split_entries
from assimilator.references.citations import link, split_sentences
from assimilator.references.engine import Item, _best_record, _group, _work, link_project
from assimilator.references.lookup import Lookup, Offline
from assimilator.references.matching import find_arxiv, find_doi, fits, guess_title
from assimilator.references import settle as settling
from assimilator.references.pdf_links import PdfLinks
from assimilator.references.scans import entries_from_markdown, read_one
from assimilator.settings import Settings
from assimilator.store import Project

from fake import BODY, make_pdf


def lines(*texts):
    """Lines of one column. A line that starts with a space is indented."""
    return [Line(1, 60 if text[0] == " " else 50, 700 - 10 * i, 692 - 10 * i, text.strip()) for i, text in enumerate(texts)]


def record(title, family, year, doi="", arxiv="", kind="journal-article"):
    return {"doi": doi, "arxiv": arxiv, "title": title, "authors": [[family, "A."]], "year": year, "type": kind, "container": "J",
            "volume": "", "issue": "", "pages": "", "publisher": "", "source": "crossref" if doi else "arxiv"}


# Reference lists

def test_numbered_list():
    entries = split_entries(lines(
        "[1] A. Smith, Cracks in walls, J. Walls 3", " (2001) 5-7.", "[2] B. Jones, Roofs, J. Roofs 4 (2002) 1.",
        "Fig. 3. A picture between two entries", "[3] C. Brown, Floors, J. Floors 5 (2003) 2.", "Author biographies", "C. Brown is a professor."))
    assert entries == [
        Entry("1", "A. Smith, Cracks in walls, J. Walls 3 (2001) 5-7."), Entry("2", "B. Jones, Roofs, J. Roofs 4 (2002) 1."),
        Entry("3", "C. Brown, Floors, J. Floors 5 (2003) 2.")]


def test_a_volume_number_does_not_start_an_entry():
    entries = split_entries(lines("1. Smith A. Cracks. J Walls 2001;", " 2. Part two.", "2. Jones B. Roofs. 2002.", "3. Brown C. Floors. 2003.", "4. Gray D. Doors. 2004."))
    assert [entry.label for entry in entries][-2:] == ["3", "4"]


def test_list_sorted_by_author():
    entries = split_entries(lines(
        "Smith, A., Jones, B., & Brown, C.", " (2001). Cracks in walls. J. Walls, 3.", "FHWA (Federal Highway Administration). (2014).", " Manual.",
        "Web page. (n.d.). https://example.org/", "Young, D. (2003). Floors and doors in houses."))
    assert [entry.text[:9] for entry in entries] == ["Smith, A.", "FHWA (Fed", "Web page.", "Young, D."]
    assert all(entry.label is None for entry in entries)


def test_a_web_page_without_a_year_ends_an_entry():
    entries = split_entries(lines("Page. https://example.org/a.h", " tml", "Shorten, C. (2019). A survey.", " J. Data.", "Young, D. (2003). Floors and doors.", " J. Floors."))
    assert [entry.text[:7] for entry in entries] == ["Page. h", "Shorten", "Young, "]


def test_labelled_list():
    entries = split_entries(lines("[AB01] ALPHA A., BETA B.: Cracks. 2001.", "[Cra\u221702] CRANE C.: Walls.", " 2002.", "[D03] DOE D.: Roofs. 2003."))
    assert [entry.label for entry in entries] == ["AB01", "Cra\u221702", "D03"]


def test_split_words_and_links_are_joined():
    assert join(["seg\u00ad", "mentation of", "long-", "term, https://doi.org/10.1016/j.", "autcon.2021.1"]) == "segmentation of long-term, https://doi.org/10.1016/j.autcon.2021.1"


def test_reference_list_of_a_pdf(tmp_path):
    entry = "[{0}] A. Smith, The title of work {0}, Journal 200{0}."  # ten words, which make_pdf puts on one line
    path = make_pdf(tmp_path / "a.pdf", [BODY, "References"])
    assert read_bibliography(path) == []
    assert read_bibliography(make_pdf(tmp_path / "b.pdf", [BODY])) == []
    without_heading = make_pdf(tmp_path / "c.pdf", [BODY, " ".join(entry.format(n) for n in range(1, 8))])
    assert [e.label for e in read_bibliography(without_heading)] == list("1234567")


def test_reference_list_of_a_scan():
    pages = {1: "# Title", 5: "Text\n\n## REFERENCES\n\n1. A. Smith. Walls. 2001.\n\n2. B. Jones. Roofs. 2002.", 9: "3. C. Brown. Floors. 2003."}
    asked = []

    class Client:
        def read(self, path, first, last):
            asked.append((first, last))
            return "\n\n".join(pages.get(page, "") for page in range(first, last + 1))

    assert [entry.label for entry in read_one(Client(), "a.pdf", 10)] == ["1", "2", "3"]
    assert asked == [(7, 10), (3, 6)]
    assert entries_from_markdown("no list") is None


# Sentences and citations

@pytest.mark.parametrize("text, sentences", [
    ("Smith et al. Found it. Then more.", ["Smith et al. Found it.", "Then more."]),
    ("See Fig. 3 and J. Doe. Next one.", ["See Fig. 3 and J. Doe.", "Next one."]),
    ("It works. $ ^{3} $ Next one.", ["It works. $ ^{3} $", "Next one."]),
    ("It works. [3] Next one.", ["It works. [3]", "Next one."]),
    ("It works. [3] proposed more.", ["It works.", "[3] proposed more."]),
    ("A rate of 3.5 is good [1,2]. In 2020 it fell.", ["A rate of 3.5 is good [1,2].", "In 2020 it fell."]),
])
def test_sentences(text, sentences):
    assert split_sentences(text) == sentences


NUMBERED = [Entry(str(n), f"A. Smith, Work {n}, 2001.") for n in range(1, 21)]


def cited(text, entries):
    return [([i + 1 for i in citation.entries], citation.problem) for sentence in link(text, entries) for citation in sentence.citations]


@pytest.mark.parametrize("text, numbers", [
    ("One [3], two [1, 2], three [4\u20136,9] and four [7]-[9].", [[3], [1, 2], [4, 5, 6, 9], [7, 8, 9]]),
    ("Raised $ ^{1-3} $ and $ ^{5,6} $ but not 10 $ ^{3} $ or 4 m $ ^{2} $.", [[1, 2, 3], [5, 6]]),
    ("The reader took a word along $ ^{10,12-14}Smith $ and $ ^{15}Jones $.", [[10, 12, 13, 14], [15]]),
    ("Raised brackets $ ^{[1,2]} $ and plain [3].", [[1, 2], [3]]),
    ("Round (1), then (2, 3) and (4).", [[1], [2, 3], [4]]),
    ("The range [0, 1] is not a citation, but [2] is.", [[2]]),
])
def test_citations_by_number(text, numbers):
    assert cited(text, NUMBERED) == [(expected, "") for expected in numbers]


def test_a_number_that_is_not_in_the_list_is_reported():
    assert cited("One [3] and two [20, 21].", NUMBERED) == [([3], ""), ([20], "Not in the reference list: 21")]
    assert cited("One [3] and two [1819].", NUMBERED)[1] == ([], "Not in the reference list: 1819")
    assert link("Two [1819].", [Entry(str(n), "Text") for n in range(1, 30)])[0].citations[0].candidates == [17, 18]
    assert cited("One [3] and two [99].", NUMBERED)[1] == ([], "Not in the reference list: 99")


NAMED = [Entry(None, text) for text in (
    "Kim, B., & Cho, S. (2019). First.", "Kim, B., Park, J., & Lee, S. (2019). Second.", "Li, X., Wu, Y., & Hu, Z. (2020a). Third.",
    "Li, X., Ma, Y., & Hu, Z. (2020b). Fourth.", "L\u00f3pez-Rubio, E. (2018). Fifth.", "Jahanshahi, M. R., Kelly, J., & Masri, S. (2009). Sixth.")]


@pytest.mark.parametrize("text, numbers", [
    ("Known (Kim & Cho, 2019; Kim et al., 2019).", [[1, 2]]),
    ("Moreover, Kim and Cho (2019) did.", [[1]]),
    ("As in Li et al. (2020a, 2020b).", [[3, 4]]),
    ("As shown (see Lopez-Rubio 2018).", [[5]]),
    ("In the years (2013\u20132030) it grew.", []),
])
def test_citations_by_name(text, numbers):
    assert cited(text, NAMED) == [(expected, "") for expected in numbers]


def test_unclear_names_are_reported_and_not_guessed():
    assert cited("As in (Li et al., 2020).", NAMED) == [([], "Fits 2 references: Li et al. 2020")]
    assert cited("As in (Doe, 2020).", NAMED) == [([], "Not in the reference list: Doe 2020")]
    assert cited("As in (Jahanshali et al., 2009).", NAMED) == [([6], "")]  # a slip in a long name
    assert cited("As in (Kin et al., 2019).", [Entry(None, "Kimm, B., Park, J., & Lee, S. (2019). Second.")])[0][1]  # could be another person


def note(text, entries):
    [citation] = link(text, entries)[0].citations
    return citation.entries, citation.note, citation.problem


def test_slips_are_linked_with_a_note():
    assert note("As in (Jahanshali et al., 2009).", NAMED) == ([5], "Spelled slightly differently in the reference list: Jahanshali et al. 2009", "")
    event = [Entry(None, "Bao, Y. (2021). The first competition (IPC-SHM, 2020): A summary."), Entry(None, "Doe, A. (2020). Roofs.")]
    assert note("Images of the competition (IPC-SHM 2020).", event)[0] == [0]


def test_initials_and_the_order_of_names():
    zhang = [Entry(None, "Zhang, H., Qian, Z., & Liu, P. (2024). One."), Entry(None, "Zhang, T., Wang, D., & Lu, Y. (2024). Two.")]
    assert cited("T. Zhang et al. (2024) did.", zhang) == [([2], "")]
    full = [Entry(None, "Hu, Min, Li, Liangfu, 2019. One."), Entry(None, "Li, Liangfu, Hu, Min, 2019. Two.")]
    assert cited("Li and Hu (2019) did.", full) == [([2], "")] and cited("Hu and Li (2019) did.", full) == [([1], "")]


def test_a_missing_comma_between_two_numbers():
    entries = [Entry(str(n), "Text") for n in range(1, 31)]
    assert note("Seen [1819].", entries)[2]  # nothing else is known
    citations = link("One [17]. Two [1819]. Three [20].", entries)
    assert citations[1].citations[0].entries == [17, 18]
    assert link("One [17]. Two [1819]. Three [18, 20].", entries)[1].citations[0].problem  # 18 is cited elsewhere


def test_citations_by_label():
    entries = [Entry("AB01", "x"), Entry("C\u221702", "y")]
    assert cited("Known [AB01, C$^{*}$02] and [ZZ99].", entries) == [([1, 2], ""), ([], "Not in the reference list: ZZ99")]


# Matching

def test_identifiers():
    assert find_doi("Eng. 17 (2003), https://doi.org/10.1061/(ASCE)0887-3801(2003)17:4(255).") == "10.1061/(asce)0887-3801(2003)17:4(255)"
    assert find_doi("(doi: 10.1016/j.eng.2018.11.030), URL: https://a.b") == "10.1016/j.eng.2018.11.030"
    assert find_doi("no identifier") == ""
    assert find_arxiv("arXiv preprint arXiv:1701.07875.") == "1701.07875"


def test_a_record_must_agree_with_the_printed_reference():
    text = "Schmidhuber, J. Deep Learning in Neural Networks: An Overview. Neural Netw. 2015, 61, 85."
    assert fits(record("Deep learning in neural networks: An overview", "Schmidhuber", 2015), text)
    assert not fits(record("Deep learning", "Schmidhuber", 2015), text)  # another, shorter title
    assert not fits(record("Deep learning in neural networks: An overview", "LeCun", 2015), text)
    assert not fits(record("Deep learning in neural networks: An overview", "Schmidhuber", 2018), text)
    assert not fits(record("Something else entirely", "Schmidhuber", 2015), text, doi_printed=True)  # the printed DOI is wrong


def test_a_year_that_is_further_off_needs_the_same_volume_and_page():
    found = record("Deep learning in neural networks: An overview", "Schmidhuber", 2012)
    text = "Schmidhuber, J. Deep Learning in Neural Networks: An Overview. Neural Netw. 2015, 61, 85."
    assert not fits(found, text)
    assert fits({**found, "volume": "61", "pages": "85-117"}, text)


@pytest.mark.parametrize("text", [
    "A. Smith and B. Jones, \u201cCracks in old walls,\u201d J. Walls, 2001.", "Smith, A., Jones, B., 2001. Cracks in old walls. J. Walls 3.",
    "Smith, A., & Jones, B. (2001). Cracks in old walls. J. Walls, 3.", "Smith A, Jones B. Cracks in old walls. J Walls 2001;3:1.",
    "Smith, A.; Jones, B. Cracks in old walls. J. Walls 2001, 3.", "A. Smith, B. Jones, Cracks in old walls, J. Walls 3 (2001) 1.",
])
def test_titles(text):
    assert guess_title(text).rstrip(",") == "Cracks in old walls"


# Projects

class FakeService:
    """Answers like Crossref and arXiv, from a list of works."""

    def __init__(self, works=(), down=False):
        self.works, self.down, self.questions, self.at_once = works, down, [], 2

    def get(self, url, **query):
        self.questions.append(query)
        if self.down:
            raise Offline("no connection")
        if "id_list" in query:
            return b"<feed xmlns='http://www.w3.org/2005/Atom'></feed>"
        if "filter" in query:
            wanted = query["filter"].replace("doi:", "").split(",")
            found = [work for work in self.works if work["DOI"] in wanted]
        else:
            found = list(self.works)
        return json.dumps({"message": {"items": found}}).encode()


def item(doi, title, family, year):
    return {"DOI": doi, "title": [title], "author": [{"family": family, "given": "A."}], "issued": {"date-parts": [[year]]}, "type": "journal-article"}


WALLS = "Cracks in very old and thick stone walls"
FIRST = f"## 1 Introduction\n\nWalls crack [1]. Roofs leak [2]."


@pytest.fixture
def project(tmp_path, monkeypatch):
    """Two papers that both print [1] and [2], with different meanings."""
    lists = {
        "a.pdf": [Entry("1", f"A. Smith, {WALLS}, J. Walls 3 (2001) 1."), Entry("2", "B. Jones, Leaks in very old slate roofs, J. Roofs 4 (2002) 1.")],
        "b.pdf": [Entry("1", "B. Jones, Leaks in very old slate roofs, J. Roofs 4 (2002) 1."), Entry("2", f"Smith A. {WALLS}. J Walls 2001;3:1.")],
    }
    monkeypatch.setattr("assimilator.references.engine.read_paper", lambda path: (lists[path.name], ""))
    with Project(tmp_path / "p.sqlite") as project:
        for file in lists:
            project.save(Result(file, "x", "auto", "docling", "ok", "Walls crack [1]. Roofs leak [2].", markdown=f"# The title of paper {file[0]}\n"))
        yield project


def run(project, service=None, **options):
    lookup = service and Lookup(project, service, service)
    return link_project(project, "", online=bool(service), lookup=lookup, settings=Settings(), **options)


def test_the_same_number_in_two_papers_stays_apart(project):
    """The error of version 1: [1] of one paper replaced [1] of all others."""
    report = run(project)
    assert (report.entries, report.works, report.citations, report.problems) == (4, 4, 2 * 2, 0)
    texts = {work["id"]: work["text"] for work in project.works()}
    a, b = ([[texts[i] for i in s["citations"][0]["works"]] for s in project.sentences(paper["id"])] for paper in project.papers())
    assert "walls" in a[0][0] and "roofs" in a[1][0]
    assert "roofs" in b[0][0] and "walls" in b[1][0]
    assert len({entry["id"] for entry in project.entries()}) == 4


def test_lookup_fills_in_details_and_keeps_ids(project):
    run(project)
    before = {work["id"] for work in project.works()}
    service = FakeService([item("10.1/w", WALLS, "Smith", 2001), item("10.1/x", "Another title that is not cited at all", "Smith", 2001)])
    report = run(project, service)
    works = project.works()
    assert {work["id"] for work in works} <= before
    walls = next(work for work in works if work["doi"] == "10.1/w")
    assert (walls["cited_by"], walls["record"]["title"], walls["collected"]) == (2, WALLS, 0)
    assert report.found_online == 1
    assert next(work for work in works if "roofs" in work["text"])["record"] == {}  # not found, so nothing is made up
    asked = len(service.questions)
    assert run(project, service).works == report.works and len(service.questions) == asked  # answers are kept


def test_a_preprint_and_its_published_version_are_one_work():
    preprint = Item("a", entry_id=1, record=record(WALLS, "Smith", 1999, arxiv="1", kind="preprint"))
    journal = Item("b", entry_id=2, record=record(WALLS, "Smith", 2003, doi="10.1/j"))
    talk = Item("c", entry_id=3, record=record(WALLS, "Smith", 2001, doi="10.1/c", kind="proceedings-article"))
    other = Item("d", entry_id=4, record=record(WALLS, "Doe", 1999, arxiv="2", kind="preprint"))
    groups = _group([preprint, journal, talk, other])
    assert sorted(sorted(item.entry_id for item in group) for group in groups) == [[1, 3], [2], [4]]
    assert _best_record(next(g for g in groups if len(g) == 2))["doi"] == "10.1/c"


def test_small_spelling_differences_do_not_make_a_new_work():
    known = Item(f"A. Smith, {WALLS}, 2001.", entry_id=1, record=record(WALLS, "Smith", 2001, doi="10.1/w"))
    typo = Item("Smith, A., 2001. Cracks in very old and thick stone wall. J. Walls 3.", entry_id=2)
    later = Item(f"Smith, A., 2009. {WALLS}. J. Walls 11.", entry_id=3)
    other = Item(f"Doe, B., 2001. {WALLS}. J. Walls 3.", entry_id=4)
    groups = _group([typo, later, known, other])
    assert sorted(sorted(item.entry_id for item in group) for group in groups) == [[1, 2], [3], [4]]


def test_a_record_without_authors_is_marked():
    assert "check" in _work([Item("text", entry_id=1, record={**record(WALLS, "", 2001, doi="10.1/w"), "authors": []})])["record"]


def test_a_printed_doi_of_another_work_is_rejected():
    assert not fits(record(WALLS, "Doe", 2001), f"A. Smith, {WALLS}, 2001.", doi_printed=True)


def test_without_a_connection_the_links_are_still_there(project):
    report = run(project, FakeService(down=True))
    assert report.not_looked_up == "no connection"
    assert report.citations == 4 and len(project.sentences(1)) == 2


def test_details_found_earlier_stay_without_a_connection(project):
    run(project, FakeService([item("10.1/w", WALLS, "Smith", 2001)]))
    known = [work["record"] for work in project.works()]
    assert run(project).found_online == 1  # not asked to go online
    project._db.execute("DELETE FROM lookups WHERE question LIKE '%roofs%'")
    assert run(project, FakeService(down=True)).not_looked_up == "no connection"  # a new question, but no connection
    assert [work["record"] for work in project.works()] == known


def test_a_project_of_the_first_version_can_be_opened(tmp_path):
    import sqlite3

    from assimilator.store import SCHEMA
    path = tmp_path / "old.sqlite"
    old = sqlite3.connect(path)
    old.executescript(SCHEMA.split("CREATE TABLE IF NOT EXISTS works")[0] + "PRAGMA user_version = 1;")
    old.close()
    for _ in range(2):
        with Project(path) as project:
            assert project.papers() == [] and project.works() == []


# Settling unclear citations

AUTHORS = ["Adams", "Baker", "Clark", "Davis", "Evans"]


@pytest.fixture
def linked_pdf(tmp_path):
    """A PDF with six citations. The last one fits two references, and its link leads to the second."""
    said = [f"Study number {i} looked at {name.lower()} walls and floors ({name} 2001)." for i, name in enumerate(AUTHORS)]
    said.append("Later work measured the cracks in tunnels (Zhang 2017).")
    printed = [f"{name}, A. (2001). Walls and floors of {name.lower()}. J. Walls." for name in AUTHORS]
    printed += ["Zhang, A. (2017). Asphalt roads seen from above. J. Roads.", "Zhang, D. (2017). Long tunnels seen from inside. J. Roads."]
    height = lambda line: 780 - 11 * line
    links = [((40, height(i + 1) - 13, 500, height(i + 1) - 2), 2, height(place + 1) + 6) for i, place in enumerate([0, 1, 2, 3, 4, 6])]
    path = make_pdf(tmp_path / "linked.pdf", ["\n".join(["Introduction", "", *said]), "\n".join(["References", *printed])], links)
    return path, " ".join(said), [Entry(None, text) for text in printed]


def test_the_links_of_a_pdf_lead_to_the_references(linked_pdf):
    path, text, entries = linked_pdf
    links = PdfLinks(path, entries)
    found = [(citation, links.targets(sentence.text, citation.marker, start)) for sentence in link(text, entries) for citation, start in settling.places(sentence)]
    clear, unclear = found[:-1], found[-1][1]
    assert links.check([(targets, citation.entries[0]) for citation, targets in clear])
    assert [i for i in range(len(entries)) if links.leads_to(unclear, i)] == [6]
    wrong = [(targets, (citation.entries[0] + 1) % 5) for citation, targets in clear]
    assert not links.check(wrong)  # links that disagree with the clear citations are not used


ZHANG = [Entry(None, "Zhang, A., Wang, K., & Li, B. (2017). Asphalt roads."), Entry(None, "Zhang, D., Li, Q., & Chen, Y. (2017). Long tunnels.")]


def settled(tmp_path, monkeypatch, text, records, scores):
    asked = []
    monkeypatch.setattr(settling, "score", lambda pairs, *_: asked.extend(pairs) or scores)
    monkeypatch.setattr("assimilator.references.engine.read_paper", lambda path: (ZHANG, ""))
    with Project(tmp_path / "s.sqlite") as project:
        project.save(Result("a.pdf", "x", "auto", "docling", "ok", text, markdown="# A title\n"))
        found = FakeService([{**item(doi, title, "Zhang", 2017), "author": [{"family": "Zhang", "given": given}]} for doi, title, given in records])
        report = run(project, found)
        [citation] = project.sentences(1)[0]["citations"]
        texts = {entry["id"]: entry["text"] for entry in project.entries(1)}
        return [texts[i][:9] for i in citation["entries"]], citation["note"], citation["problem"], report.problems, asked


ROADS, TUNNELS = ("10.1/a", "Asphalt roads", "Allen"), ("10.1/d", "Long tunnels", "Dejin")


def test_the_full_name_settles_a_citation(tmp_path, monkeypatch):
    entries, note, problem, open_ones, asked = settled(tmp_path, monkeypatch, "Dejin Zhang et al. (2017) did it.", [ROADS, TUNNELS], None)
    assert (entries, problem, open_ones, asked) == (["Zhang, D."], "", 0, []) and "full name" in note


def test_the_meaning_settles_a_citation_only_with_a_clear_margin(tmp_path, monkeypatch):
    text = "Cracks were measured in very long tunnels (Zhang et al. 2017)."
    assert settled(tmp_path, monkeypatch, text, [ROADS, TUNNELS], [1.0, 2.0])[:3] == ([], "", "Fits 2 references: Zhang et al. 2017")


def test_a_clear_margin_is_enough(tmp_path, monkeypatch):
    entries, note, problem, open_ones, asked = settled(tmp_path, monkeypatch, "Cracks were measured in very long tunnels (Zhang et al. 2017).", [ROADS, TUNNELS], [-10.0, 12.0])
    assert (entries, problem, open_ones) == (["Zhang, D."], "", 0) and note.startswith("Best fit")
    assert asked[0][0] == "Cracks were measured in very long tunnels"


def test_without_the_model_the_user_decides(tmp_path, monkeypatch):
    assert settled(tmp_path, monkeypatch, "Cracks in very long tunnels (Zhang et al. 2017).", [ROADS, TUNNELS], None)[2]


def test_only_the_words_of_the_citation_count():
    entries = [Entry(None, "Doe, A. (2020). Roofs."), Entry(None, "Roe, B. (2021). Walls.")]
    sentences = link("Tools for finding leaks in roofs (Doe, 2020) and for measuring cracks in walls (Roe, 2021) exist.", entries)
    assert [settling.clause(sentences[0].text, citation, start, sentences) for citation, start in settling.places(sentences[0])] == [
        "Tools for finding leaks in roofs", "and for measuring cracks in walls"]
