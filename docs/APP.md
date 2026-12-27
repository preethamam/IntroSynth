# IntroSynth: cited introductions from your research papers

The app runs on your own computer and opens in your browser. Your papers stay where they are.

## Start it

### With the installer (Windows)

1. Run the setup file. It needs no administrator rights. Windows may warn about an unknown publisher, because the file is not signed: choose **More info**, then **Run anyway**.
2. Start **IntroSynth** from the Start menu. It opens in your browser.
3. Wait until the app is ready. On the first start it installs its two reading tools, PaddleOCR-VL and Docling, by itself. This takes about 15 minutes, or longer with a slow internet connection, and needs 17 GB of free disk space. You can already make a project meanwhile.

If the installation is interrupted, it continues the next time you start the app. If papers can't be read later, press **Repair** on the Settings page.

To close the app, press **Quit** at the top. Closing only the browser tab leaves it running, and starting it again opens the same app.

Uninstalling removes the app and the reading tools. Your projects stay.

There is no finished setup file for download yet. To build one, you need Python 3.11 or newer, [Node.js](https://nodejs.org) and [Inno Setup 6](https://jrsoftware.org/isdl.php):

```
python scripts/build_web.py
python scripts/build_installer.py
```

### From the code

You need Python 3.11 or newer and [Node.js](https://nodejs.org).

```
pip install -e .
python scripts/build_web.py
python -m assimilator app
```

Run the first two commands only once, or after an update of the code. To close the app, press **Quit** at the top, or Ctrl+C in the terminal.

## Use it

1. **Make a project.** Choose a folder of PDFs on one topic. Files in subfolders are not used.
2. **Start.** The app reads the introductions, links the citations and looks up the reference details. You can review finished papers meanwhile. **Stop** keeps everything that is finished.
3. **Review.** The PDF is on the left and the introduction on the right.
   - **Looks right** accepts the paper and opens the next one.
   - **Previous** and **Next** also show the papers that you have just settled, so you can correct a mistake. **Undo “Looks right”** takes your approval back.
   - **Edit** lets you correct the text. **Undo my edits** goes back to the extracted text.
   - **Leave out** keeps the paper out of the drafts.
   - Click a citation to see the works that it cites. **Change** lets you pick others.
   - If a citation is unclear, the app first looks for evidence itself: the links in the PDF, the names, and the abstracts online. What it settled is listed under **References cited**, with the reason.
   - An amber citation could still not be linked with certainty. Click it, or **Show** above the PDF, tick the right references and press **Save choice**. If the list has no fitting reference, press **None of these**.
   - **References cited** lists every reference of the introduction. Click a citation there to see it in the text.
   - **Removed from the text** lists what the app took out, such as captions and page headers.
4. **Update.** After adding papers to the folder, press **Update** to read only the new ones. Papers that you have reviewed or edited are never read again.

When you start the app again, it opens where you left off: the same page, tab, search and place in the text. Changes to an introduction that you have not saved yet are kept too.

## Lists of papers

| List | Meaning |
|---|---|
| To review | The app has a doubt about the text or a citation, which is shown under the title |
| Ready | No doubts, or accepted by you |
| Failed | No introduction was found. You can paste it in with **Edit** |
| Left out | Not used for drafts |

## Settings

- **Email for Crossref** (optional): Crossref answers faster if it has a contact address. The address goes only to Crossref.
- **Processor use:** 80% unless you change it.
- **Graphics cards:** all cards with enough free memory are used unless you untick them.

## Where things are kept

Projects and settings are in `%APPDATA%\IntroSynth` on Windows, `~/Library/Application Support/IntroSynth` on macOS and `~/.config/IntroSynth` on Linux. Each project is one file, and the folder of PDFs is never changed. The reading tools and their models are in `%LOCALAPPDATA%\IntroSynth\reader` on Windows.

Only your own computer can reach the app, and only through the address that it opens.
