"""Soxta gsettings bilan apply/restore va yangilanish yordamchilarini tekshiradi."""
import json
import os
import stat
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

FAKE = r'''#!/usr/bin/env python3
import ast, json, os, sys
P = os.environ["FAKE_DB"]
db = json.load(open(P))
a = sys.argv[1:]
def fmt(v):
    return "@as []" if v == [] else repr(v)
if a[0] == "list-schemas":
    print("\n".join(sorted({k.split("|")[0].split(":")[0] for k in db})))
elif a[0] == "list-recursively":
    for k, v in db.items():
        s, key = k.split("|")
        if s == a[1]:
            print(s, key, fmt(v))
elif a[0] == "get":
    print(fmt(db.get(a[1] + "|" + a[2], [])))
elif a[0] == "set":
    v = a[3]
    v = v[3:].strip() if v.startswith("@as") else v
    db[a[1] + "|" + a[2]] = ast.literal_eval(v)
elif a[0] == "reset-recursively":
    for k in list(db):
        if k.startswith(a[1] + "|"):
            del db[k]
json.dump(db, open(P, "w"))
'''

W = "org.cinnamon.desktop.keybindings.wm"
M = "org.cinnamon.desktop.keybindings.media-keys"
L = "org.cinnamon.desktop.keybindings"
START = {
    f"{W}|close": ["<Alt>F4"],
    f"{W}|show-desktop": ["<Control><Alt>d"],
    f"{W}|push-tile-left": ["<Super>Left"],
    f"{W}|switch-to-workspace-left": ["<Control><Alt>Left", "<Super>Left"],  # Super+Left to'qnashuvi
    f"{M}|home": ["XF86Explorer"],
    f"{M}|screensaver": ["<Control><Alt>l"],
    f"{M}|area-screenshot-clip": ["<Control><Shift>Print"],
    f"{L}|custom-list": ["mine"],
    f"{L}|looking-glass-keybinding": ["<Alt>F2"],  # <Alt>F2 ni panel-run-dialog ham oladi
}


def main():
    tmp = tempfile.mkdtemp()
    fake = os.path.join(tmp, "gsettings")
    open(fake, "w").write(FAKE)
    os.chmod(fake, os.stat(fake).st_mode | stat.S_IXUSR)
    db = os.path.join(tmp, "db.json")
    json.dump(START, open(db, "w"))
    os.environ.update(XDG_CURRENT_DESKTOP="X-Cinnamon", FAKE_DB=db, PATH=tmp + os.pathsep + os.environ["PATH"], XDG_CONFIG_HOME=tmp)

    from win_shortcuts import shortcuts, updater

    assert shortcuts.norm("<Shift><Super>S") == shortcuts.norm("<Super><Shift>s")
    assert updater.vtuple("1.10.0") > updater.vtuple("1.9.9")
    assert updater.vtuple("garbage") == (0, 0, 0)

    shortcuts.apply()
    cur = json.load(open(db))
    assert "<Super>d" in cur[f"{W}|show-desktop"]
    assert "<Super>e" in cur[f"{M}|home"] and "XF86Explorer" in cur[f"{M}|home"]
    assert "<Super>l" in cur[f"{M}|screensaver"]
    assert "<Super><Shift>s" in cur[f"{M}|area-screenshot-clip"]
    assert "<Super>Left" not in cur[f"{W}|switch-to-workspace-left"], "to'qnashuv olib tashlanmadi"
    assert "mine" in cur[f"{L}|custom-list"]
    assert os.path.exists(shortcuts.BACKUP)

    shortcuts.apply()  # ikkinchi marta — zaxira asl holatda qolishi kerak
    shortcuts.restore()
    after = json.load(open(db))
    for k, v in START.items():
        assert after[k] == v, (k, after[k], v)
    assert not os.path.exists(shortcuts.BACKUP)

    # yangilanish: begona host rad etilishi kerak
    for bad in ("http://github.com/x", "https://evil.example/x"):
        try:
            updater._check_url(bad)
        except RuntimeError:
            continue
        raise AssertionError("begona manzil o'tib ketdi: " + bad)
    print("barcha testlar o'tdi")


if __name__ == "__main__":
    main()
