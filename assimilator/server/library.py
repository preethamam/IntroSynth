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
                changed = self.path(project_id).stat().st_mtime
                project = self._open[project_id] = Project(self.path(project_id))
                project.end_drafts()
                if "changed" not in project.info():  # made by an earlier version
                    project.set_info(changed=str(int(changed)))
            return self._open[project_id]

    def create(self, name, folder):
        """Make an empty project and return its ID. folder: empty for a combined project."""
        base = re.sub(r"[^\w-]+", "-", name.lower()).strip("-")[:60] or "project"
        with self._lock:
            project_id, number = base, 2
            while self.path(project_id).exists():
                project_id, number = f"{base}-{number}", number + 1
            project = self._open[project_id] = Project(self.path(project_id))
        project.set_info(name=name, folder=str(folder))
        project.touch()
        return project_id

    def delete(self, project_id):
        """Delete the project for good. The folder with the PDFs is not touched."""
        with self._lock:
            if project_id in self._open:
                self._open.pop(project_id).close()
            path = self.path(project_id)
            path.unlink()
            for extra in (".log", ".sqlite-journal"):
                path.with_suffix(extra).unlink(missing_ok=True)

    def close(self):
        with self._lock:
            for project in self._open.values():
                project.close()
            self._open.clear()
