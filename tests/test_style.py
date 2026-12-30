"""How the user writes. The PDFs are not read here: their text is made up."""
import pytest

from assimilator.drafting import style
from assimilator.drafting.style import LEAST, NoStyle, apart, describe, introduction_of, learn, measure, sentences_of, with_style
from test_drafting import client, library, project, store  # noqa: F401

BODY = " ".join(f"However, we analyzed the color of bridge number {word} with a small camera [3]." for word in ("one", "two", "three", "four", "five") * 8)


def test_only_whole_sentences_count():
    kept, named = sentences_of("12.5 0.3 7 8 9 1.\nSmith et al. [4] found cracks in many old con-\ncrete bridges (Doe, 2019). 12.5 0.3 7 8 9 1 2 3 4 5 6.\nToo short. A heading without an end")
    assert kept == ["Smith et al found cracks in many old concrete bridges."] and named == 1


def test_the_introduction_is_taken_without_its_neighbours():
    text = f"Title\nAbstract\nWe did things.\n1. Introduction\n{BODY}\n2. Methods\nNot this one.\nReferences\n[1] Nor this."
    assert introduction_of(text).strip() == BODY and "Nor this" not in introduction_of(text.replace("2. Methods", "Methods"))


def test_the_description_says_what_was_measured():
    text = describe(measure(sentences_of(BODY)[0]))
    assert all(part in text for part in ("about 13 words", "“we”", "begins with one, such as “however”", "American")) and "often introduced by the names" not in text
    other = describe(measure(["The colour was analysed by the authors and the behaviour was modelled in this study."] * 30, named=10))
    assert all(part in other for part in ("passive voice is common", "“this study”", "British", "names of its authors", "hardly ever begin")) and "“we” and" not in other
    assert "spelling" not in describe(measure(["The advised men raised a promised and revised house."] * 30))  # these words are the same in both


def test_learning(tmp_path, monkeypatch, store):  # noqa: F811
    for name in ("mine.pdf", "scan.pdf"):
        (tmp_path / name).write_bytes(b"")
    monkeypatch.setattr(style, "stored_text", lambda path, _: BODY if path.stem == "mine" else "")
    found = learn(list(tmp_path.glob("*.pdf")))
    assert found["papers"] == ["mine.pdf"] and found["unread"] == ["scan.pdf"] and "bridge" not in found["text"]  # nothing of the papers themselves
    with pytest.raises(NoStyle):
        learn([tmp_path / "scan.pdf"])
    assert LEAST <= 40


def test_the_style_is_a_part_of_the_request():
    whole = with_style("My topic.", "Short sentences.")
    assert apart(whole)[0] == "My topic." and apart(whole)[1].endswith("Short sentences.") and "changes no claim" in whole
    assert with_style("My topic.", " ") == "My topic." and apart("My topic.") == ("My topic.", "")


def test_the_server(client, tmp_path, monkeypatch):  # noqa: F811
    empty = {"text": "", "papers": [], "unread": []}
    folder = tmp_path / "own"
    folder.mkdir()
    assert client.get("/api/style").json() == empty
    assert "no PDF" in client.post("/api/style", json={"folder": str(folder)}).json()["detail"] and client.post("/api/style", json={"folder": "nowhere"}).status_code == 400
    (folder / "mine.pdf").write_bytes(b"")
    assert "too little text" in client.post("/api/style", json={"folder": str(folder)}).json()["detail"]
    monkeypatch.setattr(style, "stored_text", lambda *_: BODY)
    assert client.post("/api/style", json={"folder": str(folder)}).json()["papers"] == ["mine.pdf"]
    assert client.put("/api/style", json={"text": "Short."}).json() == {"text": "Short.", "papers": ["mine.pdf"], "unread": []} == client.get("/api/style").json()
    assert client.put("/api/style", json={"text": "x" * 5000}).status_code == 422
    assert client.delete("/api/style").json() == empty == client.get("/api/style").json()
