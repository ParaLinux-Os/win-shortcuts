"""Xfce backend: xfconf-query orqali (xfce4-keyboard-shortcuts kanali).

Har bir o'zgartirilgan xususiyatning asl qiymati zaxiraga olinadi; restore() hammasini qaytaradi.
Win tugmasi "qo'yib yuborilganda" menyu ochishi uchun xcape ishlatiladi:
yakka Win -> Ctrl+Esc -> Whisker menyusi.
"""
import json
import os
import re
import shutil
import subprocess

from . import shortcuts as sc

CHANNEL = "xfce4-keyboard-shortcuts"
BACKUP = sc.CONF_DIR / "backup-xfce.json"
MARKER = sc.CONF_DIR / "xfce-applied"
XCAPE = ["xcape", "-t", "500", "-e", "Super_L=Control_L|Escape;Super_R=Control_L|Escape"]
XCAPE_PATTERN = "^xcape -t 500 -e Super_L"
PROP_RE = re.compile(r"^/(commands|xfwm4)/custom/([^/]+)(/.*)?$")

# oyna menejeri (xfwm4) amallari. Win+D va Win+Down odatda wmctrl/xdotool orqali (quyida _plan),
# bular faqat zaxira variant.
WM = {
    "<Super>Left": "tile_left_key",
    "<Super>Right": "tile_right_key",
    "<Super>Up": "maximize_window_key",
    "<Super>Down": "hide_window_key",
    "<Super>d": "show_desktop_key",
    "<Super><Control>Left": "left_workspace_key",
    "<Super><Control>Right": "right_workspace_key",
    # Windows: Win+Alt+Up/Down (yuqori/pastki yarmi), Win+Ctrl+D (yangi ish stoli)
    "<Super><Alt>Up": "tile_up_key",
    "<Super><Alt>Down": "tile_down_key",
    "<Super><Control>d": "add_workspace_key",
}

# (tugma, [dastur variantlari])
CMDS = [
    ("<Super>e", ["thunar"]),
    ("<Super>r", ["xfce4-appfinder -c"]),
    ("<Super>l", ["xflock4"]),
    ("<Super>p", ["xfce4-display-settings --minimal"]),
    ("<Super>i", ["xfce4-settings-manager"]),
    ("<Super>u", ["xfce4-accessibility-settings"]),
    ("<Super>Pause", ["xfce4-about", "xfce4-settings-manager"]),
    ("<Super>s", ["xfce4-appfinder"]),
    ("<Super>q", ["xfce4-appfinder"]),
    # Skrinshot (Windows kabi, dialog so'ramaydi):
    #   Print = butun ekran -> clipboard; Win+Shift+S = maydon tanlab -> clipboard;
    #   Alt+Shift+S va Alt+Print = faol oyna -> clipboard; Win+Print = butun ekran -> Pictures/Screenshots
    ("<Super><Shift>s", ["xfce4-screenshooter -r -c"]),
    ("Print", ["xfce4-screenshooter -f -c"]),
    ("<Alt><Shift>s", ["xfce4-screenshooter -w -c"]),
    ("<Alt>Print", ["xfce4-screenshooter -w -c"]),
    ("<Super>Print", ["sh -c 'mkdir -p \"$HOME/Pictures/Screenshots\" && xfce4-screenshooter -f -s \"$HOME/Pictures/Screenshots\"'"]),
    ("<Super>v", ["copyq toggle", "xfce4-popup-clipman"]),
    ("<Super>period", ["emote", "gnome-characters", "gucharmap"]),
    ("<Super>semicolon", ["emote", "gnome-characters", "gucharmap"]),
    ("<Primary><Shift>Escape", ["xfce4-taskmanager"]),
    # ovoz va mikrofon
    ("<Super><Control>v", ["pavucontrol"]),
    ("<Super><Alt>k", ["pactl set-source-mute @DEFAULT_SOURCE@ toggle"]),
    # oynalarni yig'ish/tiklash va kattalashtirish (wmctrl orqali)
    ("<Super>m", ["wmctrl -k on"]),
    ("<Super><Shift>m", ["wmctrl -k off"]),
    ("<Super><Shift>Up", ["wmctrl -r :ACTIVE: -b add,maximized_vert"]),
    ("<Super><Shift>Down", ["wmctrl -r :ACTIVE: -b remove,maximized_vert,maximized_horz"]),
]


def _human(accel):
    for a, b in (("<Super>", "Win+"), ("<Primary>", "Ctrl+"), ("<Control>", "Ctrl+"),
                 ("<Shift>", "Shift+"), ("<Alt>", "Alt+")):
        accel = accel.replace(a, b)
    return accel


def _plan():
    """Nima o'rnatilishini hisoblaydi: (xfwm4 amallari, buyruqlar, menyu tuzatishi, izohlar)."""
    notes = []
    wm = dict(WM)
    cmds = {}
    have_x = bool(shutil.which("xdotool") and shutil.which("xprop"))
    if have_x:
        cmds["<Super>d"] = "win-shortcuts show-desktop"
        wm.pop("<Super>d")
        for n in range(1, 10):
            cmds[f"<Super>{n}"] = f"win-shortcuts app {n}"
    else:
        notes.append("Win+D va Win+1..9 uchun xdotool va xprop kerak (sudo apt install xdotool x11-utils)")
    if shutil.which("xdotool"):
        cmds["<Super>Down"] = "win-shortcuts minimize"
        wm.pop("<Super>Down")
    else:
        notes.append("Win+Down uchun xdotool kerak (sudo apt install xdotool)")
    if have_x and shutil.which("xwininfo") and shutil.which("wmctrl"):
        for key in ("Up", "Down", "Left", "Right"):
            cmds[f"<Super>{key}"] = f"win-shortcuts snap {key.lower()}"
            wm.pop(f"<Super>{key}", None)
    else:
        notes.append("Win+strelkalar zaxira (xfwm4) rejimida; to'liq snap uchun: sudo apt install wmctrl xdotool x11-utils")
    for accel, variants in CMDS:
        cmd = next((c for c in variants if shutil.which(c.split()[0])), None)
        if cmd:
            cmds[accel] = cmd
        else:
            notes.append(f"{_human(accel)}: dastur o'rnatilmagan [{variants[0].split()[0]}] (sudo apt install {variants[0].split()[0]})")
    menu_fix = bool(shutil.which("xcape") and shutil.which("xfce4-popup-whiskermenu"))
    if menu_fix:
        cmds["<Primary>Escape"] = "xfce4-popup-whiskermenu"
    else:
        notes.append("xcape yoki whiskermenu yo'q: Win menyuni bosilishi bilan ochaveradi (sudo apt install xcape)")
    return wm, cmds, menu_fix, notes


def minimize():
    subprocess.run(["xdotool", "getactivewindow", "windowminimize"], timeout=5)


def status():
    """Hozirgi holat: har bir kutilgan shortcut o'rnatilganmi."""
    if not shutil.which("xfconf-query"):
        return ["xfconf-query topilmadi"]
    state = listing()
    wm, cmds, menu_fix, notes = _plan()
    out = [f"Qo'llangan: {'ha' if BACKUP.exists() else 'YOQ (tray -> Windows shortcutlarini qo`llash)'}"]
    for tree, items in (("xfwm4", wm), ("commands", cmds)):
        for accel, want in items.items():
            got = state.get(f"/{tree}/custom/{accel}")
            out.append(("OK   " if got == want else "YOQ  ") + f"{_human(accel)} -> {want}" + ("" if got == want else f"  (hozir: {got})"))
    if menu_fix:
        r = subprocess.run(["pgrep", "-u", str(os.getuid()), "-f", XCAPE_PATTERN], capture_output=True)
        out.append(("OK   " if r.returncode == 0 else "YOQ  ") + "xcape ishlayapti (Win qo'yib yuborilganda menyu)")
        out.append(("OK   " if "/commands/custom/Super_L" not in state else "YOQ  ") + "eski Super_L bog'lamasi olib tashlangan")
    try:
        from . import windows
        lines = windows.slot_report()
    except Exception:  # noqa: BLE001
        lines = []
    out += ["Win+" + line for line in lines]
    out += ["-- " + n for n in notes]
    return out


def xq(*args):
    r = subprocess.run(["xfconf-query", "-c", CHANNEL, *args], capture_output=True, text=True, timeout=15)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "xfconf-query xatosi")
    return r.stdout


def listing():
    out = {}
    for line in xq("-lv").splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2 and "UNSUPPORTED" not in parts[1]:
            out[parts[0]] = parts[1].strip()
    return out


def _typ(prop, val):
    return "bool" if val in ("true", "false") and prop.endswith(("/startup-notify", "/override")) else "string"


def _load():
    try:
        return json.loads(BACKUP.read_text()).get("orig", {})
    except (OSError, ValueError):
        return {}


def _save(orig):
    if not orig:
        return
    sc.CONF_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = BACKUP.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"orig": orig}, f)
    os.replace(tmp, BACKUP)


def stop_xcape():
    subprocess.run(["pkill", "-u", str(os.getuid()), "-f", XCAPE_PATTERN], capture_output=True)


def start_xcape():
    stop_xcape()
    try:
        subprocess.run(XCAPE, capture_output=True, timeout=10)  # xcape o'zi fonga o'tadi
    except (OSError, subprocess.SubprocessError):
        pass


def apply():
    if not shutil.which("xfconf-query"):
        raise RuntimeError("xfconf-query topilmadi")
    report = []
    state = listing()
    orig = _load()

    def remember(p):
        orig.setdefault(p, state.get(p))

    def put(p, v):
        remember(p)
        xq("--create", "-t", _typ(p, v), "-s", v, "-p", p)
        state[p] = v

    def drop(p):
        remember(p)
        xq("-r", "-p", p)
        state.pop(p, None)

    try:
        # Eski v1.0.0 Cinnamon sozlamalari (noto'g'ri desktop uchun) qolgan bo'lsa, qaytaramiz
        if sc.BACKUP.exists():
            try:
                sc.restore_cinnamon()
            except Exception:  # noqa: BLE001
                pass

        # Standart bog'lamalarni "custom" ga ko'chirib, override yoqamiz (Xfce UI ham shunday qiladi)
        for tree in ("commands", "xfwm4"):
            ov = f"/{tree}/custom/override"
            if state.get(ov) != "true":
                for p, v in list(state.items()):
                    if p.startswith(f"/{tree}/default/"):
                        t = p.replace("/default/", "/custom/", 1)
                        if t not in state:
                            put(t, v)
                put(ov, "true")

        wm, want_cmd, menu_fix, notes = _plan()
        report.extend(notes)

        mine = {sc.norm(a) for a in list(wm) + list(want_cmd)}
        if menu_fix:
            mine.add(sc.norm("Super_L"))  # bosilishi bilan ochadigan bog'lamani olib tashlaymiz

        # to'qnashuvchi bog'lamalarni (ikkala daraxtda) olib tashlash
        for p in list(state):
            m = PROP_RE.match(p)
            if m and m.group(2) != "override" and sc.norm(m.group(2)) in mine:
                drop(p)

        for accel, action in wm.items():
            put(f"/xfwm4/custom/{accel}", action)
        for accel, cmd in want_cmd.items():
            put(f"/commands/custom/{accel}", cmd)

        sc.CONF_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
        if menu_fix:
            MARKER.touch()
            start_xcape()
        elif MARKER.exists():
            MARKER.unlink()
    finally:
        _save(orig)

    try:
        from . import terminal
        report.extend(terminal.apply())
    except Exception as e:  # noqa: BLE001
        report.append(f"terminal sozlanmadi: {e}")
    report.insert(0, f"{len(wm)} ta oyna va {len(want_cmd)} ta buyruq shortcuti o'rnatildi"
                  + ("; Win endi qo'yib yuborilganda menyu ochadi" if menu_fix else ""))
    return report


def restore():
    orig = _load()
    if not orig:
        raise RuntimeError("zaxira topilmadi (shortcutlar hali qo'llanmagan)")
    for p, v in orig.items():
        try:
            if v is None:
                xq("-r", "-p", p)
            else:
                xq("--create", "-t", _typ(p, v), "-s", v, "-p", p)
        except RuntimeError:
            pass
    stop_xcape()
    try:
        from . import terminal
        terminal.restore()
    except Exception:  # noqa: BLE001
        pass
    for f in (BACKUP, MARKER):
        if f.exists():
            f.unlink()
    return ["asl sozlamalar qaytarildi"]
