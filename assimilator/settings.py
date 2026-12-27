"""Where the reading tools are on this computer. Kept outside the project, so that no private path reaches Git."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, fields
from pathlib import Path

import psutil

FROZEN = getattr(sys, "frozen", False)  # True in the installed app, which has no Python of its own to run scripts
SOURCE = Path(sys._MEIPASS, "source") if FROZEN else Path(__file__).resolve().parents[1]  # the folder that holds this package as files


def settings_file():
    if custom := os.environ.get("ASSIMILATOR_SETTINGS"):
        return Path(custom)
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "assimilator" / "settings.json"


def reader_folder():
    """Where the app puts the reading tool. It is large and can be downloaded again, so it stays out of the synchronised settings folder."""
    if sys.platform == "win32" and not os.environ.get("ASSIMILATOR_SETTINGS"):
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "assimilator" / "reader"
    return settings_file().parent / "reader"


def reader_python():
    return reader_folder() / "env" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def reader_ready():
    """This file exists if the reading tool is complete."""
    return reader_folder() / "ready.txt"


@dataclass(frozen=True)
class Settings:
    docling_python: str = ""  # Python that has Docling installed; empty: the reading tool of the app, or else this Python
    paddle_python: str = ""  # Python that has PaddleOCR installed
    llama_server_gpu: str = ""  # llama.cpp server programs
    llama_server_cpu: str = ""
    paddle_model: str = ""  # PaddleOCR-VL GGUF files
    paddle_mmproj: str = ""
    cpu_percent: int = 80  # share of the processor threads to use
    gpus: str = ""  # GPU numbers to use, such as "0,1", or "none"; empty: all with enough free memory
    contact_email: str = ""  # optional, sent only to Crossref, which then answers faster

    @classmethod
    def load(cls):
        path = settings_file()
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        known = {field.name for field in fields(cls)}
        return cls(**{key: value for key, value in saved.items() if key in known and value})

    def __post_init__(self):
        if not self.docling_python:
            own = FROZEN or reader_ready().is_file()
            object.__setattr__(self, "docling_python", str(reader_python()) if own else sys.executable)

    @classmethod
    def save(cls, **changes):
        """Change some settings and keep the others."""
        path = settings_file()
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**saved, **changes}, indent=2, ensure_ascii=False), encoding="utf-8")

    def has_docling(self):
        if self.docling_python == str(reader_python()):
            return reader_ready().is_file()
        if self.docling_python == sys.executable:
            return importlib.util.find_spec("docling") is not None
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
        needed = (self.paddle_python, self.paddle_model, self.paddle_mmproj, self.server(gpu))
        return all(path and Path(path).is_file() for path in needed)


WORKER_MB = 6000  # GPU memory for one worker; PaddleOCR-VL uses about 5,400 MB


def free_memory_mb():
    return psutil.virtual_memory().available // 2**20


def all_gpus():
    """Every NVIDIA GPU: [{"number": 0, "name": "RTX A4500"}]."""
    return [{"number": int(number), "name": name.strip()} for number, name in _ask_nvidia("name")]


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
