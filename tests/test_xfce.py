"""Soxta xfconf-query bilan Xfce backend testi (foydalanuvchining haqiqiy ro'yxatiga o'xshash)."""
import json
import os
import stat
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

FAKE_XFCONF = r'''#!/usr/bin/env python3
import json, os, sys
P = os.environ["FAKE_XDB"]
db = json.load(open(P))
a = sys.argv[1:]
assert a[0] == "-c"
a = a[2:]
def opt(f):
    return a[a.index(f) + 1]
if "-lv" in a:
    for k, v in db.items():
        print(f"{k:<45} {v}")
elif "-r" in a:
    p = opt("-p")
    if p not in db:
        sys.stderr.write("Property does not exist\n"); sys.exit(1)
    del db[p]
elif "-s" in a:
    db[opt("-p")] = opt("-s")
json.dump(db, open(P, "w"))
'''

START = {
    "/commands/custom/override": "true",
    "/commands/custom/Super_L": "xfce4-popup-whiskermenu",
    "/commands/custom/<Super>e": "thunar",
    "/commands/custom/<Super>r": "xfce4-appfinder -c",
    "/commands/custom/<Super>r/startup-notify": "true",
    "/commands/custom/<Primary>Escape": "xfdesktop --menu",
    "/commands/custom/<Primary><Shift>Escape": "xfce4-taskmanager",
    "/xfwm4/custom/override": "true",
    "/xfwm4/custom/<Super>Left": "move_window_left_key",
    "/xfwm4/custom/<Control><Super>Left": "something_else_key",
    "/xfwm4/custom/<Alt><Control>Left": "left_workspace_key",
    "/providers": "<<UNSUPPORTED>>",
}
# override yo'q, faqat standart bog'lamalar
START_DEFAULT_ONLY = {
    "/commands/default/<Super>e": "thunar",
    "/commands/default/Super_L": "xfce4-popup-whiskermenu",
    "/commands/default/<Primary>Escape": "xfdesktop --menu",
    "/xfwm4/default/<Alt>F4": "close_window_key",
}


def run(db_path, start, check):
    from win_shortcuts import shortcuts, xfce

    json.dump(start, open(db_path, "w"))
    shortcuts.apply()
    check(json.load(open(db_path)))
    shortcuts.apply()  # qayta qo'llash zaxirani buzmasligi kerak
    shortcuts.restore()
    assert json.load(open(db_path)) == start, "restore asl holatni qaytarmadi"
    assert not xfce.BACKUP.exists() and not xfce.MARKER.exists()


def main():
    tmp = tempfile.mkdtemp()
    for name, body in {"xfconf-query": FAKE_XFCONF}.items():
        p = os.path.join(tmp, name)
        open(p, "w").write(body)
    for name in ("thunar", "xflock4", "xfce4-appfinder", "xfce4-display-settings", "xfce4-settings-manager",
                 "xfce4-screenshooter", "xfce4-taskmanager", "xfce4-popup-whiskermenu", "copyq", "xcape", "pkill",
                 "xprop", "xdotool", "xwininfo", "wmctrl"):
        open(os.path.join(tmp, name), "w").write("#!/bin/sh\nexit 0\n")
    for name in os.listdir(tmp):
        p = os.path.join(tmp, name)
        os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)
    db = os.path.join(tmp, "xdb.json")
    import shutil
    for tool in ("python3", "pgrep"):  # sistema xprop/xdotool'lari sinovga aralashmasligi uchun PATH faqat tmp
        os.symlink(shutil.which(tool), os.path.join(tmp, tool))
    os.environ.update(XDG_CURRENT_DESKTOP="XFCE", FAKE_XDB=db, XDG_CONFIG_HOME=tmp, PATH=tmp)

    def check1(d):
        assert d["/commands/custom/<Super>l"] == "xflock4"
        assert d["/commands/custom/<Super><Shift>s"] == "xfce4-screenshooter -r -c"
        assert d["/commands/custom/<Super>v"] == "copyq toggle"
        assert "/commands/custom/Super_L" not in d, "Super_L bog'lamasi qolib ketdi"
        assert d["/commands/custom/<Primary>Escape"] == "xfce4-popup-whiskermenu"
        assert d["/commands/custom/<Super>Left"] == "win-shortcuts snap left"
        assert d["/commands/custom/<Super>Up"] == "win-shortcuts snap up"
        assert "/xfwm4/custom/<Super>Left" not in d, "xfwm4 bog'lamasi qolib ketdi"
        assert d["/commands/custom/<Super>Down"] == "win-shortcuts snap down"
        assert d["/commands/custom/<Super>d"] == "win-shortcuts show-desktop"
        assert d["/commands/custom/<Super>1"] == "win-shortcuts app 1" and d["/commands/custom/<Super>9"] == "win-shortcuts app 9"
        assert "/xfwm4/custom/<Super>d" not in d and "/xfwm4/custom/<Super>Down" not in d
        assert d["/xfwm4/custom/<Super><Control>Left"] == "left_workspace_key"
        assert "/xfwm4/custom/<Control><Super>Left" not in d, "to'qnashuv olib tashlanmadi"
        assert d["/xfwm4/custom/<Alt><Control>Left"] == "left_workspace_key"
        assert d["/providers"] == "<<UNSUPPORTED>>"

    def check2(d):
        assert d["/commands/custom/override"] == "true" and d["/xfwm4/custom/override"] == "true"
        assert d["/xfwm4/custom/<Alt>F4"] == "close_window_key", "standart bog'lama ko'chirilmadi"
        assert "/commands/custom/Super_L" not in d
        assert d["/commands/custom/<Super>d"] == "win-shortcuts show-desktop"

    def check3(d):  # wmctrl/xdotool yo'q: xfwm4 zaxira varianti
        assert d["/xfwm4/custom/<Super>d"] == "show_desktop_key"
        assert d["/xfwm4/custom/<Super>Down"] == "hide_window_key"
        assert d["/xfwm4/custom/<Super>Left"] == "tile_left_key"

    run(db, START, check1)
    run(db, START_DEFAULT_ONLY, check2)
    for name in ("xprop", "xdotool"):
        os.unlink(os.path.join(tmp, name))
    run(db, START, check3)

    # status() hamma narsani hisobot qilishi kerak
    from win_shortcuts import shortcuts
    json.dump(START, open(db, "w"))
    rep = "\n".join(shortcuts.status())
    assert "YOQ" in rep and "sudo apt install xdotool" in rep, rep

    # terminal
    from win_shortcuts import terminal
    os.makedirs(terminal.TERM_DIR, exist_ok=True)
    acc0 = ('; xfce4-terminal GtkAccelMap rc-file         -*- scheme -*-\n'
            '; (gtk_accel_path "<Actions>/terminal-window/copy" "<Primary><Shift>c")\n'
            '; (gtk_accel_path "<Actions>/terminal-window/paste" "<Primary><Shift>v")\n'
            '(gtk_accel_path "<Actions>/terminal-window/new-tab" "<Primary>t")\n')
    rc0 = "[Configuration]\nFontName=Mono 12\nMiscCopyOnSelect=FALSE\n"
    terminal.ACCELS.write_text(acc0)
    terminal.RC.write_text(rc0)
    terminal.apply()
    a = terminal.ACCELS.read_text()
    assert '"<Actions>/terminal-window/paste" "<Primary>v"' in a and "new-tab" in a
    assert "<Primary>c" not in a
    assert "MiscCopyOnSelect=TRUE" in terminal.RC.read_text() and "FontName=Mono 12" in terminal.RC.read_text()
    terminal.apply(copy_ctrl_c=True)
    assert '"<Actions>/terminal-window/copy" "<Primary>c"' in terminal.ACCELS.read_text()
    terminal.apply()  # xavfsiz rejimga qaytish Ctrl+C ni olib tashlashi kerak
    assert '"<Primary>c"' not in terminal.ACCELS.read_text()
    terminal.restore()
    assert terminal.ACCELS.read_text() == acc0 and terminal.RC.read_text() == rc0
    print("xfce testlari o'tdi")


if __name__ == "__main__":
    main()
