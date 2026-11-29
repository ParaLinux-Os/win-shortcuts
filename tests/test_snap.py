"""Win+strelkalar holat mashinasi: step() jadvali va soxta oyna menejeri ustida to'liq zanjir."""
import json
import os
import stat
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

# Soxta WM modeli: tashqi ramka = (fx, fy, cw+4, ch+26); wmctrl -e x,y,w,h -> ramka (x,y), mijoz o'lchami (w,h)
XPROP = r'''#!/usr/bin/env python3
import json, os, sys
db = json.load(open(os.environ["FAKE_XW"]))
a = sys.argv[1:]
if a[0] == "-root":
    p = a[1]
    if p == "_NET_CLIENT_LIST_STACKING":
        print("_NET_CLIENT_LIST_STACKING(WINDOW): window id # " + ", ".join(hex(i) for i in db["stack"]))
    elif p == "_NET_ACTIVE_WINDOW":
        print("_NET_ACTIVE_WINDOW(WINDOW): window id # " + hex(db["active"]))
    elif p == "_NET_CURRENT_DESKTOP":
        print("_NET_CURRENT_DESKTOP(CARDINAL) = 0")
    elif p == "_NET_WORKAREA":
        print("_NET_WORKAREA(CARDINAL) = 0, 0, 1920, 1040")
else:
    w = db["win"][str(int(a[1], 16))]
    for p in a[2:]:
        if p == "_NET_WM_STATE":
            if w.get("unmax_pending"):
                w["unmax_pending"] -= 1
                if w["unmax_pending"] == 0:  # WM maximize'ni asinxron olib tashlab, ESKI joyni qaytaradi
                    w["state"] = [s for s in w["state"] if not s.startswith("MAXIMIZED")]
                    w["fx"], w["fy"], w["cw"], w["ch"] = w["old"]
                json.dump(db, open(os.environ["FAKE_XW"], "w"))
            print("_NET_WM_STATE(ATOM) = " + ", ".join("_NET_WM_STATE_" + s for s in w["state"]))
        elif p == "_NET_WM_WINDOW_TYPE":
            print("_NET_WM_WINDOW_TYPE(ATOM) = _NET_WM_WINDOW_TYPE_NORMAL")
        elif p == "_NET_WM_DESKTOP":
            print("_NET_WM_DESKTOP(CARDINAL) = 0")
        elif p == "_NET_FRAME_EXTENTS":
            print("_NET_FRAME_EXTENTS(CARDINAL) = 2, 2, 24, 2")
        elif p == "WM_CLASS":
            print('WM_CLASS(STRING) = "app", "App"')
'''
XWININFO = r'''#!/usr/bin/env python3
import json, os, sys
db = json.load(open(os.environ["FAKE_XW"]))
w = db["win"][str(int(sys.argv[2], 16))]
if w.get("pend"):
    if w["pend_lag"] > 0:
        w["pend_lag"] -= 1
    else:
        w["fx"], w["fy"], w["cw"], w["ch"] = w.pop("pend"); w.pop("pend_lag")
        if os.environ.get("FAKE_INC"):
            ix, iy = (int(v) for v in os.environ["FAKE_INC"].split(","))
            w["cw"] -= w["cw"] % ix; w["ch"] -= w["ch"] % iy
    out = dict(w)
    json.dump(db, open(os.environ["FAKE_XW"], "w"))
# haqiqiy xwininfo -id kabi: MIJOZ maydoni (ramka chegara 2, sarlavha 24)
print(f"  Absolute upper-left X:  {w['fx'] + 2}\n  Absolute upper-left Y:  {w['fy'] + 24}")
print(f"  Relative upper-left X:  2\n  Relative upper-left Y:  24")
print(f"  Width: {w['cw']}\n  Height: {w['ch']}\n  Border width: 0")
'''
WMCTRL = r'''#!/usr/bin/env python3
import json, os, sys
P = os.environ["FAKE_XW"]
db = json.load(open(P))
a = sys.argv[1:]  # -i -r ID (-b op,flags | -e g,x,y,w,h)
w = db["win"][str(int(a[2], 16))]
flagged = any(s.startswith("MAXIMIZED") for s in w["state"])
if a[3] == "-b":
    op = a[4].split(",")[0]
    if op == "add" and not flagged:
        w["old"] = [w["fx"], w["fy"], w["cw"], w["ch"]]
        w["state"] += ["MAXIMIZED_VERT", "MAXIMIZED_HORZ"]
        w["fx"], w["fy"], w["cw"], w["ch"] = 0, 0, 1916, 1014
    elif op == "remove" and flagged:
        w["unmax_pending"] = 2
elif a[3] == "-e" and not flagged:
    g, x, y, cw, ch = (int(v) for v in a[4].split(","))
    w["pend"], w["pend_lag"] = [x, y, cw, ch], 2
json.dump(db, open(P, "w"))
'''
XDOTOOL = r'''#!/usr/bin/env python3
import json, os, sys
P = os.environ["FAKE_XW"]
db = json.load(open(P))
a = sys.argv[1:]
if a[0] == "windowminimize":
    w = db["win"][a[1]]
    if "HIDDEN" not in w["state"]:
        w["state"].append("HIDDEN")
json.dump(db, open(P, "w"))
'''
XRANDR = '#!/bin/sh\necho "Screen 0: minimum 8 x 8"\necho "HDMI-1 connected primary 1920x1080+0+0 (normal left inverted) 527mm x 296mm"\n'


def script(path, body):
    open(path, "w").write(body)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)


def main():
    tmp = tempfile.mkdtemp()
    db_path = os.path.join(tmp, "xw.json")
    for n, b in (("xprop", XPROP), ("xwininfo", XWININFO), ("wmctrl", WMCTRL), ("xdotool", XDOTOOL), ("xrandr", XRANDR)):
        script(os.path.join(tmp, n), b)
    os.environ.update(PATH=tmp + os.pathsep + os.environ["PATH"], FAKE_XW=db_path,
                      XDG_RUNTIME_DIR=tmp, XDG_CONFIG_HOME=tmp)
    from win_shortcuts import windows

    # ---- jadval ----
    S = windows.step
    assert S("N", "up") == ("F", "T") and S("N", "down") == ("F", "B")
    assert S("N", "left") == ("L", "F") and S("N", "right") == ("R", "F")
    assert S(("F", "T"), "up") == "M" and S(("F", "B"), "down") == "MIN"
    assert S(("F", "T"), "left") == ("L", "T") and S(("F", "B"), "right") == ("R", "B")
    assert S(("F", "T"), "down") == "N" and S(("F", "B"), "up") == "N"
    assert S(("L", "T"), "right") == ("F", "T") and S(("L", "B"), "up") == ("L", "F")
    assert S(("L", "F"), "left") == ("L", "F") and S(("R", "F"), "left") == "N"
    assert S("M", "down") == "N" and S("M", "up") == "M" and S("M", "left") == ("L", "F")

    # ---- zanjir ----
    def save(d):
        json.dump(d, open(db_path, "w"))

    def outer():
        w = json.load(open(db_path))["win"]["1"]
        return (w["fx"], w["fy"], w["cw"] + 4, w["ch"] + 26), w["state"]

    def press(key):
        assert windows.snap(key) == 0
        return outer()

    def near(a, b):
        return all(abs(x - y) <= 1 for x, y in zip(a, b))

    # --- maximize holatidan boshlash: WM maximize'ni kechikib olib tashlab, eski joyni qaytaradi ---
    save({"stack": [1], "active": 1, "win": {"1": {
        "state": ["MAXIMIZED_VERT", "MAXIMIZED_HORZ"], "fx": 0, "fy": 0, "cw": 1916, "ch": 1014, "old": [10, 40, 500, 300]}}})
    r, st = press("up")
    assert "MAXIMIZED_VERT" in st, "maximize'da Up hech narsa qilmasligi kerak"
    r, st = press("right")
    assert near(r, (960, 0, 960, 1040)) and "MAXIMIZED_VERT" not in st, r  # o'ng yarim (chapga ketmasligi kerak!)
    r, st = press("left")
    assert near(r, (384, 208, 1152, 624)), r            # oddiy holat (asl joy noma'lum -> markazda)
    r, st = press("left")
    assert near(r, (0, 0, 960, 1040)), r                # chap yarim
    save({"stack": [1], "active": 1, "win": {
        "1": {"state": ["MAXIMIZED_VERT", "MAXIMIZED_HORZ"], "fx": 0, "fy": 0, "cw": 1916, "ch": 1014, "old": [10, 40, 500, 300]}}})
    os.remove(os.path.join(tmp, "win-shortcuts", "snap.json"))  # boshqa oyna: eslab qolingan joy yo'q
    r, st = press("down")                               # maximize'dan Down -> oddiy holat (WM eski joyi)
    assert "MAXIMIZED_VERT" not in st and near(r, (10, 40, 504, 326)), (r, st)

    ORIG = (300, 200, 804, 626)
    save({"stack": [1], "active": 1, "win": {"1": {"state": [], "fx": 300, "fy": 200, "cw": 800, "ch": 600}}})
    WA = (0, 0, 1920, 1040)

    r, st = press("up")
    assert near(r, (0, 0, 1920, 520)), r               # tepa yarmi
    r, st = press("up")
    assert "MAXIMIZED_VERT" in st                       # keyin maximize
    r, st = press("down")
    assert "MAXIMIZED_VERT" not in st and near(r, ORIG), (r, st)   # asl joyga qaytdi
    r, st = press("down")
    assert near(r, (0, 520, 1920, 520)), r              # past yarmi
    r, st = press("right")
    assert near(r, (960, 520, 960, 520)), r             # pastki-o'ng chorak
    r, st = press("left")
    assert near(r, (0, 520, 1920, 520)), r
    r, st = press("left")
    assert near(r, (0, 520, 960, 520)), r               # pastki-chap chorak
    r, st = press("up")
    assert near(r, (0, 0, 960, 1040)), r                # chap yarim
    r, st = press("up")
    assert near(r, (0, 0, 960, 520)), r                 # yuqori-chap chorak
    r, st = press("right")
    assert near(r, (0, 0, 1920, 520)), r                # tepa yarmi
    r, st = press("down")
    assert near(r, ORIG), r                             # oddiy holat, asl joy
    r, st = press("down")
    assert near(r, (0, 520, 1920, 520)), r
    r, st = press("down")
    assert "HIDDEN" in st                               # minimize
    assert "snap down" in open(os.path.join(tmp, "win-shortcuts", "snap.log")).read(), "log yozilmadi"
    print("snap testlari o'tdi")


if __name__ == "__main__":
    main()
