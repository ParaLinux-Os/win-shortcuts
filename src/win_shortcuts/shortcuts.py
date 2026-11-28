"""Linux Mint (Cinnamon) klaviatura shortcutlarini Windows'ga o'xshatish.

Hammasi `gsettings` orqali bajariladi. Asl sozlamalar birinchi qo'llashda
zaxiraga olinadi va restore() bilan qaytariladi.
"""
import ast
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

CONF_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "win-shortcuts"
BACKUP = CONF_DIR / "backup.json"

LIST_SCHEMA = "org.cinnamon.desktop.keybindings"
CUSTOM_SCHEMA = "org.cinnamon.desktop.keybindings.custom-keybinding"
CUSTOM_PATH = "/org/cinnamon/desktop/keybindings/custom-keybindings/{}/"
PREFIX = "winsc-"
ID_RE = re.compile(r"^[A-Za-z0-9_.-]+$")

# Skanerlanadigan sxemalar (kalit nomi bo'yicha qidiriladi)
SCHEMAS = [
    "org.cinnamon.desktop.keybindings.wm",
    "org.cinnamon.desktop.keybindings.media-keys",
    "org.cinnamon.desktop.keybindings",
    "org.cinnamon.muffin.keybindings",
]

# Cinnamon'ning o'z kalitlari -> Windows tugmalari
TARGETS = {
    # oynalar
    "close": ["<Alt>F4"],
    "show-desktop": ["<Super>d"],
    "maximize": ["<Super>Up"],
    "unmaximize": ["<Super>Down"],
    "push-tile-left": ["<Super>Left"],
    "push-tile-right": ["<Super>Right"],
    "move-to-monitor-left": ["<Super><Shift>Left"],
    "move-to-monitor-right": ["<Super><Shift>Right"],
    "switch-to-workspace-left": ["<Control><Super>Left"],
    "switch-to-workspace-right": ["<Control><Super>Right"],
    "panel-run-dialog": ["<Alt>F2", "<Super>r"],
    "overview": ["<Super>Tab"],
    # tizim
    "home": ["<Super>e", "XF86Explorer"],
    "screensaver": ["<Super>l", "<Control><Alt>l", "XF86ScreenSaver"],
    "screenshot": ["Print"],
    "window-screenshot": ["<Alt>Print"],
    "area-screenshot-clip": ["<Super><Shift>s"],
}

# (id, nom, [ilova variantlari], tugmalar) — ilova o'rnatilgan bo'lsa qo'shiladi
CUSTOM = [
    ("taskmgr", "Task Manager", ["gnome-system-monitor"], ["<Control><Shift>Escape"]),
    ("settings", "Settings", ["cinnamon-settings"], ["<Super>i"]),
    ("project", "Display / Project", ["cinnamon-settings display"], ["<Super>p"]),
    ("sysinfo", "System info", ["cinnamon-settings info"], ["<Super>Pause"]),
    ("clipboard", "Clipboard history", ["copyq toggle"], ["<Super>v"]),
    ("emoji", "Emoji", ["emote", "gnome-characters", "gucharmap"], ["<Super>period"]),
]

_MOD = {"primary": "control", "ctrl": "control", "mod4": "super", "win": "super", "mod1": "alt"}


def norm(accel):
    """'<Shift><Super>S' va '<Super><Shift>s' bir xil bo'lishi uchun."""
    mods = sorted({_MOD.get(m.lower(), m.lower()) for m in re.findall(r"<([^>]+)>", accel)})
    key = re.sub(r"<[^>]+>", "", accel).strip().lower()
    return "+".join(mods + [key])


def gv_str(s):
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def gv_list(items):
    return "@as []" if not items else "[" + ", ".join(gv_str(i) for i in items) + "]"


def parse_as(text):
    text = text.strip()
    if text.startswith("@as"):
        text = text[3:].strip()
    if not text.startswith("["):
        return None
    try:
        val = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return None
    return val if isinstance(val, list) and all(isinstance(i, str) for i in val) else None


def gs(*args):
    r = subprocess.run(["gsettings", *args], capture_output=True, text=True, timeout=15)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "gsettings xatosi")
    return r.stdout.strip()


def snapshot():
    avail = set(gs("list-schemas").split())
    snap = {}
    for sch in SCHEMAS:
        if sch not in avail:
            continue
        for line in gs("list-recursively", sch).splitlines():
            parts = line.split(" ", 2)
            if len(parts) != 3 or parts[0] != sch or parts[1] == "custom-list":
                continue
            val = parse_as(parts[2])
            if val is not None:
                snap[(sch, parts[1])] = val
    return snap


def _custom_list():
    ids = parse_as(gs("get", LIST_SCHEMA, "custom-list")) or []
    return [i for i in ids if ID_RE.match(i)]


def _save_backup(snap, custom_list):
    CONF_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    data = {"keys": {f"{s}|{k}": v for (s, k), v in snap.items()}, "custom_list": custom_list}
    tmp = BACKUP.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.replace(tmp, BACKUP)


def _dedup(items):
    seen, out = set(), []
    for i in items:
        if norm(i) not in seen:
            seen.add(norm(i))
            out.append(i)
    return out


def apply_cinnamon():
    """Windows shortcutlarini o'rnatadi. Hisobot qatorlarini qaytaradi."""
    report = []
    snap = snapshot()
    before = _custom_list()
    if not BACKUP.exists():
        _save_backup(snap, before)

    by_name = {}
    for k in snap:
        by_name.setdefault(k[1], k)

    targets = {}
    for name, accels in TARGETS.items():
        k = by_name.get(name)
        if k is None:
            report.append(f"o'tkazildi (bu Mint versiyasida kalit yo'q): {name}")
        else:
            targets[k] = accels

    customs = []
    for cid, name, cmds, accels in CUSTOM:
        cmd = next((c for c in cmds if shutil.which(c.split()[0])), None)
        if cmd:
            customs.append((cid, name, cmd, accels))
        else:
            report.append(f"o'tkazildi (dastur o'rnatilmagan): {name} [{cmds[0].split()[0]}]")

    mine = {norm(a) for accels in list(targets.values()) + [c[3] for c in customs] for a in accels}

    changed = 0
    for k, cur in snap.items():
        rest = [a for a in cur if norm(a) not in mine]
        new = _dedup(list(targets[k]) + rest) if k in targets else rest
        if new != cur:
            gs("set", k[0], k[1], gv_list(new))
            changed += 1

    others = [c for c in before if not c.startswith(PREFIX)]
    for old in before:
        if old.startswith(PREFIX):
            gs("reset-recursively", f"{CUSTOM_SCHEMA}:{CUSTOM_PATH.format(old)}")
    ids = []
    for cid, name, cmd, accels in customs:
        sp = f"{CUSTOM_SCHEMA}:{CUSTOM_PATH.format(PREFIX + cid)}"
        gs("set", sp, "name", gv_str(name))
        gs("set", sp, "command", gv_str(cmd))
        gs("set", sp, "binding", gv_list(accels))
        ids.append(PREFIX + cid)
    gs("set", LIST_SCHEMA, "custom-list", gv_list(others + ids))

    report.insert(0, f"{changed} ta tizim kaliti, {len(ids)} ta maxsus shortcut yangilandi")
    return report


def restore_cinnamon():
    """Asl sozlamalarni qaytaradi."""
    if not BACKUP.exists():
        raise RuntimeError("zaxira topilmadi (shortcutlar hali qo'llanmagan)")
    data = json.loads(BACKUP.read_text())
    for key, val in data.get("keys", {}).items():
        sch, name = key.split("|", 1)
        if sch in SCHEMAS and isinstance(val, list):
            gs("set", sch, name, gv_list([str(v) for v in val]))
    for cid in _custom_list():
        if cid.startswith(PREFIX):
            gs("reset-recursively", f"{CUSTOM_SCHEMA}:{CUSTOM_PATH.format(cid)}")
    orig = [c for c in data.get("custom_list", []) if ID_RE.match(c)]
    gs("set", LIST_SCHEMA, "custom-list", gv_list(orig))
    BACKUP.unlink()
    return ["asl sozlamalar qaytarildi"]


def desktop():
    d = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
    if "XFCE" in d:
        return "xfce"
    if "CINNAMON" in d:
        return "cinnamon"
    raise RuntimeError(f"qo'llab-quvvatlanmaydigan desktop: {d or 'noma`lum'}")


def apply():
    if desktop() == "xfce":
        from . import xfce
        return xfce.apply()
    return apply_cinnamon()


def restore():
    if desktop() == "xfce":
        from . import xfce
        return xfce.restore()
    return restore_cinnamon()


def status():
    try:
        if desktop() == "xfce":
            from . import xfce
            return xfce.status()
    except RuntimeError as e:
        return [str(e)]
    return ["holatni ko'rsatish hozircha faqat Xfce uchun"]
