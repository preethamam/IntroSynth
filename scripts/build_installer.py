"""Build the installed version of the app: python scripts/build_installer.py

Makes the program with PyInstaller and, on Windows, the setup file with Inno Setup 6 (https://jrsoftware.org).
Works in a cache folder with an environment of its own, so that only what the app needs gets in.
"""
import os
import shutil
import subprocess
import sys
import tomllib
import venv
from pathlib import Path

from build_web import ROOT, TARGET, cache_folder

BASE = cache_folder().parent
ENVIRONMENT = BASE / "installer-env"
WORK = BASE / "installer-build"
SCRIPTS = ENVIRONMENT / ("Scripts" if sys.platform == "win32" else "bin")
PYTHON = SCRIPTS / ("python.exe" if sys.platform == "win32" else "python")
TOOLS = ["pyinstaller>=6.22", "pillow>=11", "uv>=0.14"]
LICENCES = """
import importlib.metadata as metadata, sys
from pathlib import Path
for package in metadata.distributions():
    for file in package.files or []:
        if any(word in file.name.lower() for word in ("licen", "copying", "notice")) and file.suffix not in (".py", ".pyc"):
            target = Path(sys.argv[1]) / package.metadata["Name"] / file.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(Path(package.locate_file(file)).read_bytes())
"""
ICON = """
import sys
from PIL import Image, ImageDraw
scale = 16
image = Image.new("RGBA", (32 * scale, 32 * scale))
draw = ImageDraw.Draw(image)
place = lambda *numbers: [number * scale for number in numbers]
draw.rounded_rectangle(place(0, 0, 32, 32), 7 * scale, "#1f5f8b")
draw.polygon(place(9, 8, 18, 8, 23, 13, 23, 24, 9, 24), "#ffffff")
for right, y in ((20, 15), (20, 18), (17, 21)):
    draw.line(place(12, y, right, y), "#1f5f8b", round(1.6 * scale))
image.save(sys.argv[1], sizes=[(size, size) for size in (16, 24, 32, 48, 64, 128, 256)])
"""


def run(*command, **options):
    subprocess.run([str(part) for part in command], check=True, **options)


def library_path():
    """Conda keeps Python's library files in Library/bin. Without this, PyInstaller may take other versions from other programs."""
    base = subprocess.run([str(PYTHON), "-c", "import sys; print(sys.base_prefix)"], check=True, capture_output=True, text=True).stdout.strip()
    return os.pathsep.join([str(Path(base) / "Library" / "bin"), base, os.environ.get("PATH", "")])


def check(program):
    """Start the finished program without the other programs of this computer on the path, so that it can't borrow their files."""
    windows = os.environ.get("SystemRoot", "")
    path = os.pathsep.join([str(Path(windows) / "System32"), windows]) if sys.platform == "win32" else "/usr/bin:/bin"
    name = "IntroSynth.exe" if sys.platform == "win32" else "IntroSynth"
    environment = {**os.environ, "PATH": path, "ASSIMILATOR_SETTINGS": str(WORK / "check" / "settings.json")}
    if subprocess.run([str(program / name), "--check"], env=environment, timeout=120).returncode:
        log = WORK / "check" / "app.log"
        sys.exit("The finished program does not work:\n" + (log.read_text(encoding="utf-8") if log.is_file() else ""))


def inno_setup():
    places = [os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs")]
    found = [Path(place) / "Inno Setup 6" / "ISCC.exe" for place in places if place]
    return shutil.which("iscc") or next((str(path) for path in found if path.is_file()), None)


def main():
    if not (TARGET / "index.html").is_file():
        sys.exit("The web pages are not built yet. Run python scripts/build_web.py first.")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    if not PYTHON.is_file():
        venv.create(ENVIRONMENT, with_pip=True)
    run(PYTHON, "-m", "pip", "install", "-q", "--disable-pip-version-check", *TOOLS, *project["dependencies"])
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    run(PYTHON, "-c", ICON, WORK / "icon.ico")
    run(PYTHON, "-c", LICENCES, WORK / "licences")
    run(PYTHON, "-m", "PyInstaller", ROOT / "installer" / "assimilator.spec", "--noconfirm", "--log-level", "WARN", "--workpath", WORK / "work", "--distpath", WORK / "dist", env={**os.environ, "PATH": library_path()})
    program = WORK / "dist" / "IntroSynth"
    size = sum(path.stat().st_size for path in program.rglob("*") if path.is_file())
    print(f"Built {program} ({size / 1e6:.0f} MB)")
    check(program)
    if sys.platform != "win32":
        return
    compiler = inno_setup()
    if not compiler:
        sys.exit("Inno Setup 6 was not found, so there is no setup file. Install it from https://jrsoftware.org/isdl.php")
    run(compiler, "/Q", f"/DVersion={project['version']}", f"/DSource={program}", f"/DOutput={WORK}", ROOT / "installer" / "windows.iss")
    setup = next(WORK.glob("*-setup.exe"))
    print(f"Built {setup} ({setup.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
