import pytest

from assimilator.extraction.checks import find_flags, repeated_words, words
from assimilator.extraction.cleanup import clean, reason
from assimilator.extraction.slicer import slice_introduction

from fake import BODY

W60 = " ".join(["word"] * 60)
W200 = " ".join(["word"] * 200)


@pytest.mark.parametrize("markdown, text, status", [
    ("# T\n## Abstract\nabs\n## 1. Introduction\nA one.\n## 1.1 Aim\nB two.\n## 2. Method\nC", "A one.\n## 1.1 Aim\nB two.", "ok"),
    ("## I. INTRODUCTION\nA\n## II. DATA\nB", "A", "ok"),
    ("## Introduction\nA\n## Results\nB", "A", "ok"),
    ("## 1 | INTRODUCTION\nA\n## Abstract\nx\n## 2 | NEXT\nB", "A", "ok"),
    ("## Results\nB", "", "no_heading"),
    ("## 1 Introduction\nA", "A", "no_end"),
    ("## Chapter 1\n\n## Introduction\n\n## 1.1 Aim\nA\n## Chapter 2\n\n## Review\nB", "## 1.1 Aim\nA", "ok"),
    ("## Introduction ...... 5\n## 1 Introduction\nA\n## 2 X\nB", "A", "ok"),
    ("## INTRODUCTION\nA\n## © ASCE\nB\n## [23,34]\n## Table 1\n## METHODOLOGY\nC", "A\nB", "ok"),  # stray headings
    ("## Introduction\nA\n## Crack types\nB\n## Methods\nC", "A", "unsure_end"),
    (f"# T\n\n{W60}\n\nKeywords a, b\n\n{W200}\n\n## Results\nB", W200, "guessed"),
    (f"## Abstract\n{W60}\n## 1. Introduction\n\n## 2. Related\nB", "", "ok"),  # never take the abstract
    (f"## Keywords\n\na, b\n\n{W60}\n\n## 1 Introduction\n## 2 X\nB", W60, "recovered"),
    (f"# T\nabs\n\nKey words: a, b\n\n{W60}\n\n## 1. Introduction\n\n## 2. Related\nB", W60, "recovered"),
    (f"# T\nA. Author\n\n{W60}\n\n{W200}\n\n## Results\nB", W200, "guessed"),
    (f"# T\n\n{W60}\n\n## About the authors\n\nA. Author (left)\n\nChief Scientist, X\n\n{W200}\n\n## Results\nB", W200, "guessed"),
    (f"# T\n\n{W60}\n\n{W200}\n\n## Topic\nmore", "", "no_heading"),  # no clear end
])
def test_slicer(markdown, text, status):
    found, got = slice_introduction(markdown)
    assert (found.strip(), got) == (text, status)


@pytest.mark.parametrize("line", [
    "Figure 1 shows the process, and Table 2 lists the results.", "Table 1 lists them.", "Yang et al. [3] used a CNN to find cracks.",
    "The dataset was received in 2020 and is described below.", "Smith et al. (2020) studied 12 images.",
    "University campuses, roads, bridges, and tunnels have been studied.", "• Chapter 2 provides a review", "The model reached an mAP@0.5 of 0.91.",
    '<div style="text-align: center;">a long sentence that starts in lower case because the page layout has split it in the middle</div>',
])
def test_cleanup_keeps_prose(line):
    assert reason(line) is None


@pytest.mark.parametrize("line", [
    "Fig. 1. The entire process.", "F I G U R E 1 A data set", "Table 1", "| a | b |", "<!-- image -->", "Page 2 of 22", "- 4 -",
    "* Corresponding author at: X. E-mail address: a@b.cn (C. Liu)", "Measurement 196 (2022) 111219", "GAO ET AL.",
    "1 Department of Mechanical Engineering, University of X, City, Country", "Manuscript submitted January 21, 2011; revised March 8, 2011.",
    '<div style="text-align: center;">The parameters of UAV</div>',
])
def test_cleanup_removes_clutter(line):
    assert reason(line)


def test_cleanup_reports_what_it_removed():
    text, removed = clean("A one.\n\nTable 1\n\nThe title\n\n| a | b |\n\nB two.")
    assert text == "A one.\n\nB two."
    assert len(removed) == 3


def codes(text, status="ok", scanned=False, source=None):
    return [flag.code for flag in find_flags(text, status, scanned, text if source is None else source)]


def test_good_introduction_has_no_flags():
    assert codes(BODY) == []


def test_line_breaks_and_dashes_are_not_inventions():
    source = BODY.replace("concrete", "con-\ncrete").replace(" ", "\n")
    assert codes(BODY, source=source) == []
    assert words("[1-3]") == words("[1\u20133]")


def test_invented_words_are_flagged():
    invented = BODY.replace("method 7 gives", "method 7 may produce the same effect on the data and gives")
    flags = find_flags(invented, "ok", False, BODY)
    assert [flag.code for flag in flags] == ["not_in_pdf"]
    assert "produce the same effect" in flags[0].message


def test_other_doubts_are_flagged():
    assert codes("") == ["not_found"]
    assert codes(BODY, source="\x01\x02 unreadable") == ["unchecked"]
    assert codes(BODY + " " + BODY) == ["repeated"]
    assert repeated_words(BODY) == 0
    assert codes(BODY, scanned=True, source="") == ["scan"]
    assert codes(BODY + " Correspondence to a.person@example.org.") == ["leftover"]
    assert codes("Only a few words [1].") == ["short"]
    for status in ("guessed", "recovered", "no_end", "unsure_end"):
        assert codes(BODY, status) == [status]


@pytest.mark.parametrize("before, after, joined", [
    ("used to segment the images of", "cracks in walls.", " "),
    ("were used in public data sets such as", "KITTI and Cityscapes.", " "),
    ("which were combined with ran-", "dom forests.", ""),
    ("and we developed this open-", "source tool for it.", "-"),
    ("were used to segment the images.", "of cracks in walls.", None),
    ("were used to segment the images. $ ^{8} $", "cracks in walls.", None),
    ("were used to segment the images", "Chief Scientist", None),
])
def test_paragraphs_split_by_a_page_break_are_joined(before, after, joined):
    start = "In earlier studies on this topic many different methods "
    text = clean(f"{start}{before}\n\n{after}", "A random forest is an open-source tool.")[0]
    assert text == start + (f"{before}\n\n{after}" if joined is None else before.rstrip("-") + joined + after)


def test_words_of_a_figure_inside_a_sentence_are_removed():
    start = "This model in turn produces many different kinds of crack and label images. The"
    end = "data are then used to train a network."
    text, removed = clean(f"{start}\n\nAsphalt damage Transformation\n\nDomain Adaptation\n\n{end}")
    assert text == f"{start} {end}"
    assert [reason for reason, _ in removed] == ["label", "label"]
    kept = f"{start[:-4]}\n\nDomain Adaptation\n\n{end}"  # the sentence before is complete, so this may be a heading
    assert clean(kept)[0] == kept
