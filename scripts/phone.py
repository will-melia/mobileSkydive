"""Everything that touches the phone over adb, plus the safety rules. No MCP in here (see phone_mcp.py)."""
import io
import os
import re
import shlex
import struct
import subprocess
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

SCRIPTS = Path(__file__).resolve().parent
CONFIG = Path.home() / ".config/mobileskydive"
LOCK_DIR = Path(os.environ.get("PHONE_LOCK_DIR") or Path.home() / ".cache/mobileskydive/phone.lock")
SHOT_HEIGHT = 1280   # screenshots are shrunk to this height
MAX_ELEMENTS = 150
LOCK_WAIT = 20       # seconds to wait for another agent before saying "busy"
IDLE_RELEASE = 60    # seconds without a call before the phone lock is let go
FRESH_FOR = 30       # a screen older than this is re-read before tapping on it
KEYS = {"back": 4, "home": 3, "enter": 66, "recents": 187, "backspace": 67}


class PhoneError(Exception):
    """A problem to report to Claude as the tool result."""


# --- safety rules ------------------------------------------------------------

# Parts of package names. Add more, one per line, in ~/.config/mobileskydive/blocked-apps.
BLOCKED = """bank monzo starling revolut barclays hsbc natwest lloyds halifax santander nationwide co.tsb
chase.sig transferwise paypal klarna clearpay amex americanexpress walletnfc coinbase binance kraken trading212
authenticator authy bitwarden onepassword agilebits lastpass dashlane keepass protonpass nordpass""".split()

SENSITIVE = re.compile(
    r"\b(send|pay|buy|purchase|checkout|check out|place (your )?order|order now|book now|donate|transfer|subscribe|"
    r"delete|erase|remove|uninstall|install|reset|post|publish|share|submit|confirm|call|allow|grant|"
    r"sign out|log ?out)\b", re.I)
SENSITIVE_IDS = {"send", "pay", "buy", "purchase", "checkout", "delete"}
GENERIC_YES = re.compile(r"^(ok|okay|yes|continue|done|proceed|agree|accept)\W*$", re.I)


def blocked(package):
    try:
        extra = (CONFIG / "blocked-apps").read_text().split()
    except OSError:
        extra = []
    return any(p.lower() in package.lower() for p in BLOCKED + extra)


@dataclass
class Element:
    label: str
    box: tuple               # x1, y1, x2, y2 in device pixels
    res_id: str = ""
    flags: list = field(default_factory=list)
    id: int = 0

    @property
    def center(self):
        return (self.box[0] + self.box[2]) // 2, (self.box[1] + self.box[3]) // 2

    @property
    def area(self):
        return (self.box[2] - self.box[0]) * (self.box[3] - self.box[1])

    def contains(self, x, y):
        return self.box[0] <= x < self.box[2] and self.box[1] <= y < self.box[3]

    def __str__(self):
        return f"[{self.id}] {self.label}" + (f" ({', '.join(self.flags)})" if self.flags else "")


def is_sensitive(e, others=()):
    """True if tapping this probably sends, pays, deletes or similar."""
    if "input" in e.flags:  # tapping a text field only focuses it
        return False
    m = SENSITIVE.search(e.label)
    # In long labels (a chat row, a paragraph) the word only counts at the very start.
    if m and (len(e.label) <= 40 or m.start() == 0):
        return True
    words = re.sub(r"([a-z])([A-Z])", r"\1_\2", e.res_id).lower().split("_")
    if SENSITIVE_IDS & set(words):
        return True
    # "OK" in a small dialog that says "Delete this chat?"
    return bool(GENERIC_YES.match(e.label)) and len(others) <= 15 and any(SENSITIVE.search(o.label) for o in others)


# --- adb ---------------------------------------------------------------------

def adb(*args, check=True, timeout=40):
    try:
        p = subprocess.run(["adb", *args], capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise PhoneError(f"the phone did not answer within {timeout}s (adb {args[0]})")
    if check and p.returncode != 0:
        raise PhoneError(f"adb {args[0]} failed: {p.stderr.decode(errors='replace').strip()[:300]}")
    return p.stdout


def shell(cmd, **kw):
    return adb("shell", cmd, **kw).decode(errors="replace")


def pick_device(wanted=None):
    """Serial of the one real phone. The same phone can be listed twice (USB and Wi-Fi)."""
    rows = [l.split() for l in adb("devices").decode().splitlines()[1:] if l.strip()]
    if wanted:
        rows = [r for r in rows if r[0] == wanted]
    else:
        rows = [r for r in rows if not r[0].startswith("emulator-")]
    ready = [r[0] for r in rows if r[1] == "device"]
    if not ready:
        if any(r[1] == "unauthorized" for r in rows):
            raise PhoneError("The phone is connected but has not approved this Mac. "
                             "Ask the user to accept the 'Allow USB debugging' prompt on it.")
        raise PhoneError("No phone is connected. Ask the user to plug it in, or to turn on Wireless debugging "
                         "on the same Wi-Fi as this Mac. Do not use an emulator instead.")
    if len(ready) > 1:
        ids = {adb("-s", s, "shell", "getprop ro.serialno").strip() for s in ready}
        if len(ids) > 1:
            raise PhoneError(f"Several phones are connected: {', '.join(ready)}. Ask the user which one to use.")
    return min(ready, key=lambda s: (":" in s or "_adb-tls" in s, s))  # prefer USB, it is faster


# --- reading the screen ------------------------------------------------------

def parse_elements(xml):
    """Useful nodes of a uiautomator dump. Returns (elements, packages on screen)."""
    start, end = xml.find("<hierarchy"), xml.rfind("</hierarchy>")
    if start < 0 or end < 0:
        return [], set()
    try:
        root = ET.fromstring(xml[start:end + len("</hierarchy>")])
    except ET.ParseError:
        return [], set()

    def own_text(n):
        if n.get("password") == "true":
            return "(password field)"
        return " ".join((n.get("text") or n.get("content-desc") or "").split())

    out, named = [], set()  # named: nodes whose text is already part of a row's label
    for n in root.iter("node"):
        cls = n.get("class", "").split(".")[-1]
        clickable, editable = n.get("clickable") == "true", cls.endswith("EditText")
        text = own_text(n)
        if not (text or clickable or editable) or (n in named and not (clickable or editable)):
            continue
        b = tuple(int(v) for v in re.findall(r"-?\d+", n.get("bounds", "")))
        if len(b) != 4 or b[2] <= b[0] or b[3] <= b[1]:
            continue
        if not text:  # a clickable row usually holds its label in a child
            text = " / ".join(t for t in (own_text(c) for c in n.iter("node")) if t)
            if len(text) <= 200:
                named.update(n.iter("node"))
        res_id = n.get("resource-id", "").split("/")[-1]
        flags = [f for f, on in (("clickable", clickable), ("input", editable),
                                 ("password", n.get("password") == "true"),
                                 ("checked", n.get("checked") == "true"),
                                 ("focused", n.get("focused") == "true"),
                                 ("disabled", n.get("enabled") == "false")) if on]
        out.append(Element(text[:200] or res_id or cls, b, res_id, flags))
    return out, {n.get("package", "") for n in root.iter("node")} - {""}


def parse_state(text):
    """(asleep, locked, foreground package) from dumpsys power + dumpsys window lines."""
    asleep = bool(re.search(r"mWakefulness=(Asleep|Dozing)", text))
    locked = bool(re.search(r"(isKeyguardShowing|mShowingLockscreen|mDreamingLockscreen|"
                            r"KeyguardShowing|keyguardShowing)=true", text))
    focus = re.search(r"mCurrentFocus=Window\{\S+ \S+ ([\w.]+)", text)
    return asleep, locked, focus.group(1) if focus else ""


STATE = ("dumpsys power | grep mWakefulness=; "
         "dumpsys window | grep -iE 'mCurrentFocus|KeyguardShowing|Lockscreen='")


def read_state():
    return parse_state(shell(STATE, check=False))


def parse_field(text):
    """(IME action, is a password field) for the text field being typed into, from dumpsys input_method."""
    text = text[max(text.find("curEditorInfo"), 0):]  # the rest of the dump is history
    ime = re.findall(r"imeOptions=(?:0x)?([0-9a-f]+)", text)
    kind = re.findall(r"inputType=(?:0x)?([0-9a-f]+)", text)
    action = int(ime[0], 16) & 0xFF if ime else 0
    t = int(kind[0], 16) if kind else 0
    cls, variation = t & 0xF, t & 0xFF0
    return action, (cls == 1 and variation in (0x80, 0x90, 0xE0)) or (cls == 2 and variation == 0x10)


def shrink(raw):
    """Raw `screencap` bytes -> (jpeg, scale). Raw is ~2x faster than PNG over Wi-Fi."""
    w, h, fmt, _ = struct.unpack("<IIII", raw[:16])
    if fmt != 1 or len(raw) != 16 + w * h * 4:
        raise PhoneError("could not take a screenshot")
    scale = max(1.0, max(w, h) / SHOT_HEIGHT)
    img = Image.frombuffer("RGBA", (w, h), raw[16:], "raw", "RGBA", 0, 1).convert("RGB")
    out = io.BytesIO()
    img.resize((round(w / scale), round(h / scale)), Image.Resampling.LANCZOS).save(out, "JPEG", quality=75)
    return out.getvalue(), scale


@dataclass
class Screen:
    package: str
    elements: list
    size: tuple
    taken: float
    blocked: bool = False
    jpeg: bytes | None = None
    scale: float = 1.0

    def text(self):
        if self.blocked:
            return (f"App: {self.package}\nThis app is on the blocked list (banking, passwords or codes), so its "
                    "screen is not shown and cannot be used. Press home or back, or open another app.")
        shown = self.elements[:MAX_ELEMENTS]
        lines = [f"App: {self.package or 'unknown'}", *map(str, shown)]
        if not shown:
            lines.append("(this screen keeps updating, so its elements could not be read; use the screenshot and x,y)")
        if len(self.elements) > len(shown):
            lines.append(f"... {len(self.elements) - len(shown)} more not shown; scroll to reach them")
        if self.jpeg:
            lines.append(f"Screenshot is {round(self.size[0] / self.scale)}x{round(self.size[1] / self.scale)} px.")
        return "\n".join(lines)


# --- the shared lock ---------------------------------------------------------

class Lock:
    """Same machine-wide lock as on-phone.sh: a directory holding '<pid> <who>'."""

    def __init__(self, path=LOCK_DIR):
        self.path, self.held = Path(path), False

    def _owner(self):
        try:
            return (self.path / "owner").read_text().strip()
        except OSError:
            return ""

    def acquire(self, wait=LOCK_WAIT):
        """Returns True if newly taken, False if we already had it."""
        if self.held and self._owner().split(" ")[0] == str(os.getpid()):
            return False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + wait
        while True:
            try:
                self.path.mkdir()
                break
            except FileExistsError:
                pass
            owner = self._owner()
            pid = owner.split(" ")[0]
            if pid.isdigit() and not self._alive(int(pid)):
                self._remove()
                continue
            if time.monotonic() >= deadline:
                raise PhoneError(f"The phone is busy, used by: {owner.partition(' ')[2] or 'another agent'}. "
                                 "Try again shortly.")
            time.sleep(1)
        (self.path / "owner").write_text(f"{os.getpid()} Claude Code phone MCP (pid {os.getpid()})\n")
        self.held = True
        return True

    def release(self):
        if self.held and self._owner().split(" ")[0] == str(os.getpid()):
            self._remove()
        self.held = False

    def _remove(self):
        (self.path / "owner").unlink(missing_ok=True)
        try:
            self.path.rmdir()
        except OSError:
            pass

    @staticmethod
    def _alive(pid):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            pass
        return True


# --- the phone ---------------------------------------------------------------

class Phone:
    """One controller per server. Use it as `with phone:` around every operation."""

    def __init__(self):
        self.lock = Lock()
        self.wanted = os.environ.get("ANDROID_SERIAL")  # only if the user set it themselves
        self.screen = None
        self.next_id = 1
        self.unlock_failed = False
        self._mutex = threading.RLock()
        self._timer = None

    # Session: one operation at a time, and the lock stays ours between calls until idle.
    def __enter__(self):
        self._mutex.acquire()
        try:
            if self._timer:
                self._timer.cancel()
            os.environ["ANDROID_SERIAL"] = pick_device(self.wanted)
            if self.lock.acquire():
                self._expire()
            self._wake()
        except BaseException:
            self._leave()
            raise
        return self

    def __exit__(self, *_):
        self._leave()

    def _leave(self):
        self._timer = threading.Timer(IDLE_RELEASE, self.release)
        self._timer.daemon = True
        self._timer.start()
        self._mutex.release()

    def release(self):
        with self._mutex:
            if self._timer:
                self._timer.cancel()
            self.lock.release()

    def _expire(self):
        if self.screen:
            self.screen.taken = float("-inf")

    def _wake(self):
        asleep, locked, _ = read_state()
        if not (asleep or locked):
            self.unlock_failed = False
            return
        self._expire()
        if self.unlock_failed:  # never retry a PIN: repeated wrong ones lock the phone out
            raise PhoneError("The phone is locked and unlocking it already failed once. Ask the user to unlock it.")
        p = subprocess.run([str(SCRIPTS / "unlock.sh")], capture_output=True, stdin=subprocess.DEVNULL, timeout=90)
        if p.returncode != 0:
            self.unlock_failed = True
            raise PhoneError("The phone is locked and could not be unlocked. Ask the user to unlock it.")

    # Looking
    def look(self, screenshot=False):
        raw = adb("exec-out", "screencap") if screenshot else None
        # One round trip: the app before and after reading, in case it changed meanwhile.
        try:  # the dump never finishes on screens that keep updating, so cap it (2.5s is normal)
            out = adb("exec-out", f"{STATE}; echo; echo @@; timeout 6 uiautomator dump /dev/tty; echo; echo @@; {STATE}; wm size",
                      check=False, timeout=30).decode(errors="replace")
        except PhoneError:
            out = "@@@@" + shell(STATE + "; wm size", check=False)
        before, _, rest = out.partition("@@")
        xml, _, after = rest.rpartition("@@")
        package, after_pkg = parse_state(before)[2], parse_state(after)[2]
        elements, packages = parse_elements(xml)
        if not elements and raw is None:
            raw = adb("exec-out", "screencap")
            after_pkg = read_state()[2]
        hit = next((p for p in (package, after_pkg, *sorted(packages)) if p and blocked(p)), None)
        sizes = re.findall(r"(\d+)x(\d+)", after)
        if not sizes:
            raise PhoneError("Lost the connection to the phone while reading the screen. Try again.")
        size = tuple(map(int, sizes[-1]))
        s = Screen(hit or after_pkg, elements, size, time.monotonic())
        if hit:
            s.blocked, s.elements = True, []
        elif raw:
            s.jpeg, s.scale = shrink(raw)
            s.size = struct.unpack("<II", raw[:8])
        for e in s.elements:
            e.id, self.next_id = self.next_id, self.next_id + 1
        self.screen = s
        return s

    def _usable(self):
        if self.screen is None:
            raise PhoneError("Call look first.")
        if self.screen.blocked:
            raise PhoneError(self.screen.text())

    def _find(self, id, recheck=False):
        """The element with this id, making sure it is still where Claude saw it."""
        self._usable()
        e = next((e for e in self.screen.elements if e.id == id), None)
        if e is None:
            raise PhoneError(f"Element {id} is not on the current screen. Current screen:\n{self.screen.text()}")
        if recheck or time.monotonic() - self.screen.taken > FRESH_FOR:
            new = self.look()
            self._usable()
            match = next((n for n in new.elements if (n.label, n.box) == (e.label, e.box)), None)
            if match is None:
                raise PhoneError(f"The screen changed, nothing was tapped. Current screen:\n{new.text()}")
            e = match
        return e

    # Acting
    def tap(self, id=None, x=None, y=None, long=False):
        if id is not None:
            e = self._find(id)
            targets, (px, py), what = [e], e.center, e.label
        elif x is not None and y is not None:
            self._usable()
            if not self.screen.jpeg or time.monotonic() - self.screen.taken > FRESH_FOR:
                raise PhoneError("x,y needs a current screenshot. Call look with screenshot=true first.")
            px, py = int(x * self.screen.scale), int(y * self.screen.scale)
            if not (0 <= px < self.screen.size[0] and 0 <= py < self.screen.size[1]):
                raise PhoneError("x,y is outside the screenshot.")
            what = f"point {x},{y}"
            targets = []
        else:
            raise PhoneError("Give an id, or both x and y.")
        # Whatever else sits under the finger counts too, such as the button around a text.
        under = sorted((e for e in self.screen.elements if e.contains(px, py)), key=lambda e: e.area)
        targets += under[:1] + [e for e in under if "clickable" in e.flags][:1]
        for e in targets:
            if is_sensitive(e, self.screen.elements):
                raise PhoneError(f"Not tapped: '{e.label}' looks like it sends, pays, deletes or changes something. "
                                 f"If the user's task needs it, call tap_sensitive with id={e.id}.")
        self._touch(px, py, long)
        return f"Tapped {what}"

    def tap_sensitive(self, id, label):
        e = self._find(id, recheck=True)
        if e.label != label:
            raise PhoneError(f"Not tapped: element {id} is labelled '{e.label}', not '{label}'.")
        self._touch(*e.center)
        return f"Tapped {e.label}"

    def _touch(self, x, y, long=False):
        shell(f"input swipe {x} {y} {x} {y} 700" if long else f"input tap {x} {y}")

    def _field(self):
        return parse_field(shell("dumpsys input_method", check=False))

    def type_text(self, text, enter=False):
        self._usable()
        if not text or not text.isascii() or not text.isprintable():
            raise PhoneError("Only non-empty, single-line plain ASCII text can be typed (no emoji or accents).")
        if time.monotonic() - self.screen.taken > FRESH_FOR:
            self.look()
            self._usable()
        _, secret = self._field()
        if secret or any({"password", "focused"} <= set(e.flags) for e in self.screen.elements):
            raise PhoneError("Not typed: this is a password field. Ask the user to fill it in on the phone.")
        # `input text` turns %s into a space: use that for spaces, and split a real "%s" in two.
        for part in re.split(r"(?<=%)(?=s)", text):
            shell("input text " + shlex.quote(part.replace(" ", "%s")))
        done = f"Typed {text!r}"
        if enter:
            try:
                self.press("enter")
            except PhoneError as err:
                return f"{done}. {err}"
            done += " and pressed enter"
        return done

    def press(self, key):
        if key not in KEYS:
            raise PhoneError(f"Unknown key. Use one of: {', '.join(KEYS)}")
        if key in ("enter", "backspace"):
            self._usable()
        if key == "enter":
            action, _ = self._field()
            if action not in (2, 3, 5, 6, 7):  # go, search, next, done, previous
                raise PhoneError("Enter was not pressed: in this field it might send something. "
                                 "Tap the on-screen button instead.")
        shell(f"input keyevent {KEYS[key]}")
        return f"Pressed {key}"

    def scroll(self, direction):
        self._usable()
        w, h = self.screen.size
        x1, y1, x2, y2 = {"down": (.5, .7, .5, .3), "up": (.5, .3, .5, .7),
                          "right": (.8, .5, .2, .5), "left": (.2, .5, .8, .5)}[direction]
        shell(f"input swipe {int(w * x1)} {int(h * y1)} {int(w * x2)} {int(h * y2)} 400")
        return f"Scrolled {direction}"

    def open_app(self, name):
        out = shell("cmd package query-activities --brief -a android.intent.action.MAIN "
                    "-c android.intent.category.LAUNCHER")
        packages = sorted(set(re.findall(r"^\s*([\w.]+)/[\w.$]+\s*$", out, re.M)))
        q = name.lower().replace(" ", "")
        hits = [p for p in packages if p.lower() == q] or [p for p in packages if q in p.lower()]
        if len(hits) != 1:
            raise PhoneError(f"{'Several apps match' if hits else 'No package name contains'} '{name}'. "
                             f"Use one of: {', '.join(hits or packages)}")
        if blocked(hits[0]):
            raise PhoneError(f"{hits[0]} is on the blocked list (banking, passwords or codes).")
        found = re.findall(r"^\s*([\w.]+/[\w.$]+)\s*$", shell(
            "cmd package resolve-activity --brief -a android.intent.action.MAIN "
            f"-c android.intent.category.LAUNCHER {shlex.quote(hits[0])}"), re.M)
        if not found:
            raise PhoneError(f"{hits[0]} cannot be opened directly.")
        shell("am start -n " + shlex.quote(found[-1]))
        time.sleep(1)
        return f"Opened {hits[0]}"

    def wait_for(self, text, timeout):
        deadline = time.monotonic() + min(max(timeout, 1), 60)
        while True:
            s = self.look()
            if any(text.lower() in e.label.lower() for e in s.elements):
                return f"Found '{text}'"
            if s.blocked or time.monotonic() >= deadline:
                return f"'{text}' did not appear"
            time.sleep(0.5)
