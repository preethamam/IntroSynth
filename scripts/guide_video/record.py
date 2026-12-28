"""Records the guide's video from the running demo app (demo_app.py), and edits it.

python record.py voice|tour <work folder>, then python record.py edit <work folder> web/public/guide/tour.mp4. "How to make the video" in docs/APP.md lists the steps and the tools.
"""
import base64
import json
import subprocess
import sys
import time
from bisect import bisect_right
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from tour import SAY, tour  # noqa: E402

WORK = Path(sys.argv[2])
RATE = 30  # pictures per second
CUT = 0.7  # seconds of a soft cut
PAUSE = 1.0  # seconds after each line
CARDS = {"welcome": ("IntroSynth", "Cited introductions from your research papers"), "end": ("End of IntroSynth Tutorials", "Good luck with your paper! For more help, press F1 in the app.")}


# A pointer and a frame around what is meant, on top of the page. They let everything through, and come above open dialogs again with each move.
POINTER = """() => {
  if (window.tour) return;
  const layer = document.createElement('div');
  layer.popover = 'manual';
  layer.setAttribute('aria-hidden', 'true');
  layer.style.cssText = 'position:fixed;inset:0;width:100vw;height:100vh;margin:0;padding:0;border:0;background:none;overflow:hidden;pointer-events:none';
  layer.innerHTML = `<div style="position:absolute;border:4px solid #e8590c;border-radius:10px;box-shadow:0 0 0 5px rgb(232 89 12 / .22);opacity:0;transition:opacity .35s"></div>
    <div style="position:absolute;width:20px;height:20px;margin:-10px;border-radius:50%;border:5px solid #e8590c;opacity:0"></div>
    <svg width="40" height="52" viewBox="0 0 160 208" style="position:absolute;filter:drop-shadow(0 2px 3px rgb(0 0 0 / .4))"><path d="M10 8v154l38-34 27 62 29-12-26-60h54z" fill="#111" stroke="#fff" stroke-width="11" stroke-linejoin="round"/></svg>`;
  document.documentElement.append(layer);
  const [box, ring, arrow] = layer.children;
  let at = [innerWidth / 2, innerHeight / 2];
  const put = () => { arrow.style.left = at[0] - 3 + 'px'; arrow.style.top = at[1] - 2 + 'px'; };
  const raise = () => { if (layer.matches(':popover-open')) layer.hidePopover(); layer.showPopover(); };
  window.tour = {
    show: (on) => { layer.style.visibility = on ? '' : 'hidden'; },
    mark: (x, y, width, height) => {
      raise();
      if (!width) { box.style.opacity = 0; return; }
      const left = Math.max(2, x - 8), top = Math.max(2, y - 8);
      Object.assign(box.style, { left: left + 'px', top: top + 'px', width: Math.min(innerWidth - 2, x + width + 8) - left + 'px', height: Math.min(innerHeight - 2, y + height + 8) - top + 'px', boxSizing: 'border-box', opacity: 1 });
    },
    go: (x, y, time) => {
      const from = at;
      at = [x, y];
      put();
      arrow.animate([{ transform: `translate(${from[0] - x}px, ${from[1] - y}px)` }, { transform: 'none' }], { duration: time, easing: 'ease-in-out' });
    },
    press: () => {
      ring.style.left = at[0] + 'px';
      ring.style.top = at[1] + 'px';
      ring.animate([{ opacity: 1, transform: 'scale(.6)' }, { opacity: 0, transform: 'scale(4)' }], { duration: 700, easing: 'ease-out' });
    },
  };
  put();
  raise();
}"""


def voice():
    """Kokoro is a free speech model under the Apache 2.0 licence."""
    import soundfile
    from kokoro_onnx import Kokoro

    speaker, lengths = Kokoro(str(WORK / "kokoro.onnx"), str(WORK / "voices.bin")), {}
    (WORK / "voice").mkdir(exist_ok=True)
    for name, line in SAY.items():
        sound, rate = speaker.create(line, voice="af_heart", speed=0.97, lang="en-us")
        soundfile.write(WORK / "voice" / f"{name}.wav", sound, rate)
        lengths[name] = len(sound) / rate
    (WORK / "voice.json").write_text(json.dumps(lengths))
    print(f"{sum(lengths.values()):.0f} seconds of speech")


class Recorder:
    def __init__(self, page):
        self.page, self.frames, self.lines, self.skips, self.pictures = page, [], [], [], []
        self.lengths = json.loads((WORK / "voice.json").read_text())
        self._at, self._fast = (0, 0), False
        (WORK / "frames").mkdir(exist_ok=True)
        self._session = page.context.new_cdp_session(page)
        self._session.on("Page.screencastFrame", self._frame)

    def begin(self):
        # The app keeps its own size and fills its window: with an artificial one, the PDF viewer does not fill its panel
        self.size = self.page.evaluate("[innerWidth, innerHeight]")
        self._at = (self.size[0] / 2, self.size[1] / 2)
        self.page.evaluate(POINTER)
        self._session.send("Page.startScreencast", {"format": "jpeg", "quality": 92})
        self.page.wait_for_timeout(700)

    def end(self):
        self._session.send("Page.stopScreencast")
        self.page.evaluate("tour.show(false)")
        (WORK / "tour.json").write_text(json.dumps({"size": self.size, "frames": self.frames, "lines": self.lines, "skips": self.skips, "pictures": self.pictures, "end": time.time()}))

    def _frame(self, event):
        name = f"{len(self.frames):05}.jpg"
        (WORK / "frames" / name).write_bytes(base64.b64decode(event["data"]))
        self.frames.append((event["metadata"].get("timestamp") or time.time(), name))  # when it was drawn, not when it arrived
        self._session.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})

    @contextmanager
    def say(self, name):
        begun, skipped = time.time(), len(self.skips)
        self.lines.append((begun, name))
        print(name, flush=True)
        yield
        saved = sum(end - start - kept for start, end, kept in self.skips[skipped:])
        self.wait(max(0.0, self.lengths[name] + PAUSE - (time.time() - begun - saved)))

    @contextmanager
    def fast(self, kept):
        """Of what happens inside, the video shows only so many seconds: the beginning, the middle and the end, at normal speed."""
        begun, self._fast = time.time(), True
        yield
        self._fast = False
        if time.time() - begun > kept:
            self.skips.append((begun, time.time(), kept))

    def picture(self, name, target=None):
        """Keep what is on the screen now, or only a part of it, as a picture for the guide."""
        begun = time.time()
        self.page.evaluate("tour.show(false)")
        self.wait(0.6)
        box = target.bounding_box() if target else {"x": 0, "y": 0, "width": self.size[0], "height": self.size[1]}
        self.pictures.append((time.time(), name, [max(0, box["x"] - 1), max(0, box["y"] - 1), min(self.size[0], box["x"] + box["width"] + 1), min(self.size[1], box["y"] + box["height"] + 1)]))
        self.page.evaluate("tour.show(true)")
        self.wait(0.3)
        if not self._fast:
            self.skips.append((begun, time.time(), 0))  # the video leaves this out

    def wait(self, seconds):
        self.page.wait_for_timeout(seconds * 1000)

    def finished(self):
        """Wait until the draft that is open has been written."""
        self.page.wait_for_function("() => [...document.querySelectorAll('.intro .tools .push')].some((button) => button.textContent === 'Delete')", timeout=580_000)

    def _go(self, x, y, drag=False):
        """The pointer goes there slowly. The mouse itself follows at the end, so that no tooltips open on the way."""
        (a, b), self._at = self._at, (x, y)
        seconds = min(1.7, max(0.8, ((x - a) ** 2 + (y - b) ** 2) ** 0.5 / 650))
        self.page.evaluate("([x, y, time]) => tour.go(x, y, time)", [x, y, seconds * 1000])
        if drag:
            for step in range(1, 21):
                self.page.mouse.move(a + (x - a) * step / 20, b + (y - b) * step / 20)
                self.wait(seconds / 20)
        else:
            self.wait(seconds)
            self.page.mouse.move(x, y)

    def _mark(self, box=None):
        self.page.evaluate("(box) => tour.mark(...box)", [box["x"], box["y"], box["width"], box["height"]] if box else [0, 0, 0, 0])

    def move(self, target):
        """Point at something and put a frame around it."""
        target.wait_for(state="visible", timeout=30_000)
        box = target.bounding_box()
        self._mark(box)
        self.wait(0.3)
        self._go(box["x"] + min(box["width"] * 0.6, 260), box["y"] + min(box["height"] * 0.6, 60))

    def click(self, target):
        target.scroll_into_view_if_needed()
        self.move(target)
        self.wait(0.7)
        self.page.evaluate("tour.press()")
        self._mark()  # before the click, because the page may move after it
        self.wait(0.35)
        self.page.mouse.click(*self._at)
        self.wait(1.2)

    def scroll(self, target):
        target.wait_for(state="visible", timeout=30_000)
        self._mark()
        target.evaluate("(one) => one.scrollIntoView({ block: 'center', behavior: 'smooth' })")
        self.wait(1.3)

    def select(self, target):
        """Select a sentence with the mouse."""
        self.scroll(target)
        first, last = target.evaluate("(one) => { const lines = [...one.getClientRects()].filter((line) => line.width > 4), a = lines[0], b = lines[lines.length - 1]; return [[a.left + 2, a.top + a.height / 2], [b.right - 3, b.top + b.height / 2]]; }")
        self._go(*first)
        self.page.mouse.down()
        self._go(*last, drag=True)
        self.page.mouse.up()
        self.wait(1)

    def write(self, text, seconds):
        self.page.keyboard.press("Control+A")
        pieces = max(1, int(seconds / 0.08))
        for at in range(pieces):
            self.page.keyboard.insert_text(text[len(text) * at // pieces:len(text) * (at + 1) // pieces])
            self.wait(0.05)


def record():
    from playwright.sync_api import sync_playwright

    for old in (WORK / "frames").glob("*.jpg"):
        old.unlink()
    with sync_playwright() as pw:
        page = pw.chromium.connect_over_cdp("http://127.0.0.1:9334").contexts[0].pages[0]
        page.route("**/api/places", lambda route: route.fulfill(json=[{"name": "Papers", "path": "D:\\Papers"}, {"name": "D:\\", "path": "D:\\"}]))
        page.route("**/api/local-models", lambda route: route.fulfill(json={**(found := route.fetch().json()), "folder": "D:\\Models"}))
        on = Recorder(page)
        on.begin()
        try:
            tour(on, "Bridge cracks")
        except Exception:
            page.screenshot(path=WORK / "problem.png")
            raise
        finally:
            on.end()


def _card(size, title, text):
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", size, "#1f5f8b")
    draw = ImageDraw.Draw(image)
    draw.text((size[0] / 2, size[1] * 0.45), title, font=ImageFont.truetype("seguisb.ttf", 78), fill="white", anchor="mm")
    draw.text((size[0] / 2, size[1] * 0.56), text, font=ImageFont.truetype("segoeui.ttf", 34), fill="#e3eef6", anchor="mm")
    return image


def _with_button(image):
    """The picture in the README, which leads to the video."""
    from PIL import Image, ImageDraw

    x, y = image.width // 2, image.height // 2
    over = Image.new("RGBA", image.size, (0, 0, 0, 60))
    draw = ImageDraw.Draw(over)
    draw.ellipse((x - 110, y - 110, x + 110, y + 110), fill=(31, 95, 139, 240), outline="white", width=8)
    draw.polygon([(x - 34, y - 58), (x - 34, y + 58), (x + 66, y)], fill="white")
    return Image.alpha_composite(image.convert("RGBA"), over).convert("RGB")


def _captions(lines, lengths):
    """[(start, end, text)], a sentence or a part of one at a time."""
    found = []
    for start, name in lines:
        parts, words = [], []
        for word in SAY[name].split():
            words.append(word)
            if word[-1] in ".!?" and len(" ".join(words)) > 25 or word[-1] in ",:" and len(" ".join(words)) > 45 or len(" ".join(words)) > 80:
                parts.append(" ".join(words))
                words = []
        parts += [" ".join(words)] if words else []
        letters, at = sum(map(len, parts)), start
        for part in parts:
            end = at + lengths[name] * len(part) / letters
            found.append((at, end, part))
            at = end
    return found


def edit(target):
    import imageio_ffmpeg
    from PIL import Image

    told, lengths = json.loads((WORK / "tour.json").read_text()), json.loads((WORK / "voice.json").read_text())
    size = [side // 2 * 2 for side in told["size"]]  # the format needs even numbers
    opening, closing = (lengths[name] + 1.2 for name in ("welcome", "end"))
    zero = told["lines"][0][0]
    points = [(zero, opening)]  # (time of the recording, time of the video)
    for start, end, kept in sorted(told["skips"]):
        points += [(start, points[-1][1] + start - points[-1][0]), (end, points[-1][1] + start - points[-1][0] + kept)]
    points.append((told["end"], points[-1][1] + told["end"] - points[-1][0]))

    def shown(moment):
        for (a, x), (b, y) in zip(points, points[1:]):
            if moment <= b:
                return x + (moment - a) * (y - x) / ((b - a) or 1)
        return points[-1][1]

    def recorded(moment):
        """[(time of the recording, how strongly it is seen)]: two during a soft cut."""
        for (a, x), (b, y) in zip(points, points[1:]):
            if moment <= y and y - x >= b - a - 0.001:
                return [(a + moment - x, 1)]
            if moment <= y and y > x:
                count = 3 if y - x >= 5 else 2
                length = (y - x) / count
                begins = [a + (b - a - length) * number / (count - 1) for number in range(count)]
                number = min(count - 1, int((moment - x) / length))
                since = moment - x - number * length
                seen = min(1, since / CUT) if number else 1
                return [(begins[number] + since, seen), *([(begins[number - 1] + length + since, 1 - seen)] if seen < 1 else [])]
        return [(points[-1][0], 1)]

    lines = [(0.6, "welcome"), *((shown(at), name) for at, name in told["lines"]), (points[-1][1] + 0.4, "end")]
    total = points[-1][1] + closing
    clock = lambda at: f"{int(at // 60):02}:{at % 60:06.3f}"  # noqa: E731
    text = "WEBVTT\n\n" + "\n\n".join(f"{clock(start)} --> {clock(end)}\n{part}" for start, end, part in _captions(lines, lengths)) + "\n"
    target.with_suffix(".vtt").write_text(text, encoding="utf-8", newline="\n")

    ffmpeg, sounds, mix = imageio_ffmpeg.get_ffmpeg_exe(), [], []
    for number, (at, name) in enumerate(lines, 1):
        sounds += ["-i", str(WORK / "voice" / f"{name}.wav")]
        mix.append(f"[{number}:a]adelay={int(at * 1000)}:all=1[s{number}]")
    mix.append("".join(f"[s{number}]" for number in range(1, len(lines) + 1)) + f"amix=inputs={len(lines)}:normalize=0,apad,atrim=0:{total},loudnorm=I=-18:TP=-2[a]")
    command = [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-r", str(RATE), "-i", "-", *sounds, "-filter_complex", ";".join(mix),
               "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "slow", "-crf", "25", "-tune", "animation", "-pix_fmt", "yuv420p", "-g", "300", "-c:a", "aac", "-b:a", "64k", "-ac", "1", "-ar", "44100", "-movflags", "+faststart", str(target)]
    maker = subprocess.Popen(command, stdin=subprocess.PIPE)
    first, last = _card(size, *CARDS["welcome"]), _card(size, *CARDS["end"])
    times, raw, drawn = [at for at, _ in told["frames"]], b"", None

    def frame(number):
        return Image.open(WORK / "frames" / told["frames"][number][1]).convert("RGB").crop((0, 0, *size))

    for number in range(int(total * RATE)):
        moment = number / RATE
        if moment < opening - 0.2 or moment > points[-1][1]:
            now, content = ("card", moment < opening), first if moment < opening else last
            if now != drawn:
                drawn, raw = now, content.tobytes()
        else:
            now = [(max(0, bisect_right(times, at) - 1), seen) for at, seen in recorded(moment)]
            if now != drawn:
                drawn, seen = now, [frame(number) for number, _ in now]
                raw = (Image.blend(seen[1], seen[0], now[0][1]) if len(seen) > 1 else seen[0]).tobytes()
        maker.stdin.write(raw)
    maker.stdin.close()
    first.save(target.with_suffix(".webp"), quality=80)
    _with_button(frame(max(0, bisect_right(times, next(at for at, name, _ in told["pictures"] if name == "draft")) - 1))).save(Path(__file__).parents[2] / "docs" / "video.webp", quality=80, method=6)
    for at, name, box in told["pictures"]:
        Image.open(WORK / "frames" / told["frames"][max(0, bisect_right(times, at) - 1)][1]).crop(box).save(target.with_name(f"{name}.webp"), quality=82, method=6)
    if maker.wait():
        sys.exit("ffmpeg did not finish.")
    print(f"{target}: {total:.0f} seconds, {target.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    if sys.argv[1] == "voice":
        voice()
    elif sys.argv[1] == "tour":
        record()
    else:
        edit(Path(sys.argv[3]))
