"""Going through the citations of a draft and marking them. No test here may reach the network or a paid model."""
from assimilator.drafting.review import citations_of
from test_drafting import library, project, store  # noqa: F401
from test_export import ADDRESS, app, draft, save  # noqa: F401


def test_every_citation_has_its_sentence():
    text = "# Old [W1]\n\nRust is old [W2, W3]. Nobody cares. [W4]\n\n[W5] begins here, and again [W5]."
    found = [(one["place"], one["work"], one["claim"], one["sentence"]) for one in citations_of(text)]
    assert found[:3] == [(0, 1, "# Old", None), (0, 2, "Rust is old.", 0), (1, 3, "Rust is old.", 0)]
    assert found[3][1:3] == (4, "Nobody cares.") and [one[1] for one in found[4:]] == [5, 5] and found[4][2] == found[5][2]
    assert all(text[one["at"]] == "[" for one in citations_of(text)) and citations_of("Nothing.") == []


def shown(app, draft_id):  # noqa: F811
    return app.get(f"{ADDRESS}/{draft_id}").json()["citations"]


def mark(app, draft_id, one, fits):  # noqa: F811
    return app.put(f"{ADDRESS}/{draft_id}/mark", json={"work": one["work"], "claim": one["claim"], "fits": fits}).status_code


def test_marks_stay_and_can_be_taken_away(app, draft):  # noqa: F811
    first, second = shown(app, draft["id"])
    assert first["fits"] is None and mark(app, draft["id"], first, True) == mark(app, draft["id"], second, False) == 200
    assert [one["fits"] for one in shown(app, draft["id"])] == [True, False]
    assert mark(app, draft["id"], second, None) == 200 and shown(app, draft["id"])[1]["fits"] is None
    assert mark(app, draft["id"], {**first, "claim": "Something else."}, True) == 409


def test_a_mark_holds_in_a_new_version_until_its_sentence_changes(app, project, draft):  # noqa: F811
    box = app.get(f"{ADDRESS}/{draft['id']}").json()["box"]
    for one in shown(app, draft["id"]):
        mark(app, draft["id"], one, True)
    new = save(app, draft["id"], "Hello. Rust is old [1]. Everybody cares [2]. Rust is old [2].", box["works"]).json()["id"]
    assert [one["fits"] for one in shown(app, new)] == [True, None, None]  # a changed sentence, and another work, must be checked again
    app.delete(f"{ADDRESS}/{draft['id']}")
    assert shown(app, new)[0]["fits"] is True  # one version is left
    app.delete(f"{ADDRESS}/{new}")
    assert project.marks(draft["family"]) == {}


def test_another_draft_has_marks_of_its_own(app, project, draft):  # noqa: F811
    mark(app, draft["id"], shown(app, draft["id"])[0], True)
    other = project.add_drafts(1, prompt="", length=500, model="m", model_name="M")[0]
    project.save_draft(other, text=draft["text"], state="done")
    assert [one["fits"] for one in shown(app, other)] == [None, None]
