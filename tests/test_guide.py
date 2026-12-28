"""The guide must not point to pictures, videos or topics that don't exist."""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
GUIDE = (WEB / "src" / "guide.ts").read_text(encoding="utf-8")


def test_pictures_and_video_are_there():
    files = [f"{name}.webp" for name in re.findall(r'picture: "([\w-]+)"', GUIDE)] + ["tour.mp4", "tour.vtt", "tour.webp"]
    assert len(files) > 5
    assert [name for name in files if not (WEB / "public" / "guide" / name).is_file()] == []


def test_links_lead_to_topics():
    topics = re.findall(r'^    id: "([\w-]+)"', GUIDE, re.M)
    assert len(topics) == len(set(topics))
    links = [link for page in (WEB / "src").glob("*.tsx") for link in re.findall(r"#/help/([\w-]+)", page.read_text(encoding="utf-8"))]
    assert links and set(links) <= set(topics)


def test_bold_words_are_closed():
    assert [line for line in re.findall(r'"((?:[^"\\]|\\.)*)"', GUIDE) if line.count("**") % 2] == []
