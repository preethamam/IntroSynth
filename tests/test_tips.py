"""Every control of the app must explain itself with a tooltip."""
import re
from pathlib import Path

import pytest

PAGES = sorted((Path(__file__).resolve().parent.parent / "web" / "src").glob("*.tsx"))


def controls(code):
    """The opening tag of every button, link and field. Text fields with several lines have a visible hint instead."""
    for start in re.finditer(r"<(button|a|input|select|summary)(?=[\s>])", code):
        depth, end = 0, start.end()
        while depth or code[end] != ">":
            depth += {"{": 1, "}": -1}.get(code[end], 0)
            end += 1
        yield code.count("\n", 0, start.start()) + 1, code[start.start():end]


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_every_control_has_a_tooltip(page):
    code = page.read_text(encoding="utf-8")
    assert [f"line {line}: {tag[:80]}" for line, tag in controls(code) if "data-tip=" not in tag] == []


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_no_plain_browser_tooltips(page):
    tags = re.findall(r"<[a-z]\w*[^<]*?\stitle=", page.read_text(encoding="utf-8"))
    assert [tag for tag in tags if not tag.startswith("<iframe")] == []


@pytest.mark.parametrize("page", sorted(PAGES[0].parent.glob("*.ts*")), ids=lambda page: page.name)
def test_questions_have_the_colours_of_the_app(page):
    assert re.findall(r"\b(?:window\.)?(?:confirm|alert|prompt)\(", page.read_text(encoding="utf-8")) == []
