# Used by scripts/build_installer.py
import sys
from pathlib import Path

root = Path(SPECPATH).parent
work = Path(workpath).parents[1]
uv = "uv.exe" if sys.platform == "win32" else "uv"
package = root / "assimilator"
# The reading tool runs in its own Python and needs the package as files
source = [(str(path), str(Path("source") / path.parent.relative_to(root))) for path in [*package.rglob("*.py"), *(package / "readers").glob("*versions.txt"), package / "readers" / "downloads.json", package / "readers" / "sample.pdf", package / "server" / "icon.ico"]]

analysis = Analysis(
    [str(root / "installer" / "launcher.py")],
    pathex=[str(root)],
    datas=[(str(package / "server" / "static"), "assimilator/server/static"), (str(work / "licences"), "licences"), *source],
    binaries=[(str(Path(sys.executable).parent / uv), "source/tools")],
    hiddenimports=["assimilator.server.run", "assimilator.server.dialog", "keyring.backends.Windows", "webview.platforms.winforms", "webview.platforms.edgechromium"],
    excludes=["torch", "transformers", "docling", "numpy", "PIL", "pytest", "IPython"],
)
program = EXE(PYZ(analysis.pure), analysis.scripts, exclude_binaries=True, name="IntroSynth", console=False, icon=str(package / "server" / "icon.ico"))
COLLECT(program, analysis.binaries, analysis.datas, name="IntroSynth")
