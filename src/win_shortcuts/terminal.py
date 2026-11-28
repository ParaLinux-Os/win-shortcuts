"""xfce4-terminal: Ctrl+V = qo'yish; belgilangan matn avtomatik clipboard'ga tushadi.

Ctrl+C odatiy holda dasturni TO'XTATISH bo'lib qoladi. Xohlansa `win-shortcuts terminal ctrl-c`
Ctrl+C ni nusxalashga o'tkazadi (u holda to'xtatish uchun Ctrl+C ishlamaydi!).
"""
import configparser
import io
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import shortcuts as sc

TERM_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "xfce4" / "terminal"
ACCELS = TERM_DIR / "accels.scm"
RC = TERM_DIR / "terminalrc"
BK = sc.CONF_DIR / "terminal-backup"
COPY = "<Actions>/terminal-window/copy"
PASTE = "<Actions>/terminal-window/paste"
HEADER = ["; xfce4-terminal GtkAccelMap rc-file         -*- scheme -*-",
          "; this file is an automated accelerator map dump", ";"]
LINE = re.compile(r'^\s*;?\s*\(gtk_accel_path "([^"]+)"\s+"([^"]*)"\)')


def _accels(text, wanted, drop_copy_ctrl_c):
    out = []
    for line in text.splitlines():
        m = LINE.match(line)
        if m and m.group(1) in wanted:
            continue
        if m and drop_copy_ctrl_c and m.group(1) == COPY and m.group(2) == "<Primary>c" and not line.lstrip().startswith(";"):
            continue
        out.append(line)
    if not out:
        out = list(HEADER)
    out += [f'(gtk_accel_path "{p}" "{a}")' for p, a in wanted.items()]
    return "\n".join(out) + "\n"


def _rc(text):
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    if text.strip():
        cp.read_string(text)
    if not cp.has_section("Configuration"):
        cp.add_section("Configuration")
    cp.set("Configuration", "MiscCopyOnSelect", "TRUE")
    buf = io.StringIO()
    cp.write(buf, space_around_delimiters=False)
    return buf.getvalue()


def _backup(f):
    BK.mkdir(parents=True, exist_ok=True, mode=0o700)
    kept, absent = BK / f.name, BK / (f.name + ".absent")
    if not kept.exists() and not absent.exists():
        if f.exists():
            shutil.copy2(f, kept)
        else:
            absent.touch()


def apply(copy_ctrl_c=False):
    TERM_DIR.mkdir(parents=True, exist_ok=True)
    for f in (ACCELS, RC):
        _backup(f)
    wanted = {PASTE: "<Primary>v"}
    if copy_ctrl_c:
        wanted[COPY] = "<Primary>c"
    ACCELS.write_text(_accels(ACCELS.read_text() if ACCELS.exists() else "", wanted, not copy_ctrl_c))
    RC.write_text(_rc(RC.read_text() if RC.exists() else ""))
    rep = ["terminal: Ctrl+V = qo'yish, belgilangan matn avtomatik nusxalanadi"
           + (", Ctrl+C = nusxalash (to'xtatish ishlamaydi!)" if copy_ctrl_c else ", Ctrl+C = to'xtatish")]
    if subprocess.run(["pgrep", "-x", "xfce4-terminal"], capture_output=True).returncode == 0:
        rep.append("terminal: ochiq terminallarni yoping va qayta oching (aks holda sozlama ustidan yoziladi)")
    return rep


def restore():
    for f in (ACCELS, RC):
        kept, absent = BK / f.name, BK / (f.name + ".absent")
        if kept.exists():
            shutil.copy2(kept, f)
        elif absent.exists() and f.exists():
            f.unlink()
    shutil.rmtree(BK, ignore_errors=True)
