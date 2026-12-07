"""Panel launcherlari keshi va Win+N xabarlari (element yo'q / oyna ochilmadi / tray dastur)."""
import json
import os
import stat
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

# xfconf-query chaqiruvlarini sanaydigan soxta dastur
XFCONF = r'''#!/bin/sh
echo x >> "$FAKE_COUNT"
case "$4" in
  /panels) printf "Value is an array with 1 items:\n\n1\n";;
  /panels/panel-1/plugin-ids) printf "Value is an array with 2 items:\n\n2\n3\n";;
  /plugins/plugin-2) echo launcher;;
  /plugins/plugin-3) echo launcher;;
  /plugins/plugin-2/items) printf "Value is an array with 1 items:\n\nterm.desktop\n";;
  /plugins/plugin-3/items) printf "Value is an array with 1 items:\n\n1700000000.desktop\n";;
  *) exit 1;;
esac
'''
XPROP = r'''#!/usr/bin/env python3
import json, os, sys
db = json.load(open(os.environ["FAKE_XW"]))
a = sys.argv[1:]
if a[0] == "-root":
    p = a[1]
    if p == "_NET_CLIENT_LIST_STACKING":
        print("_NET_CLIENT_LIST_STACKING(WINDOW): window id # " + ", ".join(hex(i) for i in db["stack"]))
    elif p == "_NET_CLIENT_LIST":
        print("_NET_CLIENT_LIST(WINDOW): window id # " + ", ".join(hex(int(i)) for i in db["win"]))
    elif p == "_NET_ACTIVE_WINDOW":
        print("_NET_ACTIVE_WINDOW(WINDOW): window id # 0x0")
    elif p == "_NET_CURRENT_DESKTOP":
        print("_NET_CURRENT_DESKTOP(CARDINAL) = 0")
else:
    w = db["win"][str(int(a[1], 16))]
    for p in a[2:]:
        if p == "_NET_WM_STATE":
            print("_NET_WM_STATE(ATOM) = ")
        elif p == "WM_CLASS":
            print("WM_CLASS(STRING) = " + ", ".join('"%s"' % c for c in w["class"]))
'''


def script(path, body):
    open(path, "w").write(body)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)


def main():
    tmp = tempfile.mkdtemp()
    count, db_path = os.path.join(tmp, "count"), os.path.join(tmp, "xw.json")
    script(os.path.join(tmp, "xfconf-query"), XFCONF)
    script(os.path.join(tmp, "xprop"), XPROP)
    open(count, "w").write("")
    json.dump({"stack": [], "win": {}}, open(db_path, "w"))
    os.environ.update(PATH=tmp + os.pathsep + os.environ["PATH"], FAKE_COUNT=count, FAKE_XW=db_path,
                      XDG_RUNTIME_DIR=tmp, XDG_CONFIG_HOME=tmp, XDG_DATA_HOME=os.path.join(tmp, "data"),
                      XDG_DATA_DIRS=tmp + "/none")

    from win_shortcuts import windows
    windows.time.sleep = lambda *_: None
    windows.LEARN_TRIES = 1

    def calls():
        return len(open(count).read().split())

    # ---- kesh ----
    xml = os.path.join(tmp, "xfce4", "xfconf", "xfce-perchannel-xml")
    os.makedirs(xml)
    xml_file = os.path.join(xml, "xfce4-panel.xml")
    open(xml_file, "w").write("<channel/>")
    first = windows._panel_items()
    assert first == [("term.desktop", 2), ("1700000000.desktop", 3)], first
    n1 = calls()
    assert n1 > 0, "birinchi chaqiruv xfconf-query ishlatishi kerak"
    assert windows._panel_items() == first
    assert calls() == n1, "ikkinchi chaqiruv keshdan o'qilishi kerak (xfconf-query chaqirilmasligi kerak)"
    # panel fayli o'zgarsa kesh eskirgan hisoblanadi
    later = time.time() + 5
    os.utime(xml_file, (later, later))
    assert windows._panel_items() == first
    assert calls() > n1, "panel o'zgargach kesh yangilanishi kerak"
    # panel fayli bo'lmasa kesh ishlatilmaydi (har safar xfconf-query)
    os.remove(xml_file)
    n2 = calls()
    windows._panel_items()
    assert calls() > n2
    # buzilgan kesh fayli xato bermasligi kerak
    open(xml_file, "w").write("<channel/>")
    open(os.path.join(tmp, "win-shortcuts", "panel-cache.json"), "w").write("{buzuq")
    assert windows._panel_items() == first

    # ---- xabarlar ----
    msgs = []
    windows._notify = msgs.append
    launched = []
    windows._launch = launched.append
    apps = os.path.join(tmp, "apps")
    os.makedirs(apps)
    # Xfce paneli launcher fayllarini raqamli nom bilan saqlaydi (masalan 1700000000.desktop)
    for pid, fname, exe in ((2, "term.desktop", "term"), (3, "1700000000.desktop", "win-shortcuts")):
        d = os.path.join(tmp, "xfce4", "panel", f"launcher-{pid}")
        os.makedirs(d)
        open(os.path.join(d, fname), "w").write(f"[Desktop Entry]\nName=Win Shortcuts\nExec={exe}\n")
    json.dump({"stack": [], "win": {}}, open(db_path, "w"))
    assert windows.app(6) == 1 and any("bunday element yo'q" in m for m in msgs), msgs
    msgs.clear()
    assert windows.app(1) == 0 and launched, "yopiq dastur ishga tushishi kerak"
    assert any("oyna ochmadi" in m for m in msgs), msgs
    msgs.clear(); launched.clear()
    assert windows.app(2) == 0 and not launched, "tray dastur ishga tushirilmasligi kerak"
    assert any("tray" in m for m in msgs), msgs
    print("panel keshi va xabar testlari o'tdi")


if __name__ == "__main__":
    main()
