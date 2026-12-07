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
import shutil
import subprocess
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import shortcuts as sc

NORMAL_TYPES = {"NORMAL", "DIALOG"}
_UNSET = object()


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
    w = {"id": wid, "state": set(), "types": set(), "desktop": None, "classes": [], "pid": None, "order": 10 ** 6}
    out = _run(["xprop", "-id", hex(wid), "_NET_WM_STATE", "_NET_WM_WINDOW_TYPE", "_NET_WM_DESKTOP", "WM_CLASS", "_NET_WM_PID"])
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
        elif line.startswith("_NET_WM_PID("):
            m = re.search(r"=\s*(\d+)", line)
            w["pid"] = int(m.group(1)) if m else None
    return w


def _eligible(w):
    return (not w["types"] or bool(w["types"] & NORMAL_TYPES)) and "SKIP_TASKBAR" not in w["state"]


def _windows():
    """Oddiy oynalar. w["order"] = ochilish tartibi (taskbar tartibi), minimize qilinganlar ham kiradi."""
    stack = _hex_ids(_run(["xprop", "-root", "_NET_CLIENT_LIST_STACKING"]))
    client = _hex_ids(_run(["xprop", "-root", "_NET_CLIENT_LIST"]))
    extra = [i for i in client if i not in stack]  # xfwm4 minimize qilingan oynalarni stack'ga kiritmaydi
    order = {wid: i for i, wid in enumerate(client)}
    ids = extra + stack
    # har bir oyna uchun xprop alohida jarayon: ketma-ket emas, parallel ishga tushiramiz (tezroq)
    with ThreadPoolExecutor(max_workers=8) as pool:
        infos = list(pool.map(_info, ids))
    wins = []
    for i, w in zip(ids, infos):
        w["order"] = order.get(i, 10 ** 6 + i)
        wins.append(w)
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
    if exe in ("sh", "bash", "dash") and "-c" in rest and rest.index("-c") + 1 < len(rest):
        try:
            inner = [p for p in shlex.split(rest[rest.index("-c") + 1]) if p != "env" and not re.match(r"^[A-Za-z_]+=", p)]
        except ValueError:
            return []
        return _exec_keys(inner) if inner and os.path.basename(inner[0]).lower() not in ("sh", "bash", "dash") else []
    if exe in ("sh", "bash", "dash", "env", "xdg-open", "gtk-launch", "snap", "sudo", "pkexec"):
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


def _panel_xml_stamp():
    """Panel sozlamalari fayli o'zgargan vaqti (kesh haqiqiyligini tekshirish uchun); fayl yo'q bo'lsa None."""
    try:
        return (_config_home() / "xfce4" / "xfconf" / "xfce-perchannel-xml" / "xfce4-panel.xml").stat().st_mtime_ns
    except OSError:
        return None


def _panel_items():
    """Panel launcherlarining [(element nomi, plugin raqami)] ro'yxati. xfconf-query juda sekin (har bosishda
    ~20 ta jarayon), shuning uchun natija panel XML fayli o'zgarmaguncha keshlanadi."""
    stamp = _panel_xml_stamp()
    cache_file = sc.CONF_DIR / "panel-cache.json"
    if stamp is not None:
        try:
            cached = json.loads(cache_file.read_text())
            if cached.get("stamp") == stamp:
                return [(item, pid) for item, pid in cached["items"]]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    panels = [int(x) for x in _array(_xfconf("/panels")) if x.isdigit()] or [1]
    items = []
    for panel in panels:
        for pid in [int(x) for x in _array(_xfconf(f"/panels/panel-{panel}/plugin-ids")) if x.isdigit()]:
            if _xfconf(f"/plugins/plugin-{pid}").strip() != "launcher":
                continue
            found = _array(_xfconf(f"/plugins/plugin-{pid}/items"))
            if found:
                items.append((found[0], pid))
    if stamp is not None and items:
        try:
            sc.CONF_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
            tmp = sc.CONF_DIR / "panel-cache.json.tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump({"stamp": stamp, "items": items}, f)
            os.replace(tmp, cache_file)
        except OSError:
            pass
    return items


def _panel_launchers():
    """Panel launcherlari tartibida: (element nomi, .desktop yo'li yoki None). Har bir plagindan faqat birinchi element
    (panelda ko'rinadigan tugma); o'qib bo'lmaganlari ham o'z raqamini egallaydi (raqamlar panel bilan mos qolsin)."""
    return [(item, _resolve(item, pid)) for item, pid in _panel_items()]


def _missing(item):
    return {"name": f"topilmadi: {item}", "path": None, "keys": [], "missing": True}


def pins():
    """Win+1..9 ro'yxati: ~/.config/win-shortcuts/pins.conf (har qatorda .desktop fayl) yoki panel launcherlari."""
    cfg = sc.CONF_DIR / "pins.conf"
    entries = []
    if cfg.exists():
        for line in cfg.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                entries.append((line, _resolve(line)))
    else:
        entries = _panel_launchers()
    return [(_load_app(p) if p else None) or _missing(item) for item, p in entries][:9]


def _norm(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _name_match(a, b):
    """'telegram-desktop' ~ 'TelegramDesktop', 'libreoffice' ~ 'libreoffice-writer', 'chrome' ~ 'google-chrome-stable'."""
    if not a or not b:
        return False
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    return (len(short) >= 4 and long_.startswith(short)) or (len(short) >= 5 and short in long_)


_INTERP = re.compile(r"^(python[0-9.]*|sh|bash|dash|node|nodejs|perl|ruby|java)$")


def _proc_names(pid):
    """Oynaga tegishli jarayonning dastur nomlari (exe, argv[0], interpretator bo'lsa skript nomi)."""
    if not pid:
        return set()
    try:
        exe = os.path.basename(os.readlink(f"/proc/{pid}/exe"))
        argv = [a.decode("utf-8", "ignore") for a in Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0") if a]
    except OSError:
        return set()
    cands = [exe] + argv[:1]
    if argv and _INTERP.match(os.path.basename(argv[0])):
        cands += [a for a in argv[1:] if not a.startswith("-")][:1]
    return {_norm(os.path.basename(c)) for c in cands if c}


LEARN_TRIES = 24


def _load_learned():
    try:
        d = json.loads((sc.CONF_DIR / "learned.json").read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_learned(d):
    sc.CONF_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = sc.CONF_DIR / "learned.json.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(d, f)
    os.replace(tmp, sc.CONF_DIR / "learned.json")


def _matches(w, app, learned):
    keys = {_norm(k) for k in app["keys"] if _norm(k)}
    classes = {_norm(c) for c in w["classes"] if _norm(c)}
    if any(_name_match(c, k) for c in classes for k in keys):
        return True
    if classes & set(learned.get(app["path"], [])):
        return True  # shu dastur Win+N bilan ochilganda paydo bo'lgan oynalar
    return any(_name_match(p, k) for p in _proc_names(w.get("pid")) for k in keys)


def _slots():
    """Taskbar tartibi: avval mahkamlangan (pin) dasturlar, keyin ishlab turgan boshqa dasturlar (ochilish tartibida)."""
    learned = _load_learned()
    wins = _windows()
    groups = [{"app": a, "name": a["name"], "wins": [w for w in wins if _matches(w, a, learned)]} for a in pins()]
    used = {w["id"] for g in groups for w in g["wins"]}
    extra = {}
    for w in sorted((w for w in wins if w["id"] not in used), key=lambda w: w["order"]):
        cls = w["classes"][-1] if w["classes"] else hex(w["id"])
        extra.setdefault(_norm(cls) or hex(w["id"]), {"app": None, "name": cls, "wins": []})["wins"].append(w)
    visible = [w["id"] for w in wins if "HIDDEN" not in w["state"]]
    top = visible[-1] if visible else None  # stack tartibida eng yuqoridagi ochiq oyna
    return (groups + list(extra.values()))[:9], learned, top


def slot_report():
    lines = []
    slots, _, _ = _slots()
    for i, g in enumerate(slots, 1):
        tag = " (pin)" if g["app"] else ""
        if g["wins"]:
            st = ", ".join("minimize" if "HIDDEN" in w["state"] else "ochiq" for w in g["wins"])
            lines.append(f"{i}: {g['name']}{tag} - {len(g['wins'])} oyna [{st}]")
        else:
            lines.append(f"{i}: {g['name']}{tag} - " + ("O'QILMAGAN launcher" if g["app"] and g["app"].get("missing")
                                                    else f"yopiq (Win+{i} ochadi)"))
    return lines


def _launch(path):
    """Dasturni ishga tushiradi: avval GLib orqali, bo'lmasa .desktop dagi Exec buyrug'i bilan."""
    try:
        import gi
        from gi.repository import Gio
        info = Gio.DesktopAppInfo.new_from_filename(path)
        if info is not None and info.launch([], None):
            return
    except Exception:  # noqa: BLE001
        pass
    cp = configparser.RawConfigParser(strict=False, delimiters=("=",))
    cp.optionxform = str
    cp.read(path, encoding="utf-8")
    exec_ = cp.get("Desktop Entry", "Exec", fallback="")
    parts = [p for p in shlex.split(exec_) if not re.fullmatch(r"%[fFuUdDnNickvm]", p)]
    if not parts:
        raise RuntimeError(f"ishga tushirib bo'lmadi: {path}")
    _log(f"  GLib ishlamadi, to'g'ridan-to'g'ri: {parts}")
    subprocess.Popen(parts, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _learn(app, before):
    """Dastur ochilgach paydo bo'lgan oyna sinflarini eslab qolamiz: keyingi safar Exec nomidan qat'i nazar topiladi.
    Oyna paydo bo'lsa True, bo'lmasa (masalan, tray/fon dasturi) False qaytaradi."""
    for _ in range(LEARN_TRIES):
        time.sleep(0.25)
        new = [w for w in _windows() if w["id"] not in before]
        classes = sorted({_norm(c) for w in new for c in w["classes"] if len(_norm(c)) >= 3})
        if classes:
            learned = _load_learned()
            learned[app["path"]] = sorted(set(learned.get(app["path"], [])) | set(classes))
            _save_learned(learned)
            _log(f"  eslab qolindi: {app['name']} -> {classes}")
            return True
    return False


def _toggle(wins, top=None, active=_UNSET):
    visible = [w for w in wins if "HIDDEN" not in w["state"]]
    ids = {w["id"] for w in visible}
    if active is _UNSET:
        active = _active()
    # "joriy" oyna: faol oyna yoki (fokus qabul qilmaydigan vidjetlar uchun) eng yuqoridagi ochiq oyna
    current = active if active in ids else (top if top in ids else None)
    if current is not None:
        _log(f"  joriy oyna {hex(current)} minimize qilinadi")
        _xdotool("windowminimize", current)
    elif visible:
        _activate(visible[-1]["id"])  # ochiq, lekin orqada: oldinga chiqaramiz
    else:
        _activate(wins[-1]["id"])  # hammasi minimize: eng so'nggisini qaytaramiz


def _notify(text):
    if shutil.which("notify-send"):
        _try(["notify-send", "-a", "win-shortcuts", "-t", "3000", "Win Shortcuts", text])


def app(n):
    t0 = time.time()
    try:
        rc = _app(n)
    except Exception as e:  # noqa: BLE001
        _log("XATO:\n" + traceback.format_exc())
        _notify(f"Win+{n}: xato: {e}")
        return 1
    _log(f"  app {n}: {int((time.time() - t0) * 1000)} ms, natija={rc}")
    return rc


def _app(n):
    """Win+N = taskbar'ning N-elementi: yopiq bo'lsa ochadi, ochiq+faol bo'lsa minimize, minimize bo'lsa qaytaradi."""
    with open(_state_dir() / f"app{n}.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            _log(f"app {n}: oldingi bosish hali bajarilmoqda, o'tkazildi")
            return 0
        slots, _, top = _slots()
        if not 1 <= n <= len(slots):
            _log(f"app {n}: bunday raqamda element yo'q ({len(slots)} ta element bor)")
            _notify(f"Win+{n}: bunday element yo'q (hozir {len(slots)} ta element bor)")
            return 1
        g = slots[n - 1]
        act = _active()  # bir marta so'raymiz (oldin 3 marta xprop chaqirilardi)
        _log(f"app {n}: {g['name']}{' (pin)' if g['app'] else ''} faol={act and hex(act)} elementlar={len(slots)} oynalar="
             + str([(hex(w['id']), w['classes'], sorted(w['state'])) for w in g["wins"]]))
        if g["wins"]:
            _toggle(g["wins"], top, act)
        elif g["app"] and g["app"].get("missing"):
            _log(f"  {g['name']}: launcher fayli o'qilmadi, ochib bo'lmaydi")
            _notify(f"Win+{n}: {g['name']}")
            return 1
        elif g["app"] and "win-shortcuts" in g["app"]["keys"]:
            # tray (oynasiz) dastur: ishga tushirib bo'lmaydi, oyna ham yo'q
            # (panel launcher fayllari raqamli nomda bo'ladi, shuning uchun Exec dan olingan kalit bo'yicha aniqlanadi)
            _log("  Win Shortcuts: oynasiz tray dastur, ishga tushirilmadi")
            _notify(f"Win+{n}: Win Shortcuts oynasiz (tray) dastur: soat yonidagi belgisini bosing")
            return 0
        elif g["app"]:
            before = {w["id"] for w in _windows()}
            _log("  yopiq: ishga tushiriladi")
            _launch(g["app"]["path"])
            if not _learn(g["app"], before):
                _log(f"  {g['name']}: ishga tushdi, lekin oyna paydo bo'lmadi (fon yoki tray dastur bo'lishi mumkin)")
                _notify(f"Win+{n}: {g['name']} oyna ochmadi (fon yoki tray dastur bo'lishi mumkin)")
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
