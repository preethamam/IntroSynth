"""Keeping only the strongest citations, with made-up meanings. No test here may reach the network or a model."""
import json

import pytest

from assimilator.drafting.check import cited, plain
from assimilator.drafting.parts import _task
from assimilator.drafting.prompts import CITATIONS, messages
from assimilator.drafting.spread import RULES, spread
from assimilator.drafting.strongest import CHOICES, OFTEN, claims_of, fewer, keep, least_of, notes_on, only_strongest, strengths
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


def test_a_sentence_about_several_papers_keeps_so_many():
    assert [least_of(text) for text in ("Both papers test masks", "Three recent studies say so", "Several graph-based studies agree", "Cracks grow", "These approaches differ", "both sides rust")] == [2, 3, 2, 1, 1, 1]
    strength = {1: 0.9, 2: 0.1, 3: 0.05}.get
    assert keep([1, 2, 3], strength, "auto", least=2) == [1, 2] and keep([1, 2, 3], strength, "1", least=2) == [1, 2] and keep([1], strength, "1", least=2) == [1]
    assert thin("Both papers say that steel bridges rust in salt water [W1, W2].") == "Both papers say that steel bridges rust in salt water [W1, W2]."
    assert [one["code"] for one in notes_on("Both papers test masks for bridges [W1].")] == ["count"] and notes_on("Both papers test masks for bridges [W1, W2].") == notes_on("Both papers test masks [W1], also on bridges [W2].") == []


def test_one_paper_does_not_stand_behind_everything():
    same = {"others": []}
    about = {1: {"name": "Long", "own": [f"Fact{'abcdefgh'[at]} holds for every steel bridge here." for at in range(8)], **same},
             **{at + 2: {"name": "Short", "own": [f"Fact{'abcdefgh'[at]} holds for every steel bridge."], **same} for at in range(8)}}
    claims = [f"Fact{'abcdefgh'[at]} holds for every steel bridge" for at in range(8)]
    text = " ".join(f"{claim} [W1, W{at + 2}]." for at, claim in enumerate(claims))
    new = only_strongest(text, about, none, "auto")
    works = [works for _, _, works, _ in claims_of(new)]
    assert sum(1 in one for one in works) == OFTEN and all(at + 2 in one for at, one in enumerate(works)) and plain(new) == plain(text)
    assert only_strongest(text, about, none, "all") == text
    assert sum(1 in one for one in (works for _, _, works, _ in claims_of(only_strongest(text, about, none, "auto", sure=lambda work, _: work == 1)))) == 8  # the user has marked them as right
    alone = " ".join(f"{claim} [W1]." for claim in claims)
    assert only_strongest(alone, about, none, "auto") == alone  # nothing can take its place, so the user is told
    assert [(one["code"], "[W1] is cited in 8 sentences" in one["message"]) for one in notes_on(alone)] == [("often", True)] and notes_on(new) == []


FACTS = "abcdefgh"
LONG = {1: {"name": "Long", "own": [f"Fact{letter} holds for every steel bridge here." for letter in FACTS], "others": []},
        **{at + 2: {"name": "Short", "own": [f"Fact{letter} holds for every steel bridge."], "others": []} for at, letter in enumerate(FACTS[:5])}}
ALONE = " ".join(f"Fact{letter} holds for every steel bridge [W1]." for letter in FACTS)


def model(states=lambda claim, listed: True, verdict="yes"):
    """A made-up model: does the first sentence state the claim, and does a cited work support its sentence?"""
    def ask(content, form, words):
        if content[0]["content"] != RULES:
            return json.dumps({number: {"reason": "R", "verdict": verdict} for number in form["required"]})
        claim, listed = content[1]["content"].split("# Claim\n\n")[1].split("\n\n# Sentences", 1)
        return json.dumps({"claim": "C", "sentence": 1, "missing": "", "states": "yes" if claim.split()[0] in listed and states(claim, listed) else "no"})
    return ask


def test_other_papers_take_the_places():
    new, notes = spread(ALONE, LONG, none, model())
    works = [works for _, _, works, _ in claims_of(new)]
    assert works == [[2], [3], [4], [5], [6], [1], [1], [1]] and plain(new) == plain(ALONE)  # nobody else says the last three
    assert notes[0] == {"code": "moved", "message": notes[0]["message"], "works": [{"work": 2, "verdict": "yes", "reason": "It says: “Facta holds for every steel bridge.”"}], "taken": {1: 2}} and set(notes) == {0, 1, 2, 3, 4}
    assert spread(new.replace(" [W1].", ".", 1), LONG, none, None)[1] == {}  # twice is fine, so nothing is asked


def test_a_paper_must_state_the_claim():
    assert spread(ALONE, LONG, none, model(lambda claim, listed: False)) == (ALONE, {})
    assert spread(ALONE, LONG, none, lambda *_: None) == (ALONE, {})  # no answer changes nothing
    assert spread(ALONE, LONG, none, model(), sure=lambda work, sentence: True) == (ALONE, {})
    assert all(note["works"][0]["work"] != 2 for note in spread(ALONE, LONG, none, model(), doubt=lambda work, sentence: work == 2)[1].values())


def test_what_nobody_says_loses_its_source():
    new, notes = spread(ALONE, LONG, none, model(lambda claim, listed: False, "no"))
    assert len(cited(new)) == 1 and new.count("[W1]") == OFTEN and " ." not in new and [note["code"] for note in notes.values()] == ["unsourced"] * 6 and "works" not in notes[0]


def test_a_finished_draft_gets_other_sources():
    text = ALONE
    first = "Facta holds for every steel bridge."
    problems = [{"code": "close", "text": first, "wordings": [{"tone": "plain", "text": "Every bridge knows it [W1]."}]}, {"code": "support", "text": first, "works": [{"work": 1, "verdict": "partly", "reason": ""}]}]
    new, left = fewer(text, problems, LONG, none, "auto", {}, lambda text, doubt, sure: spread(text, LONG, none, model(), doubt, sure))
    assert left[0]["wordings"][0]["text"] == "Every bridge knows it [W2]." and [one["code"] for one in left] == ["close"] + ["moved"] * 5 and "taken" not in left[1]
    new, notes = make_supported(text, LONG, model(), 2, spread=lambda text: spread(text, LONG, none, model()))
    assert notes["Facta holds for every steel bridge [W2]."]["code"] == "moved" and len(notes) == 5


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


def test_the_user_can_keep_what_was_found(app, project):  # noqa: F811
    draft = finished(project)
    claim = "They grow."
    project.save_draft(draft["id"], problems=[{"code": "close", "message": "M", "text": claim}, {"code": "copied", "message": "M", "text": claim}])
    address = f"{ADDRESS}/{draft['id']}"
    kept = lambda: {one["code"]: one["kept"] for one in app.get(address).json()["problems"]}
    assert app.put(f"{address}/keep", json={"codes": ["close"], "claim": claim, "kept": True}).status_code == 200 and kept() == {"close": True, "copied": False}
    assert app.put(f"{address}/keep", json={"codes": ["copied"], "claim": claim, "kept": True}).status_code == 409  # must be written anew
    assert app.put(f"{address}/keep", json={"codes": ["close"], "claim": "Another one.", "kept": True}).status_code == 409
    app.put(f"{address}/keep", json={"codes": ["close"], "claim": claim, "kept": False})
    assert kept() == {"close": False, "copied": False}
    project.keep(draft["family"], ["close"], claim, True)
    project.delete_draft(draft["id"])
    assert project.kept(draft["family"]) == set()
