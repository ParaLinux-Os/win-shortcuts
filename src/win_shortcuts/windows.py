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
    ids = _hex_ids(_run(["xprop", "-root", "_NET_CLIENT_LIST_STACKING"]))
    wins = [_info(i) for i in ids]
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
            _xdotool("windowactivate", last if last in known else wins[-1]["id"])


# ---------------- Win+1..9 ----------------

def _data_dirs():
    home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    dirs = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [Path(p) / "applications" for p in [home, *dirs.split(":")] if p]


def _config_home():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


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
    if parts:
        keys.append(os.path.basename(parts[0]).lower())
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
    apps = pins()
    if not 1 <= n <= len(apps):
        return 1
    a = apps[n - 1]
    wins = [w for w in _windows() if _matches(w, a["keys"])]
    if not wins:
        _launch(a["path"])
        return 0
    mine = sorted(w["id"] for w in wins)
    active = _active()
    if active in mine:
        if len(mine) == 1:
            _xdotool("windowminimize", active)
        else:
            _xdotool("windowactivate", next((i for i in mine if i > active), mine[0]))
    else:
        visible = [w for w in wins if "HIDDEN" not in w["state"]]
        _xdotool("windowactivate", (visible or wins)[-1]["id"])
    return 0
