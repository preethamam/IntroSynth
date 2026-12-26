"""Build the web pages of the app. Needs Node.js: python scripts/build_web.py

The work happens in a cache folder of the computer, because npm downloads thousands of small files,
which should not end up in the project folder or in a synchronised cloud folder.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "web"
TARGET = ROOT / "assimilator" / "server" / "static"


def cache_folder():
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Caches"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "assimilator" / "web-build"


def mirror(source, target):
    """Make target the same as source, except for the downloaded packages."""
    files = {path.relative_to(source) for path in source.rglob("*") if path.is_file() and "node_modules" not in path.parts}
    for file in files:
        (target / file).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / file, target / file)
    for folder, folders, names in os.walk(target):
        folders[:] = [name for name in folders if name != "node_modules"]
        for name in names:
            old = Path(folder, name)
            if old.relative_to(target) not in files:
                old.unlink()


def main():
    npm = shutil.which("npm")
    if not npm:
        sys.exit("Node.js was not found. Install it from https://nodejs.org and try again.")
    build = cache_folder()
    mirror(SOURCE, build)
    subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=build, check=True)
    subprocess.run([npm, "run", "build"], cwd=build, check=True)
    mirror(build / "dist", TARGET)
    print(f"Built {TARGET}")


if __name__ == "__main__":
    main()
