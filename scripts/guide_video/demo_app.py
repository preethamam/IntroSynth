"""Starts the app for the guide's video, with settings, projects and a password store of its own: python demo_app.py <folder> <settings.json with the places of the readers>"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import os  # noqa: E402

home = Path(sys.argv[1])
home.mkdir(parents=True, exist_ok=True)
os.environ["INTROSYNTH_SETTINGS"] = str(home / "settings.json")
(home / "settings.json").write_text(Path(sys.argv[2]).read_text(encoding="utf-8"), encoding="utf-8")
(home / "view.json").write_text(json.dumps({"theme": "light"}), encoding="utf-8")

import webview  # noqa: E402

from assimilator.drafting import openrouter  # noqa: E402
from assimilator.server.run import serve  # noqa: E402
from assimilator.settings import Settings  # noqa: E402

Settings.has_docling = lambda self: True  # the readers are there, but not in the folder of this copy
Settings.has_paddle = lambda self, gpu: True
openrouter._store = lambda: SimpleNamespace(get_password=lambda *_: None)  # never the real key
webview.settings["REMOTE_DEBUGGING_PORT"] = 9334
serve()
