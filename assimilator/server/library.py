"""The user's projects. Each one is a file in the app's own folder, and the PDFs stay where they are."""
import re
import threading
from pathlib import Path

from ..settings import settings_file
from ..store import Project


def projects_folder():
    return settings_file().parent / "projects"


class Library:
    def __init__(self, folder=None):
        self.folder = Path(folder or projects_folder())
        self.folder.mkdir(parents=True, exist_ok=True)
        self._open = {}
        self._lock = threading.Lock()

    def ids(self):
        return sorted(path.stem for path in self.folder.glob("*.sqlite"))

    def path(self, project_id):
        return self.folder / f"{project_id}.sqlite"

    def get(self, project_id):
        """The open project, or None. Only names of existing files are accepted, so no other path can be reached."""
        with self._lock:
            if project_id not in self._open:
                if project_id not in self.ids():
                    return None
                self._open[project_id] = Project(self.path(project_id))
            return self._open[project_id]

    def create(self, name, folder):
        """Make an empty project and return its ID."""
        base = re.sub(r"[^\w-]+", "-", name.lower()).strip("-")[:60] or "project"
        with self._lock:
            project_id, number = base, 2
            while self.path(project_id).exists():
                project_id, number = f"{base}-{number}", number + 1
            project = self._open[project_id] = Project(self.path(project_id))
        project.set_info(name=name, folder=str(folder))
        return project_id

    def close(self):
        with self._lock:
            for project in self._open.values():
                project.close()
            self._open.clear()
