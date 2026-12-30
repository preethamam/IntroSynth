"""Keeping only the strongest citations, with made-up meanings. No test here may reach the network or a model."""
import json

import pytest

from assimilator.drafting.check import cited, plain
from assimilator.drafting.parts import _task
from assimilator.drafting.prompts import CITATIONS, messages
from assimilator.drafting.strongest import CHOICES, claims_of, fewer, keep, only_strongest, strengths
from assimilator.drafting.support import make_supported
from test_drafting import library, project, store  # noqa: F401
from test_follow import ADDRESS, app, finished  # noqa: F401
from test_writing import MATERIAL

CLAIM = "Steel bridges rust in salt water"
ABOUT = {1: {"name": "Adams", "own": ["Steel bridges rust quickly in salt water."], "others": []},
         2: {"name": "Brown", "own": [], "others": ["[W2] studied how wood rots."]},
         3: {"name": "Clark", "own": [], "others": ["Steel bridges rust in salt water [W3]."]},
         4: {"name": "Davis", "own": ["Steel bridges rust in salt water [W3]."], "others": []}}


def none(claims, others):
    return None


def thin(text, choice="auto", **options):
    return only_strongest(text, ABOUT, none, choice, **options)


def test_the_claim_is_what_stands_before_the_brackets():
    found = claims_of("Steel bridges rust in water [W1, W2], and old wood also rots there [W3], too [W4].")
    assert [(claim, works, number) for _, claim, works, number in found] == [("Steel bridges rust in water", [1, 2], 0), ("and old wood also rots there", [3], 0), ("Steel bridges rust in water, and old wood also rots there, too.", [4], 0)]


def test_only_strong_works_stay_and_the_words_too():
    text = f"# Steel\n\n{CLAIM} [W2, W1, W3]. Wood is weak [W2]."
    assert thin(text) == f"# Steel\n\n{CLAIM} [W1, W3]. Wood is weak [W2]." and thin(text, "all") == text
    assert thin(text, "1") == thin(f"{text}", "1") and len(cited(thin(f"{CLAIM} [W2, W1, W3].", "1"))) == 1
    assert plain(thin(text, "1")) == plain(text)


def test_a_paper_that_only_tells_it_is_weaker():
    strength = strengths([(CLAIM, 3), (CLAIM, 4), (CLAIM, 9)], ABOUT, none)
    assert strength[CLAIM, 3] > strength[CLAIM, 4] > strength[CLAIM, 9] == 0


def test_the_meaning_counts_with_the_words():
    def likeness(claims, others):
        return [[0.9 if "wood" in other else 0.0 for other in others] for _ in claims]

    strength = strengths([(CLAIM, 2), (CLAIM, 3)], ABOUT, likeness)
    assert strength == {(CLAIM, 2): pytest.approx(0.6), (CLAIM, 3): pytest.approx(1 / 3)}


def test_what_stays():
    strength = {1: 0.9, 2: 0.88, 3: 0.86, 4: 0.85, 5: 0.2}.get
    assert keep([5, 4, 3, 2, 1], strength, "auto") == [3, 2, 1] and keep([1, 5], strength, "auto") == [1]
    assert keep([5, 1], strength, "2") == [5, 1] and keep([1, 2, 3], strength, "1") == [1]
    assert keep([1, 2, 3], strength, "auto", lambda work: work == 1) == [2, 3]  # a doubted one goes first
    assert keep([1, 2], strength, "2", {1: 2, 2: 1}.get) == [2] and keep([1], strength, "1", lambda _: 2) == [1]
    assert keep([1, 5, 2], strength, "1", sure={5, 2}) == [5, 2]  # the user's word counts more than the number
    assert keep([], strength, "auto") == []


def test_no_sentence_is_corrected_for_a_work_that_goes_anyway():
    asked = []

    def ask(content, form, words):
        asked.append(content[0]["content"])
        if "# Citations to check" not in content[1]["content"]:
            return None  # no correction
        lines = content[1]["content"].split("# Citations to check\n\n")[1].splitlines()
        return json.dumps({number: {"reason": "R", "verdict": "no" if "[W2] in" in line else "yes"} for number, line in enumerate(lines, 1)})

    text, notes = make_supported(f"{CLAIM} [W1, W2].", ABOUT, ask, 5, choose=lambda text, doubt: thin(text, "3", doubt=doubt))
    assert (text, notes, len(asked)) == (f"{CLAIM} [W1].", {}, 1)
    assert make_supported(f"{CLAIM} [W2].", ABOUT, ask, 5, choose=lambda text, doubt: thin(text, doubt=doubt))[1][f"{CLAIM} [W2]."]["code"] == "support"


def test_sentences_that_are_left_out():
    text = f"{CLAIM} [W1, W2]."
    assert thin(text, skip={text}) == text != thin(text)


def test_a_finished_draft_keeps_the_marks_and_loses_old_notes():
    text, claim = f"{CLAIM} [W1, W2, W3].", f"{CLAIM}."
    problems = [{"code": "support", "text": claim, "works": [{"work": 1, "verdict": "no", "reason": ""}]},
                {"code": "close", "text": claim, "wordings": [{"tone": "plain", "text": "Salt [W1, W2] harms steel [W1, W3]."}]}, {"code": "none", "text": ""}]
    new, left = fewer(text, problems, ABOUT, none, "1", {})
    assert new == f"{CLAIM} [W3]." and [one["code"] for one in left] == ["close", "none"]
    assert left[0]["wordings"][0]["text"] == "Salt harms steel [W3]." and "W2" in problems[1]["wordings"][0]["text"]
    assert fewer(text, problems, ABOUT, none, "1", {(2, claim): True})[0] == f"{CLAIM} [W2]."
    assert fewer(text, problems, ABOUT, none, "auto", {(3, claim): False, (1, claim): True})[0] == f"{CLAIM} [W1]."


def test_the_model_is_told_too():
    assert set(CITATIONS) == set(CHOICES)
    assert CITATIONS["2"] in messages(MATERIAL, "", 500, 1, 1, citations="2")[1]["content"][1]["text"] and CITATIONS["auto"] in messages(MATERIAL, "", 500, 1, 1)[1]["content"][1]["text"]
    parts = [("Steel", "On steel.", [], 0.5), ("Research gap", "The gap.", [], 0.5)]
    assert CITATIONS["1"] in _task(MATERIAL, "", "", parts, 0, "", 500, citations="1")[0] and "Citations:" not in _task(MATERIAL, "", "", parts, 1, "", 500)[0]


def test_the_choice_in_the_settings(app):  # noqa: F811
    assert app.get("/api/system").json()["preferences"]["citations"] == "auto"
    assert app.put("/api/preferences", json={"citations": "2"}).json()["preferences"]["citations"] == "2" == app.get("/api/system").json()["preferences"]["citations"]
    assert app.put("/api/preferences", json={"citations": "9"}).status_code == 422


def test_a_new_version_with_fewer_citations(app, project):  # noqa: F811
    draft = finished(project)
    works = cited(draft["text"])[:1] + [work for work in project.some_works(range(1, 50)) if work not in cited(draft["text"])][:1]
    project.save_draft(draft["id"], text=f"They grow [{', '.join(f'W{work}' for work in works)}].", works=project.some_works(works))
    address = f"{ADDRESS}/{draft['id']}/fewer"
    assert app.post(address, json={"citations": "3"}).json() == {"id": draft["id"], "removed": 0}
    app.put(f"{ADDRESS}/{draft['id']}/mark", json={"work": works[1], "claim": "They grow.", "fits": True})
    found = app.post(address, json={"citations": "1"}).json()
    new = app.get(f"{ADDRESS}/{found['id']}").json()
    assert found["removed"] == 1 and found["id"] != draft["id"] and new["text"] == f"They grow [W{works[1]}]." and list(new["works"]) == [str(works[1])]
    row = next(one for one in app.get(ADDRESS).json()["drafts"] if one["id"] == found["id"])
    assert (row["version"], row["change"], row["cost"], row["edited"]) == (2, "Keep at most 1 citation behind each claim", 0, 0)
    assert app.post(address, json={"citations": "all"}).status_code == 422
