"""The app's own window. It shows the pages of the local server with the page engine of the operating system (on Windows: WebView2)."""
import ctypes
import json
import sys
import threading
import time

from ..settings import APP, FROZEN, SOURCE, settings_file

SIZE = {"width": 1280, "height": 860, "maximized": True}
SMALLEST = (760, 520)
WEBVIEW2 = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"


class NoWindow(Exception):
    """This computer can't show the window, so the browser has to do it."""


def _registry(place, path, name):
    import winreg

    try:
        with winreg.OpenKey(place, path) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def _webview2_is_installed():
    import winreg

    places = ((winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\WOW6432Node\\" + WEBVIEW2), (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\" + WEBVIEW2), (winreg.HKEY_CURRENT_USER, "Software\\" + WEBVIEW2))
    return any((_registry(place, path, "pv") or "0.0.0.0") != "0.0.0.0" for place, path in places)


def _chosen_theme():
    """light, dark, or "" to follow the computer."""
    try:
        theme = json.loads((settings_file().parent / "view.json").read_text(encoding="utf-8")).get("theme")
    except (OSError, ValueError, AttributeError):
        theme = ""
    return theme if theme in ("light", "dark") else ""


def _is_dark(theme):
    if theme or sys.platform != "win32":
        return theme == "dark"
    import winreg

    return _registry(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme") == 0


def _size_file():
    return settings_file().parent / "window.json"


def saved_size():
    """The app always starts maximised. The width and height are those of the smaller window, from the last time."""
    try:
        saved = json.loads(_size_file().read_text(encoding="utf-8"))
        return {"width": max(SMALLEST[0], int(saved["width"])), "height": max(SMALLEST[1], int(saved["height"])), "maximized": True}
    except (OSError, ValueError, KeyError, TypeError):
        return dict(SIZE)


class AppWindow:
    def __init__(self, address, busy):
        """busy() says whether papers are being processed or tools installed, and returns the question to ask before closing."""
        if sys.platform == "win32" and not _webview2_is_installed():
            raise NoWindow("The Microsoft Edge WebView2 Runtime is not installed.")
        try:
            import webview
        except Exception as error:  # a part of the operating system is missing
            raise NoWindow(str(error)) from error
        self._webview, self._busy = webview, busy
        webview.settings["ALLOW_FILE_URLS"] = False
        self._size, self._leaving = saved_size(), False
        width, height = self._size["width"], self._size["height"]
        for screen in webview.screens[:1] if sys.platform == "win32" else []:  # the window may have been closed on a larger screen
            width, height = min(width, screen.width), min(height, screen.height - 40)
        self._window = webview.create_window(APP, address, width=width, height=height, min_size=SMALLEST, maximized=self._size["maximized"], background_color="#14191d" if _is_dark(_chosen_theme()) else "#f4f6f7", text_select=True, zoomable=True)
        events = self._window.events
        events.resized += self._resized
        events.maximized += lambda: self._size.update(maximized=True)
        events.restored += lambda: self._size.update(maximized=False)
        events.closing += self._closing
        events.loaded += self._loaded

    def run(self):
        """Show the window until it is closed. Must be called in the main thread."""
        if sys.platform == "win32" and not FROZEN:  # a taskbar button of its own instead of Python's
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP)
        try:
            self._webview.start(icon=str(SOURCE / "assimilator" / "server" / "icon.ico"))
        except self._webview.WebViewException as error:
            raise NoWindow(str(error)) from error

    def show(self):
        """Bring the window to the front."""
        if self._size["maximized"]:
            self._window.maximize()
        else:
            self._window.restore()
        self._window.show()

        def front():
            self._window.on_top = True
            self._window.on_top = False

        self._in_window(front)

    def _in_window(self, work):
        """Do this in the thread of the window. pywebview doesn't do so for on_top, and the app would freeze: both threads would wait for each other."""
        if sys.platform != "win32":
            return work()
        from System import Action

        self._window.native.Invoke(Action(work))

    def close(self):
        """Close without asking."""
        if not self._leaving:
            self._leaving = True
            threading.Thread(target=self._leave, daemon=True).start()

    def set_theme(self, theme):
        """Colour the title bar and the PDF viewer: light, dark, or "" to follow the computer."""
        if sys.platform != "win32":
            return
        from Microsoft.Web.WebView2.Core import CoreWebView2PreferredColorScheme as Scheme

        def change():
            native = self._window.native
            native.webview.CoreWebView2.Profile.PreferredColorScheme = {"light": Scheme.Light, "dark": Scheme.Dark}.get(theme, Scheme.Auto)
            dark = ctypes.c_int(_is_dark(theme))
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(native.Handle.ToInt64()), 20, ctypes.byref(dark), 4)

        self._in_window(change)

    def _resized(self, width, height):
        if not self._size["maximized"] and width >= SMALLEST[0] and height >= SMALLEST[1]:  # a minimised window is tiny
            self._size.update(width=int(width), height=int(height))

    def _loaded(self):
        if sys.platform == "win32":  # the pages decide where the menu for copy and paste appears
            def allow():
                self._window.native.webview.CoreWebView2.Settings.AreDefaultContextMenusEnabled = True

            self._in_window(allow)
            if _chosen_theme():
                self.set_theme(_chosen_theme())

    def _closing(self):
        if self._leaving == "now":
            return True
        question = None if self._leaving else self._busy()
        if question is None:
            self.close()
        else:
            threading.Thread(target=self._ask, args=(question,), daemon=True).start()
        return False  # it closes a moment later, when the page has saved where the user was

    def _ask(self, question):
        """The page asks in the app's own colours. If it doesn't answer, a window of the operating system asks."""
        shown = []
        asking = threading.Thread(target=lambda: shown.append(self._window.evaluate_js(f"window.askToClose ? window.askToClose({json.dumps(question)}) : false")), daemon=True)
        asking.start()
        asking.join(3)
        if shown != [True] and self._window.create_confirmation_dialog(APP, question):
            self.close()

    def _leave(self):
        try:
            _size_file().write_text(json.dumps(self._size), encoding="utf-8")
        except OSError:
            pass
        saving = threading.Thread(target=lambda: self._window.evaluate_js("window.dispatchEvent(new Event('pagehide'))"), daemon=True)
        saving.start()
        saving.join(2)
        time.sleep(0.2)
        self._leaving = "now"
        self._window.destroy()
