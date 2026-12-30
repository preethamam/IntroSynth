"""Where the reading tools are on this computer. Kept outside the project, so that no private path reaches Git."""
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass, fields
from pathlib import Path

import psutil

FROZEN = getattr(sys, "frozen", False)  # True in the installed app, which has no Python of its own to run scripts
SOURCE = Path(sys._MEIPASS, "source") if FROZEN else Path(__file__).resolve().parents[1]  # the folder that holds this package as files


APP = "IntroSynth"
OLD_APP = "assimilator"  # the name of the settings folder in early versions
READER_PATHS = ("docling_python", "paddle_python", "llama_server_gpu", "llama_server_cpu", "paddle_model", "paddle_mmproj")
CAN_INSTALL_PADDLE = sys.platform == "win32" and platform.machine().lower() in ("amd64", "x86_64")  # elsewhere it has to be set up by hand
RECIPES = {"docling": ("docling-versions.txt",), "paddle": ("paddle-versions.txt", "downloads.json")}


def _base_folder():
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming"))
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))


def settings_file():
    if custom := os.environ.get("INTROSYNTH_SETTINGS"):
        return Path(custom)
    return _base_folder() / APP / "settings.json"


def old_folder():
    """The settings folder of an early version that has not been moved yet, or None."""
    old = _base_folder() / OLD_APP
    if os.environ.get("INTROSYNTH_SETTINGS") or not (old / "projects").is_dir() or (settings_file().parent / "projects").exists():
        return None
    return old


def move_old_folder():
    """Take over the projects and settings of an early version. The readers now come with the app, so their old places are dropped."""
    old, new = old_folder(), settings_file().parent
    if old is None:
        return
    if new.is_dir():
        for path in old.iterdir():
            if not (new / path.name).exists():
                path.rename(new / path.name)
    else:
        old.rename(new)
    try:
        saved = json.loads(settings_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    settings_file().with_name("settings of the old version.json").write_text(json.dumps(saved, indent=2, ensure_ascii=False), encoding="utf-8")
    kept = {key: value for key, value in saved.items() if key not in READER_PATHS}
    settings_file().write_text(json.dumps(kept, indent=2, ensure_ascii=False), encoding="utf-8")


def reader_folder():
    """Where the app installs the readers. They are large and can be downloaded again, so they stay out of the synchronised settings folder."""
    if sys.platform == "win32" and not os.environ.get("INTROSYNTH_SETTINGS"):
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / APP / "reader"
    return settings_file().parent / "reader"


def reader_python(name="docling"):
    return reader_folder() / f"{name}-env" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def model_folders():
    """Keep the downloaded models with the readers too."""
    models = reader_folder() / "models"
    return {"HF_HOME": str(models / "huggingface"), "PADDLE_PDX_CACHE_HOME": str(models / "paddlex"), "HF_HUB_DISABLE_TELEMETRY": "1", "HF_HUB_DISABLE_SYMLINKS_WARNING": "1"}


def recipe(name):
    """Changes with the versions that this app needs, so that an update of the app also updates the readers."""
    text = "".join((SOURCE / "assimilator" / "readers" / file).read_text(encoding="utf-8") for file in RECIPES[name])
    return hashlib.sha256(text.encode()).hexdigest()


def _ready_file(name):
    return reader_folder() / f"{name}.ready.json"


def ready(name):
    """What is known about a complete reader of the app, or None."""
    try:
        details = json.loads(_ready_file(name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return details if details.get("recipe") == recipe(name) and reader_python(name).is_file() else None


def mark_ready(name, version, **details):
    _ready_file(name).write_text(json.dumps({"recipe": version, **details}), encoding="utf-8")


def unmark_ready(name):
    _ready_file(name).unlink(missing_ok=True)


@dataclass(frozen=True)
class Settings:
    # Only for readers that were set up by hand, for example on macOS. Empty: the readers of the app
    docling_python: str = ""  # Python that has Docling installed
    paddle_python: str = ""  # Python that has PaddleOCR installed
    llama_server_gpu: str = ""  # llama.cpp server programs
    llama_server_cpu: str = ""
    paddle_model: str = ""  # PaddleOCR-VL GGUF files
    paddle_mmproj: str = ""
    cpu_percent: int = 80  # share of the processor threads to use
    gpus: str = ""  # GPU numbers to use, such as "0,1", or "none"; empty: all with enough free memory
    draft_limit: float = 5.0  # dollars that a run of drafts may cost at most
    change_limit: float = 2.0  # dollars that all follow-up changes of one draft may cost together
    local_folder: str = ""  # where the models for drafts are kept; empty: with the readers of the app
    citations: str = "auto"  # works behind one claim in new drafts, if the project has no choice of its own, see drafting/strongest.py
    updates: str = "ask"  # for new versions of the app: "ask", "auto" or "off", see updates.py
    contact_email: str = ""  # optional, sent only to Crossref, which then answers faster

    @classmethod
    def load(cls):
        path = settings_file()
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        known = {field.name for field in fields(cls)}
        return cls(**{key: value for key, value in saved.items() if key in known and value})

    def __post_init__(self):
        folder = reader_folder()
        own = {"docling_python": reader_python("docling"), "paddle_python": reader_python("paddle"), "llama_server_gpu": folder / "llama" / "llama-server.exe",
               "paddle_model": folder / "models" / "model.gguf", "paddle_mmproj": folder / "models" / "mmproj.gguf"}
        for name, path in own.items():
            if not getattr(self, name):
                object.__setattr__(self, name, str(path))

    @classmethod
    def save(cls, **changes):
        """Change some settings and keep the others."""
        path = settings_file()
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**saved, **changes}, indent=2, ensure_ascii=False), encoding="utf-8")

    def has_docling(self):
        if self.docling_python == str(reader_python("docling")):
            return ready("docling") is not None
        return Path(self.docling_python).is_file()

    def usable_gpus(self):
        """The GPUs with enough free memory that the user allows, one entry per worker."""
        if self.gpus == "none":
            return []
        allowed = {int(number) for number in self.gpus.split(",") if number.strip().isdigit()}
        return [gpu for gpu in free_gpus() if not allowed or gpu in allowed]

    def threads(self):
        """How many processor threads the program may use."""
        return max(1, (os.cpu_count() or 4) * min(100, self.cpu_percent) // 100)

    def server(self, gpu):
        return self.llama_server_gpu if gpu else (self.llama_server_cpu or self.llama_server_gpu)

    def has_paddle(self, gpu):
        if self.paddle_python == str(reader_python("paddle")):
            details = ready("paddle")
            if details is None or gpu and not details.get("gpu"):  # it did not work on the graphics card
                return False
        needed = (self.paddle_python, self.paddle_model, self.paddle_mmproj, self.server(gpu))
        return all(path and Path(path).is_file() for path in needed)

    def environment(self, python):
        """What the readers of the app need to find their models."""
        return model_folders() if Path(python).is_relative_to(reader_folder()) else {}


WORKER_MB = 6000  # GPU memory for one worker; PaddleOCR-VL uses about 5,400 MB


def free_memory_mb():
    return psutil.virtual_memory().available // 2**20


def all_gpus():
    """Every NVIDIA GPU: [{"number": 0, "name": "RTX A4500"}]."""
    return [{"number": int(number), "name": name.strip()} for number, name in _ask_nvidia("name")]


def busy_gpus():
    """How much every NVIDIA GPU has to do now: [{"number", "load" in percent, "used" and "memory" in MB}]."""
    rows = [(number, [value.strip() for value in values.split(",")]) for number, values in _ask_nvidia("utilization.gpu,memory.used,memory.total")]
    return [{"number": int(number), **dict(zip(("load", "used", "memory"), map(int, values)))} for number, values in rows if len(values) == 3 and all(value.isdigit() for value in values)]


def free_gpus():
    """One entry per worker that fits: the number of an NVIDIA GPU. A GPU with room for two workers is listed twice."""
    free = {int(number): int(memory) for number, memory in _ask_nvidia("memory.free") if memory.strip().isdigit()}
    return [gpu for workers in (1, 2) for gpu, memory in free.items() if memory >= workers * WORKER_MB]


def _ask_nvidia(field):
    """[(GPU number, value)], or nothing without an NVIDIA GPU."""
    program = shutil.which("nvidia-smi")
    if not program:
        return []
    hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    query = [program, f"--query-gpu=index,{field}", "--format=csv,noheader,nounits"]
    try:
        output = subprocess.run(query, capture_output=True, text=True, timeout=20, check=True, **hidden).stdout
    except (subprocess.SubprocessError, OSError):
        return []
    return [line.split(",", 1) for line in output.splitlines() if "," in line]
