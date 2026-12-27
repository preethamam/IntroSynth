"""Command line: python -m introsynth app, or extract|references "<folder of PDFs>" --project "<file>.sqlite" """
import argparse
import csv
import signal
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

from .engine import extract_folder
from .readers import MODES, ReaderUnavailable
from .readers.setup import ReaderSetup
from .references.engine import link_project
from .settings import Settings, move_old_folder
from .store import Project


def export(project, folder):
    """Write each introduction to a text file, and the list of papers to papers.csv."""
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "papers.csv", "w", newline="", encoding="utf-8-sig") as file:
        table = csv.writer(file)
        table.writerow(["id", "file", "state", "reader", "words", "pages", "seconds", "to check"])
        for paper in project.papers():
            words = len(paper["introduction"].split())
            notes = " ".join(flag["message"] for flag in paper["flags"])
            table.writerow([paper["id"], paper["file"], paper["state"], paper["reader"], words, paper["pages"], paper["seconds"], notes])
            (folder / f"{paper['id']:03d}.txt").write_text(paper["introduction"], encoding="utf-8")


def install_readers():
    """Install the readers that are missing, as the graphical app does, and show the progress."""
    setup, shown = ReaderSetup(), ""
    setup.start()
    try:
        while (state := setup.state())["active"]:
            text = "; ".join(f"{part['title']}: {part['message']}" for part in state["parts"])
            if text != shown:
                print(text, flush=True)
            shown = text
            time.sleep(1)
    except KeyboardInterrupt:
        setup.stop()
        sys.exit("Stopped. Run the command again to continue.")
    for problem in [state["error"], *(part["error"] for part in state["parts"])]:
        if problem:
            print(problem, flush=True)


def link_references(options):
    with Project(options.project) as project, open(options.project.with_suffix(".log"), "a", encoding="utf-8") as log:
        report = link_project(project, options.folder, online=not options.offline, log=log, progress=lambda message: print(message, flush=True))
    print(f"{report.entries} references in {report.papers} papers are {report.works} different works. {report.found_online} were found online, and {report.to_check} of these need checking.")
    print(f"The introductions cite references in {report.citations} places, and {report.problems} of these need checking.")
    for file in report.no_list:
        print(f"No reference list found: {file}")
    for file in report.no_citations:
        print(f"No citations found in the introduction: {file}")
    if report.not_looked_up:
        print(f"The online lookup stopped: {report.not_looked_up}. Run this again to continue.")


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="python -m introsynth")
    commands = parser.add_subparsers(dest="command", required=True)
    extract = commands.add_parser("extract", help="extract the introductions of a folder of PDFs")
    extract.add_argument("folder", type=Path)
    extract.add_argument("--project", type=Path, required=True, help="project file to create or continue")
    extract.add_argument("--mode", choices=MODES, default="auto")
    extract.add_argument("--gpus", help='one GPU number per worker, such as "0,1" or "0,0", or "none"; default: as many as fit')
    extract.add_argument("--cpu", type=int, metavar="PERCENT", help="share of the processor threads to use, 1 to 100; default: 80")
    extract.add_argument("--again", action="store_true", help="also repeat papers that are already done")
    extract.add_argument("--export", type=Path, help="also write the introductions to this folder")
    references = commands.add_parser("references", help="read the reference lists and link each sentence to the works it cites")
    references.add_argument("folder", type=Path)
    references.add_argument("--project", type=Path, required=True, help="project file made by extract")
    references.add_argument("--offline", action="store_true", help="don't look up reference details online")
    app = commands.add_parser("app", help="open the graphical app")
    app.add_argument("--port", type=int, default=0)
    app.add_argument("--browser", action="store_const", const="browser", dest="show", default="window", help="use the browser instead of the app's own window")
    app.add_argument("--no-window", action="store_const", const="nothing", dest="show", help="only print the address, for tests")
    commands.add_parser("choose-folder")
    options = parser.parse_args()
    if options.command == "app":
        from .server.run import serve
        return serve(options.port, options.show)
    if options.command == "choose-folder":
        from .server.dialog import show
        return show()
    if not options.folder.is_dir():
        parser.error(f"Folder not found: {options.folder}")
    move_old_folder()
    install_readers()
    if options.command == "references":
        if not options.project.is_file():
            parser.error(f"Project not found: {options.project}")
        return link_references(options)
    if options.cpu is not None and not 1 <= options.cpu <= 100:
        parser.error("--cpu must be between 1 and 100")
    settings = Settings.load()
    if options.cpu:
        settings = replace(settings, cpu_percent=options.cpu)
    gpus = None if options.gpus is None else [] if options.gpus == "none" else [int(n) for n in options.gpus.split(",")]

    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: (print("Stopping after the current papers..."), stop.set()))

    def show(result, done, total):
        notes = "; ".join(flag.message for flag in result.flags)
        print(f"[{done}/{total}] {result.state:<6} {result.seconds:6.1f} s  {result.file[:70]}  {notes}", flush=True)

    started = time.monotonic()
    options.project.parent.mkdir(parents=True, exist_ok=True)
    with Project(options.project) as project, open(options.project.with_suffix(".log"), "a", encoding="utf-8") as log:
        try:
            results = extract_folder(options.folder, project, options.mode, settings=settings, gpus=gpus, again=options.again, log=log, on_result=show, stop=stop)
        except ReaderUnavailable as error:
            sys.exit(str(error))
        if options.export:
            export(project, options.export)
    count = {state: sum(result.state == state for result in results) for state in ("ok", "review", "failed")}
    print(f"{len(results)} papers in {time.monotonic() - started:.0f} s: {count['ok']} ok, {count['review']} to review, {count['failed']} failed")


if __name__ == "__main__":
    main()
