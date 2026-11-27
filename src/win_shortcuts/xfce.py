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

# oyna menejeri (xfwm4) amallari
WM = {
    "<Super>Left": "tile_left_key",
    "<Super>Right": "tile_right_key",
    "<Super>Up": "maximize_window_key",
    "<Super>Down": "hide_window_key",
    "<Super>d": "show_desktop_key",
    "<Super><Control>Left": "left_workspace_key",
    "<Super><Control>Right": "right_workspace_key",
}

# (tugma, [dastur variantlari])
CMDS = [
    ("<Super>e", ["thunar"]),
    ("<Super>r", ["xfce4-appfinder -c"]),
    ("<Super>l", ["xflock4"]),
    ("<Super>p", ["xfce4-display-settings --minimal"]),
    ("<Super>i", ["xfce4-settings-manager"]),
    ("<Super><Shift>s", ["xfce4-screenshooter -r -c"]),
    ("<Super>v", ["copyq toggle", "xfce4-popup-clipman"]),
    ("<Super>period", ["emote", "gnome-characters", "gucharmap"]),
    ("<Primary><Shift>Escape", ["xfce4-taskmanager"]),
]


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

        want_cmd = {}
        for accel, cmds in CMDS:
            cmd = next((c for c in cmds if shutil.which(c.split()[0])), None)
            if cmd:
                want_cmd[accel] = cmd
            else:
                report.append(f"o'tkazildi (dastur o'rnatilmagan): {accel} [{cmds[0].split()[0]}]")

        menu_fix = bool(shutil.which("xcape") and shutil.which("xfce4-popup-whiskermenu"))
        if menu_fix:
            want_cmd["<Primary>Escape"] = "xfce4-popup-whiskermenu"
        else:
            report.append("xcape yoki whiskermenu yo'q: Win menyuni bosilishi bilan ochaveradi (sudo apt install xcape)")

        mine = {sc.norm(a) for a in list(WM) + list(want_cmd)}
        if menu_fix:
            mine.add(sc.norm("Super_L"))  # bosilishi bilan ochadigan bog'lamani olib tashlaymiz

        # to'qnashuvchi bog'lamalarni (ikkala daraxtda) olib tashlash
        for p in list(state):
            m = PROP_RE.match(p)
            if m and m.group(2) != "override" and sc.norm(m.group(2)) in mine:
                drop(p)

        for accel, action in WM.items():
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

    report.insert(0, f"{len(WM)} ta oyna va {len(want_cmd)} ta buyruq shortcuti o'rnatildi"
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
    for f in (BACKUP, MARKER):
        if f.exists():
            f.unlink()
    return ["asl sozlamalar qaytarildi"]
