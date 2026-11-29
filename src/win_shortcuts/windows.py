"""X11 oynalarini boshqarish (xprop + xdotool).

Win+D: ko'rinib turgan oynalar bo'lsa HAMMASINI minimize qiladi va oxirgi faol oynani eslab qoladi;
hech narsa ko'rinmasa FAQAT shu oxirgi oynani qaytaradi (qolganlari minimize bo'lib qoladi).
Win+1..9: panel launcherlaridagi N-dastur: ishlamasa ishga tushiradi, ishlayotgan bo'lsa oynasiga o'tadi,
faol bo'lsa keyingi oynasiga o'tadi (bitta bo'lsa minimize qiladi).
"""
import configparser
import fcntl
import json
import os
import re
import shlex
import subprocess
import sys
import time
import traceback
from pathlib import Path

from . import shortcuts as sc

NORMAL_TYPES = {"NORMAL", "DIALOG"}


def _run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _hex_ids(text):
    return [int(x, 16) for x in re.findall(r"0x[0-9a-fA-F]+", text.split("#", 1)[-1])]


def _active():
    ids = _hex_ids(_run(["xprop", "-root", "_NET_ACTIVE_WINDOW"]))
    return ids[0] if ids and ids[0] else None


def _current_desktop():
    m = re.search(r"=\s*(\d+)", _run(["xprop", "-root", "_NET_CURRENT_DESKTOP"]))
    return int(m.group(1)) if m else 0


def _try(cmd):
    try:
        subprocess.run(cmd, capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


def _log(msg):
    """Diagnostika: ~/.../win-shortcuts/snap.log; terminaldan ishga tushirilsa ekranga ham chiqadi."""
    try:
        f = _state_dir() / "snap.log"
        with open(f, "a") as fh:
            fh.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
        if f.stat().st_size > 50000:
            f.write_text("\n".join(f.read_text().splitlines()[-100:]) + "\n")
    except OSError:
        pass
    if os.environ.get("WINSC_DEBUG") or sys.stdout.isatty():
        print(msg)


def read_log():
    try:
        return (_state_dir() / "snap.log").read_text()
    except OSError:
        return ""


def _activate(wid):
    """Oynani faollashtiradi; minimize bo'lsa, oldingi holatida (maximize/yopishtirilgan) qaytaradi."""
    methods = [
        lambda: _xdotool("windowactivate", wid),
        lambda: _try(["wmctrl", "-i", "-a", hex(wid)]),
        lambda: (_try(["xdotool", "windowmap", str(wid)]), _xdotool("windowactivate", wid)),
        lambda: _try(["wmctrl", "-i", "-r", hex(wid), "-b", "remove,hidden"]),
    ]
    for i, method in enumerate(methods, 1):
        method()
        time.sleep(0.12)
        if "HIDDEN" not in _info(wid)["state"]:
            _log(f"  oyna {hex(wid)} faollashtirildi (usul {i})")
            return True
    _log(f"  oyna {hex(wid)} qaytarilmadi (hamma usul sinaldi)")
    return False


def _xdotool(action, wid):
    subprocess.run(["xdotool", action, str(wid)], capture_output=True, timeout=5)


def _info(wid):
    w = {"id": wid, "state": set(), "types": set(), "desktop": None, "classes": []}
    out = _run(["xprop", "-id", hex(wid), "_NET_WM_STATE", "_NET_WM_WINDOW_TYPE", "_NET_WM_DESKTOP", "WM_CLASS"])
    for line in out.splitlines():
        if line.startswith("_NET_WM_STATE("):
            w["state"] = set(re.findall(r"_NET_WM_STATE_(\w+)", line))
        elif line.startswith("_NET_WM_WINDOW_TYPE("):
            w["types"] = set(re.findall(r"_NET_WM_WINDOW_TYPE_(\w+)", line))
        elif line.startswith("_NET_WM_DESKTOP("):
            m = re.search(r"=\s*(\d+)", line)
            w["desktop"] = int(m.group(1)) if m else None
        elif line.startswith("WM_CLASS("):
            w["classes"] = re.findall(r'"([^"]*)"', line)
    return w


def _eligible(w):
    return (not w["types"] or bool(w["types"] & NORMAL_TYPES)) and "SKIP_TASKBAR" not in w["state"]


def _windows():
    """Oddiy oynalar, stack tartibida (pastdan tepaga)."""
    stack = _hex_ids(_run(["xprop", "-root", "_NET_CLIENT_LIST_STACKING"]))
    extra = [i for i in _hex_ids(_run(["xprop", "-root", "_NET_CLIENT_LIST"])) if i not in stack]
    wins = [_info(i) for i in extra + stack]  # stack'da yo'qlari (minimize) pastda
    return [w for w in wins if _eligible(w)]


def _state_dir():
    base = Path(os.environ.get("XDG_RUNTIME_DIR") or sc.CONF_DIR)
    d = base / "win-shortcuts"
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    return d


def show_desktop():
    d = _state_dir()
    with open(d / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # Win+D ni tez-tez bosganda poyga bo'lmasin
        cur = _current_desktop()
        wins = [w for w in _windows() if w["desktop"] in (None, 0xFFFFFFFF, cur)]
        visible = [w for w in wins if "HIDDEN" not in w["state"]]
        state_file = d / "showdesktop.json"
        if visible:
            ids = [w["id"] for w in visible]
            active = _active()
            last = active if active in ids else ids[-1]
            state_file.write_text(json.dumps({"last": last}))
            for wid in ids:
                _xdotool("windowminimize", wid)
        elif wins:
            try:
                last = json.loads(state_file.read_text()).get("last")
            except (OSError, ValueError):
                last = None
            known = {w["id"] for w in wins}
            _activate(last if last in known else wins[-1]["id"])


# ---------------- Win+1..9 ----------------

def _data_dirs():
    home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    dirs = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [Path(p) / "applications" for p in [home, *dirs.split(":")] if p]


def _config_home():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


# Xfce "afzal dasturlar" (exo-open --launch <Toifa>) uchun oyna sinflari
CATEGORIES = {
    "terminalemulator": ["xfce4-terminal", "gnome-terminal", "gnome-terminal-server", "mate-terminal", "konsole", "xterm",
                         "uxterm", "terminator", "tilix", "alacritty", "kitty", "lxterminal", "urxvt", "wezterm", "foot"],
    "filemanager": ["thunar", "pcmanfm", "pcmanfm-qt", "nemo", "nautilus", "dolphin", "caja", "spacefm", "krusader"],
    "webbrowser": ["firefox", "navigator", "chromium", "google-chrome", "chrome", "brave-browser", "vivaldi", "opera",
                   "epiphany", "midori", "librewolf", "floorp", "microsoft-edge"],
    "mailreader": ["thunderbird", "evolution", "claws-mail", "geary", "kmail"],
}


def _helpers_rc(category):
    """~/.config/xfce4/helpers.rc dagi tanlangan afzal dastur (masalan TerminalEmulator=alacritty)."""
    try:
        for line in (_config_home() / "xfce4" / "helpers.rc").read_text().splitlines():
            k, _, v = line.partition("=")
            if k.strip().lower() == category and v.strip():
                return [os.path.basename(v.strip()).lower()]
    except OSError:
        pass
    return []


def _exec_keys(parts):
    if not parts:
        return []
    exe, rest = os.path.basename(parts[0]).lower(), parts[1:]
    if exe == "exo-open":
        cat = ""
        if "--launch" in rest and rest.index("--launch") + 1 < len(rest):
            cat = rest[rest.index("--launch") + 1].lower()
        return _helpers_rc(cat) + CATEGORIES.get(cat, [])
    if exe == "flatpak" and "run" in rest:
        args = [a for a in rest[rest.index("run") + 1:] if not a.startswith(("-", "@", "%"))]
        return [args[0].lower(), args[0].lower().rsplit(".", 1)[-1]] if args else []
    if exe in ("sh", "bash", "env", "xdg-open", "gtk-launch", "snap", "sudo", "pkexec"):
        return []
    return [exe]


def _load_app(path):
    cp = configparser.RawConfigParser(strict=False, delimiters=("=",))
    cp.optionxform = str
    try:
        cp.read(path, encoding="utf-8")
    except (configparser.Error, OSError, UnicodeDecodeError):
        return None
    if not cp.has_section("Desktop Entry"):
        return None
    s = cp["Desktop Entry"]
    keys = []
    if s.get("StartupWMClass"):
        keys.append(s["StartupWMClass"].lower())
    try:
        parts = [p for p in shlex.split(s.get("Exec", "")) if p != "env" and not re.match(r"^[A-Za-z_]+=", p)]
    except ValueError:
        parts = []
    keys += _exec_keys(parts)
    icon = s.get("Icon", "").lower()
    for extra in (Path(path).stem.lower(), icon):
        if len(extra) >= 4 and not extra.startswith("/") and extra not in keys:
            keys.append(extra)
    return {"name": s.get("Name") or Path(path).stem, "path": str(path), "keys": keys}


def _resolve(item, plugin_id=None):
    cands = []
    if item.startswith("/"):
        cands.append(Path(item))
    else:
        if plugin_id is not None:
            cands.append(_config_home() / "xfce4" / "panel" / f"launcher-{plugin_id}" / item)
        cands += [d / item for d in _data_dirs()]
    return next((c for c in cands if c.is_file()), None)


def _xfconf(prop):
    r = subprocess.run(["xfconf-query", "-c", "xfce4-panel", "-p", prop], capture_output=True, text=True, timeout=5)
    return r.stdout if r.returncode == 0 else ""


def _array(text):
    return [l.strip() for l in text.splitlines() if l.strip() and not l.startswith("Value is an array")]


def _panel_launchers():
    paths = []
    for pid in [int(x) for x in _array(_xfconf("/panels/panel-1/plugin-ids")) if x.isdigit()]:
        if _xfconf(f"/plugins/plugin-{pid}").strip() != "launcher":
            continue
        for item in _array(_xfconf(f"/plugins/plugin-{pid}/items")):
            p = _resolve(item, pid)
            if p:
                paths.append(p)
    return paths


def pins():
    """Win+1..9 ro'yxati: ~/.config/win-shortcuts/pins.conf (har qatorda .desktop fayl) yoki panel launcherlari."""
    cfg = sc.CONF_DIR / "pins.conf"
    if cfg.exists():
        paths = []
        for line in cfg.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                p = _resolve(line)
                if p:
                    paths.append(p)
    else:
        paths = _panel_launchers()
    return [a for a in (_load_app(p) for p in paths) if a][:9]


def _matches(w, keys):
    for c in (x.lower() for x in w["classes"]):
        for k in keys:
            if c == k or (min(len(c), len(k)) >= 4 and (c.startswith(k) or k.startswith(c))):
                return True
    return False


def _launch(path):
    import gi
    from gi.repository import Gio
    info = Gio.DesktopAppInfo.new_from_filename(path)
    if info is None:
        raise RuntimeError(f"ishga tushirib bo'lmadi: {path}")
    info.launch([], None)


def app(n):
    """Win+N: ishlamasa ochadi; ochiq va faol bo'lsa minimize; minimize bo'lsa oldingi holatida qaytaradi."""
    apps = pins()
    if not 1 <= n <= len(apps):
        _log(f"app {n}: bunday raqamda dastur yo'q (pinlar: {[a['name'] for a in apps]})")
        return 1
    a = apps[n - 1]
    all_wins = _windows()
    wins = [w for w in all_wins if _matches(w, a["keys"])]
    active = _active()
    _log(f"app {n}: {a['name']} kalitlar={a['keys']} faol={hex(active) if active else None} mos_oynalar="
         + str([(hex(w['id']), w['classes'], sorted(w['state'])) for w in wins]))
    if not wins:
        _log("  mos oyna yo'q, ishga tushiriladi; barcha oynalar: " + str([w["classes"] for w in all_wins]))
        _launch(a["path"])
        return 0
    visible = [w for w in wins if "HIDDEN" not in w["state"]]
    if active in {w["id"] for w in visible}:
        _log(f"  faol oyna {hex(active)} minimize qilinadi")
        _xdotool("windowminimize", active)
    elif visible:
        _activate(visible[-1]["id"])  # ochiq, lekin orqada: oldinga chiqaramiz
    else:
        _activate(wins[-1]["id"])  # hammasi minimize: eng so'nggisini qaytaramiz
    return 0


# ---------------- Win+strelkalar: snap holat mashinasi ----------------
#
# Holat: "N" (oddiy), "M" (maximize) yoki (ustun, qator): ustun L/F/R, qator T/F/B (F = to'liq).
#   Up:   B->F, F->T, T->maximize      Down: T->F, F->B, B->minimize
#   Left: R->F, F->L                   Right: L->F, F->R
#   (F,F) = oddiy holat (oldingi o'lcham/joy qaytariladi); maximize'dan Left/Right = chap/o'ng yarim.

def step(state, key):
    if state == "N":
        c, r = "F", "F"
    elif state == "M":
        if key == "up":
            return "M"
        if key == "down":
            return "N"
        return ("L" if key == "left" else "R", "F")
    else:
        c, r = state
    if key == "up":
        if r == "B":
            r = "F"
        elif r == "F":
            r = "T"
        else:
            return "M"
    elif key == "down":
        if r == "T":
            r = "F"
        elif r == "F":
            r = "B"
        else:
            return "MIN"
    elif key == "left":
        c = "F" if c == "R" else "L" if c == "F" else c
    else:
        c = "F" if c == "L" else "R" if c == "F" else c
    return "N" if (c, r) == ("F", "F") else (c, r)


def _monitors():
    mons = []
    for line in _run(["xrandr", "--query"]).splitlines():
        if " connected" in line:
            m = re.search(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", line)
            if m:
                w, h, x, y = (int(v) for v in m.groups())
                mons.append((x, y, w, h))
    return mons


def _workarea(cx, cy):
    """Oyna turgan monitorning ish maydoni (panellar ayirilgan): (x, y, w, h)."""
    nums = [int(n) for n in re.findall(r"-?\d+", _run(["xprop", "-root", "_NET_WORKAREA"]).split("=", 1)[-1])]
    i = _current_desktop() * 4
    wa = nums[i:i + 4] or nums[:4]
    if len(wa) < 4:
        return None
    mon = next((m for m in _monitors() if m[0] <= cx < m[0] + m[2] and m[1] <= cy < m[1] + m[3]), None)
    if mon is None:
        return tuple(wa)
    x1, y1 = max(wa[0], mon[0]), max(wa[1], mon[1])
    x2, y2 = min(wa[0] + wa[2], mon[0] + mon[2]), min(wa[1] + wa[3], mon[1] + mon[3])
    return (x1, y1, x2 - x1, y2 - y1)


def _frame_rect(wid):
    """Oynaning tashqi (sarlavha va chegara bilan) to'rtburchagi.

    Diqqat: `xwininfo -id` har doim MIJOZ maydonini beradi (-frame faqat sichqoncha bilan tanlashga ta'sir qiladi),
    shuning uchun ramka qalinligi _NET_FRAME_EXTENTS dan qo'shiladi.
    """
    out = _run(["xwininfo", "-id", hex(wid)])
    vals = []
    for pat in ("Absolute upper-left X:", "Absolute upper-left Y:", "Width:", "Height:"):
        m = re.search(re.escape(pat) + r"\s*(-?\d+)", out)
        if not m:
            return None
        vals.append(int(m.group(1)))
    ext = [int(n) for n in re.findall(r"\d+", _run(["xprop", "-id", hex(wid), "_NET_FRAME_EXTENTS"]).split("=", 1)[-1])]
    left, right, top, bottom = ext[:4] if len(ext) >= 4 else (0, 0, 0, 0)
    x, y, w, h = vals
    return (x - left, y - top, w + left + right, h + top + bottom)


def classify(rect, wa, flags):
    if "MAXIMIZED_VERT" in flags and "MAXIMIZED_HORZ" in flags:
        return "M"
    X, Y, W, H = wa
    x, y, w, h = rect

    def axis(p, size, P, S):
        t = max(12, S * 0.02)
        if abs(p - P) <= t and abs(size - S) <= 2 * t:
            return "F"
        if abs(p - P) <= t and abs(size - S / 2) <= 2 * t:
            return "A"
        if abs(p + size - P - S) <= t and abs(size - S / 2) <= 2 * t:
            return "Z"
        return None

    c, r = axis(x, w, X, W), axis(y, h, Y, H)
    if c is None or r is None:
        return "N"
    if c == r == "F":
        return "M"
    return ({"A": "L", "Z": "R"}.get(c, "F"), {"A": "T", "Z": "B"}.get(r, "F"))


def _target(wa, c, r):
    X, Y, W, H = wa
    xs = {"L": (X, W // 2), "R": (X + W // 2, W - W // 2), "F": (X, W)}[c]
    ys = {"T": (Y, H // 2), "B": (Y + H // 2, H - H // 2), "F": (Y, H)}[r]
    return (xs[0], ys[0], xs[1], ys[1])


def _wmctrl_max(wid, op):
    _try(["wmctrl", "-i", "-r", hex(wid), "-b", f"{op},maximized_vert,maximized_horz"])


def _unmaximize(wid):
    """Maximize'ni olib tashlaydi va oyna menejeri tugatguncha kutadi (u eski joyni kechikib qaytaradi)."""
    _wmctrl_max(wid, "remove")
    for _ in range(20):
        if not (_info(wid)["state"] & {"MAXIMIZED_VERT", "MAXIMIZED_HORZ"}):
            break
        time.sleep(0.03)
    else:
        _log("unmaximize kutilganidan uzoq davom etdi")
    time.sleep(0.08)


def _send(wid, x, y, w, h):
    _try(["wmctrl", "-i", "-r", hex(wid), "-e", f"0,{x},{y},{w},{h}"])


def _settle(wid, before):
    """Geometriya o'zgarib, barqarorlashguncha kutadi (oyna menejeri asinxron ishlaydi)."""
    prev = None
    for _ in range(15):
        cur = _frame_rect(wid)
        if cur and cur != before and cur == prev:
            return cur
        prev = cur
        time.sleep(0.03)
    return _frame_rect(wid)


def _place(wid, rect):
    """Oynani tashqi to'rtburchak bo'yicha joylaydi; sarlavha/chegara farqini bir marta tuzatadi."""
    x, y, w, h = rect
    _unmaximize(wid)
    before = _frame_rect(wid)
    _send(wid, x, y, w, h)
    m = _settle(wid, before)
    _log(f"  joylash: maqsad={rect} natija={m}")
    if m and m != (x, y, w, h):
        d = (x - m[0], y - m[1], w - m[2], h - m[3])
        if max(abs(v) for v in d) <= 80:
            _send(wid, x + d[0], y + d[1], w + d[2], h + d[3])
            _log(f"  tuzatildi: natija={_settle(wid, m)}")
        else:
            _log("  tuzatish o'tkazildi (farq juda katta)")


def snap(key):
    if key not in ("up", "down", "left", "right"):
        return 2
    try:
        return _snap(key)
    except Exception:  # noqa: BLE001
        _log("XATO:\n" + traceback.format_exc())
        return 1


def _snap(key):
    d = _state_dir()
    with open(d / "snap.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        wid = _active()
        wins = {w["id"]: w for w in _windows()}
        w = wins.get(wid)
        rect = _frame_rect(wid) if w and "HIDDEN" not in w["state"] else None
        if not rect:
            _log(f"snap {key}: faol oyna topilmadi (faol={wid})")
            return 1
        wa = _workarea(rect[0] + rect[2] // 2, rect[1] + rect[3] // 2)
        if not wa:
            _log("snap: ish maydoni aniqlanmadi")
            return 1
        state = classify(rect, wa, w["state"])
        new = step(state, key)
        _log(f"snap {key}: oyna={hex(wid)} ramka={rect} ish_maydoni={wa} holat={state} -> {new}")
        sf = d / "snap.json"
        try:
            saved = {int(k): v for k, v in json.loads(sf.read_text()).items() if int(k) in wins}
        except (OSError, ValueError):
            saved = {}
        if state == "N" and new not in ("N", "MIN"):
            saved[wid] = list(rect)  # asl joy/o'lchamni eslab qolamiz
        if new == "MIN":
            _xdotool("windowminimize", wid)
        elif new == "M":
            _wmctrl_max(wid, "add")
        elif new == "N":
            if state == "M" and wid not in saved:
                _unmaximize(wid)
            else:
                X, Y, W, H = wa
                default = [X + W // 5, Y + H // 5, W * 3 // 5, H * 3 // 5]
                _place(wid, saved.pop(wid, default))
        else:
            _place(wid, _target(wa, *new))
        sf.write_text(json.dumps(saved))
    return 0
