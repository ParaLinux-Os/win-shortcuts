"""Win+D (almashinuvchi) va Win+1..9 mantig'i: soxta xprop/xdotool/xfconf-query bilan."""
import json
import os
import stat
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

XPROP = r'''#!/usr/bin/env python3
import json, os, sys
db = json.load(open(os.environ["FAKE_XW"]))
a = sys.argv[1:]
if a[0] == "-root":
    p = a[1]
    if p == "_NET_CLIENT_LIST_STACKING":
        vis = [i for i in db["stack"] if i not in db.get("not_in_stack", [])]
        print("_NET_CLIENT_LIST_STACKING(WINDOW): window id # " + ", ".join(hex(i) for i in vis))
    elif p == "_NET_CLIENT_LIST":
        print("_NET_CLIENT_LIST(WINDOW): window id # " + ", ".join(hex(int(i)) for i in db["win"]))
    elif p == "_NET_ACTIVE_WINDOW":
        print("_NET_ACTIVE_WINDOW(WINDOW): window id # " + hex(db["active"]))
    elif p == "_NET_CURRENT_DESKTOP":
        print("_NET_CURRENT_DESKTOP(CARDINAL) = 0")
else:
    w = db["win"][str(int(a[1], 16))]
    for p in a[2:]:
        if p == "_NET_WM_STATE":
            print("_NET_WM_STATE(ATOM) = " + ", ".join("_NET_WM_STATE_" + s for s in w["state"]))
        elif p == "_NET_WM_WINDOW_TYPE":
            if w["type"]:
                print("_NET_WM_WINDOW_TYPE(ATOM) = " + ", ".join("_NET_WM_WINDOW_TYPE_" + t for t in w["type"]))
            else:
                print("_NET_WM_WINDOW_TYPE:  not found.")
        elif p == "_NET_WM_DESKTOP":
            print("_NET_WM_DESKTOP(CARDINAL) = 0")
        elif p == "WM_CLASS":
            print("WM_CLASS(STRING) = " + ", ".join('"%s"' % c for c in w["class"]))
'''
XDOTOOL = r'''#!/usr/bin/env python3
import json, os, sys
P = os.environ["FAKE_XW"]
db = json.load(open(P))
a = sys.argv[1:]
w = db["win"][a[1]]
if a[0] == "windowminimize":
    if "HIDDEN" not in w["state"]:
        w["state"].append("HIDDEN")
elif a[0] == "windowmap":
    w["state"] = [s for s in w["state"] if s != "HIDDEN"]
elif a[0] == "windowactivate":
    if not os.environ.get("FAKE_NO_RESTORE"):
        w["state"] = [s for s in w["state"] if s != "HIDDEN"]
    i = int(a[1]); db["active"] = i; db["stack"].remove(i); db["stack"].append(i)
json.dump(db, open(P, "w"))
'''
WMCTRL = r'''#!/usr/bin/env python3
import json, os, sys
P = os.environ["FAKE_XW"]
db = json.load(open(P))
a = sys.argv[1:]
if a[0] == "-i" and a[1] == "-a" and not os.environ.get("FAKE_NO_A"):
    w = db["win"][str(int(a[2], 16))]
    w["state"] = [s for s in w["state"] if s != "HIDDEN"]
    db["active"] = int(a[2], 16)
json.dump(db, open(P, "w"))
'''
XFCONF = r'''#!/bin/sh
# xfconf-query -c xfce4-panel -p PROP
case "$4" in
  /panels) printf "Value is an array with 1 items:\n\n1\n";;
  /panels/panel-1/plugin-ids) printf "Value is an array with 4 items:\n\n1\n2\n4\n3\n";;
  /plugins/plugin-4) echo launcher;;
  /plugins/plugin-4/items) printf "Value is an array with 1 items:\n\nmissing.desktop\n";;
  /plugins/plugin-1) echo whiskermenu;;
  /plugins/plugin-2) echo launcher;;
  /plugins/plugin-3) echo launcher;;
  /plugins/plugin-2/items) printf "Value is an array with 2 items:\n\nterm.desktop\nextra.desktop\n";;
  /plugins/plugin-3/items) printf "Value is an array with 1 items:\n\nfiles.desktop\n";;
  *) exit 1;;
esac
'''


def script(path, body):
    open(path, "w").write(body)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)


def W(state=(), type_=("NORMAL",), cls=("x", "X")):
    return {"state": list(state), "type": list(type_), "class": list(cls)}


def main():
    tmp = tempfile.mkdtemp()
    db_path = os.path.join(tmp, "xw.json")
    for n, b in (("xprop", XPROP), ("xdotool", XDOTOOL), ("wmctrl", WMCTRL), ("xfconf-query", XFCONF)):
        script(os.path.join(tmp, n), b)
    os.environ.update(PATH=tmp + os.pathsep + os.environ["PATH"], FAKE_XW=db_path, XDG_RUNTIME_DIR=tmp,
                      XDG_CONFIG_HOME=tmp, XDG_DATA_HOME=os.path.join(tmp, "data"), XDG_DATA_DIRS=tmp + "/none")

    from win_shortcuts import windows
    windows.time.sleep = lambda *_: None  # sinov tezroq bo'lsin
    windows.LEARN_TRIES = 1

    def save(d):
        json.dump(d, open(db_path, "w"))

    def load():
        return json.load(open(db_path))

    hidden = lambda d, i: "HIDDEN" in d["win"][str(i)]["state"]  # noqa: E731

    # ---- Win+D ----
    save({"stack": [1, 2, 3, 4, 5], "active": 3, "win": {
        "1": W(["MAXIMIZED_VERT", "MAXIMIZED_HORZ"]), "2": W(), "3": W(),
        "4": W(type_=["DOCK"]), "5": W(["SKIP_TASKBAR"])}})
    windows.show_desktop()
    d = load()
    assert all(hidden(d, i) for i in (1, 2, 3)) and not hidden(d, 4) and not hidden(d, 5), "hammasi minimize bo'lmadi"
    assert "MAXIMIZED_VERT" in d["win"]["1"]["state"]
    windows.show_desktop()
    d = load()
    assert not hidden(d, 3) and hidden(d, 1) and hidden(d, 2), "faqat oxirgi oyna qaytishi kerak edi"
    assert d["active"] == 3
    windows.show_desktop()  # endi ko'rinadigan faqat 3 -> yana minimize
    assert hidden(load(), 3)
    windows.show_desktop()
    d = load()
    assert not hidden(d, 3) and hidden(d, 1) and "MAXIMIZED_VERT" in d["win"]["1"]["state"]
    # oxirgi oyna yopilgan bo'lsa: eng yuqoridagi yashirin oyna qaytadi
    windows.show_desktop()
    d = load()
    d["stack"].remove(3); del d["win"]["3"]
    save(d)
    windows.show_desktop()
    d = load()
    assert not hidden(d, 2) and hidden(d, 1), d

    # ---- Win+1..9 ----
    apps_dir = os.path.join(tmp, "apps")
    os.makedirs(apps_dir)
    term, files = os.path.join(apps_dir, "term.desktop"), os.path.join(apps_dir, "files.desktop")
    open(term, "w").write("[Desktop Entry]\nName=Term\nName[uz]=Terminal\nExec=xfce4-terminal %U\n")
    open(files, "w").write("[Desktop Entry]\nName=Files\nExec=env FOO=1 thunar %U\n")
    open(os.path.join(tmp, "win-shortcuts", "pins.conf"), "w").write(f"# pins\n{term}\n{files}\n")
    assert [a["name"] for a in windows.pins()] == ["Term", "Files"]

    launched = []
    windows._launch = launched.append
    base = {"stack": [10, 11, 12], "active": 10, "win": {
        "10": W(cls=("xfce4-terminal", "Xfce4-terminal")), "11": W(cls=("xfce4-terminal", "Xfce4-terminal")),
        "12": W(["HIDDEN"], cls=("thunar", "Thunar"))}}
    save(base)
    windows.app(2)  # thunar minimize -> oldingi holatida qaytadi
    d = load()
    assert not hidden(d, 12) and d["active"] == 12
    windows.app(2)  # faol -> minimize
    assert hidden(load(), 12)
    save(base)
    windows.app(1)  # terminal faol (ikki oyna) -> faqat faol oyna minimize, boshqasi tegilmaydi
    d = load()
    assert hidden(d, 10) and not hidden(d, 11), d
    d = load(); d["win"]["14"] = W(cls=("gimp", "Gimp")); d["stack"].append(14); d["active"] = 14; save(d)
    windows.app(1)  # 11 ochiq, lekin boshqa oyna oldida -> oldinga chiqadi (minimize emas)
    d = load()
    assert not hidden(d, 11) and d["active"] == 11
    windows.app(1)  # 11 faol -> minimize
    assert hidden(load(), 11)
    windows.app(1)  # hammasi minimize -> eng so'nggisi qaytadi
    d = load()
    assert sum(not hidden(d, i) for i in (10, 11)) == 1, d
    # minimize qilingan oyna "faol" bo'lib qolgan (xfwm4'da shunday bo'ladi): Win+N uni QAYTARISHI kerak
    save({"stack": [12], "active": 12, "win": {"12": W(["HIDDEN"], cls=("thunar", "Thunar"))}})
    windows.app(2)
    assert not hidden(load(), 12), "minimize qilingan faol oyna qaytmadi"
    # xdotool qaytara olmasa, wmctrl -a zaxira varianti
    save({"stack": [12], "active": 12, "win": {"12": W(["HIDDEN"], cls=("thunar", "Thunar"))}})
    os.environ["FAKE_NO_RESTORE"] = "1"
    windows.app(2)
    del os.environ["FAKE_NO_RESTORE"]
    assert not hidden(load(), 12), "zaxira usul ishlamadi"
    # uchinchi usul: xdotool windowactivate ham, wmctrl -a ham qaytara olmasa, windowmap
    save({"stack": [12], "active": 12, "win": {"12": W(["HIDDEN"], cls=("thunar", "Thunar"))}})
    os.environ["FAKE_NO_RESTORE"] = "1"
    os.environ["FAKE_NO_A"] = "1"
    windows.app(2)
    del os.environ["FAKE_NO_RESTORE"], os.environ["FAKE_NO_A"]
    assert not hidden(load(), 12), "windowmap usuli ishlamadi"
    # minimize qilingan oyna stack ro'yxatida bo'lmasa ham topilishi kerak (_NET_CLIENT_LIST)
    save({"stack": [12], "not_in_stack": [12], "active": 0, "win": {"12": W(["HIDDEN"], cls=("thunar", "Thunar"))}})
    windows.app(2)
    assert not hidden(load(), 12) and not launched, "stack'da yo'q minimize oyna topilmadi (yangi nusxa ochilmasligi kerak)"
    save(base)
    assert windows.app(3) == 1 and not launched
    d = load()
    del d["win"]["12"]; d["stack"].remove(12)
    save(d)
    windows.app(2)  # ishlamayapti -> ishga tushadi
    assert launched == [files], launched

    # exo-open / flatpak uslubidagi launcherlar (Xfce standart panel launcherlari) oynaga mos kelishi kerak
    exo = os.path.join(apps_dir, "exo-term.desktop")
    open(exo, "w").write("[Desktop Entry]\nName=Terminal Emulator\nExec=exo-open --launch TerminalEmulator %u\n")
    keys = windows._load_app(exo)["keys"]
    assert "xfce4-terminal" in keys and "exo-open" not in keys, keys
    fp = os.path.join(apps_dir, "ff.desktop")
    open(fp, "w").write("[Desktop Entry]\nName=Firefox\nExec=flatpak run --branch=stable org.mozilla.firefox @@u %u @@\n")
    assert "org.mozilla.firefox" in windows._load_app(fp)["keys"] and "firefox" in windows._load_app(fp)["keys"]
    os.makedirs(os.path.join(tmp, "xfce4"), exist_ok=True)
    open(os.path.join(tmp, "xfce4", "helpers.rc"), "w").write("TerminalEmulator=alacritty\n")
    assert windows._load_app(exo)["keys"][0] == "alacritty"
    os.remove(os.path.join(tmp, "xfce4", "helpers.rc"))
    open(os.path.join(tmp, "win-shortcuts", "pins.conf"), "w").write(exo + "\n")
    n = len(launched)
    save({"stack": [13], "not_in_stack": [13], "active": 0,
          "win": {"13": W(["HIDDEN"], cls=("xfce4-terminal", "Xfce4-terminal"))}})
    windows.app(1)  # exo-open launcher + minimize qilingan terminal -> yangi nusxa EMAS, qaytarish
    assert not hidden(load(), 13) and len(launched) == n, "exo-open launcher oynani topa olmadi"

    # pins.conf yo'q bo'lsa panel launcherlaridan
    os.remove(os.path.join(tmp, "win-shortcuts", "pins.conf"))
    for pid, name, exe in ((2, "term", "xfce4-terminal"), (3, "files", "thunar")):
        d_ = os.path.join(tmp, "xfce4", "panel", f"launcher-{pid}")
        os.makedirs(d_)
        open(os.path.join(d_, f"{name}.desktop"), "w").write(f"[Desktop Entry]\nName={name.title()}\nExec={exe}\n")
    names = [a["name"] for a in windows.pins()]
    # panel tartibi: term (ikki elementdan faqat birinchisi), topilmaydigan, files; topilmaydigan ham raqam egallaydi
    assert names == ["Term", "topilmadi: missing.desktop", "Files"], names
    save({"stack": [], "active": 0, "win": {}})
    launched.clear()
    assert windows.app(2) == 1 and not launched, "o'qilmagan launcher ochishga urinmasligi kerak"
    assert "O'QILMAGAN" in "\n".join(windows.slot_report())
    windows.app(3)  # Files 3-raqamda (panel tartibida), 2-raqam o'qilmagan bo'lsa ham siljimaydi
    assert launched == [files] or len(launched) == 1, launched
    # fokus qabul qilmaydigan oyna (xclock kabi): faol emas, lekin eng yuqorida -> minimize bo'ladi
    save({"stack": [12], "active": 0, "win": {"12": W(cls=("thunar", "Thunar"))}})
    windows.app(3)  # panel tartibida Files 3-raqamda
    assert hidden(load(), 12), "fokussiz yuqoridagi oyna minimize bo'lmadi"

    # ---- nom moslashtirish ----
    nm = windows._name_match
    assert nm("telegramdesktop", "telegramdesktop") and nm("libreoffice", "libreofficewriter")
    assert nm("chrome", "googlechromestable") and nm("xterm", "uxterm")
    assert not nm("firefox", "thunar") and not nm("term", "xfce4terminal")
    assert windows._exec_keys(["sh", "-c", "env FOO=1 xeyes --x"]) == ["xeyes"]
    assert windows._exec_keys(["/usr/bin/xlogo", "%u"]) == ["xlogo"]

    # ---- taskbar tartibi: pin'lar, keyin ishlab turgan boshqa dasturlar (ochilish tartibida) ----
    pf = os.path.join(tmp, "win-shortcuts", "pins.conf")
    open(pf, "w").write(f"{term}\n{files}\n")
    save({"stack": [10, 31], "not_in_stack": [30], "active": 31, "win": {
        "30": W(["HIDDEN"], cls=("gimp", "Gimp")), "31": W(cls=("vlc", "vlc")), "10": W(cls=("xfce4-terminal", "x"))}})
    rep = windows.slot_report()
    assert [l.split(" - ")[0] for l in rep] == ["1: Term (pin)", "2: Files (pin)", "3: Gimp", "4: vlc"], rep
    launched.clear()
    windows.app(3)  # mahkamlanmagan, lekin minimize qilingan oyna -> qaytadi
    assert not hidden(load(), 30)
    d = load(); d["active"] = 31; save(d)
    windows.app(4)  # faol -> minimize
    assert hidden(load(), 31)
    windows.app(2)  # Files yopiq pin -> ochadi
    assert launched == [files]
    assert windows.app(9) == 1

    # ---- o'rganish: Exec nomi oyna sinfiga mos kelmasa ham (wrapper), Win+N bilan ochilgach topiladi ----
    wrap = os.path.join(apps_dir, "myclock.desktop")
    open(wrap, "w").write("[Desktop Entry]\nName=My Clock\nExec=/opt/bin/myclock-wrapper\n")
    open(pf, "w").write(wrap + "\n")
    save({"stack": [], "active": 0, "win": {}})

    def fake_launch(path):  # dastur ochildi: yangi oyna paydo bo'ldi
        d = load(); d["win"]["20"] = W(cls=("xclock", "XClock")); d["stack"].append(20); d["active"] = 20; save(d)
    windows._launch = fake_launch
    windows.app(1)  # yopiq -> ochadi va sinfni eslab qoladi
    assert "xclock" in windows._load_learned()[wrap], windows._load_learned()
    d = load(); d["win"]["20"]["state"] = ["HIDDEN"]; d["stack"].remove(20); d["not_in_stack"] = [20]; d["active"] = 0; save(d)
    windows._launch = launched.append
    n = len(launched)
    windows.app(1)  # minimize -> o'rganilgan sinf bo'yicha topilib, QAYTADI (yangi nusxa EMAS)
    assert not hidden(load(), 20) and len(launched) == n, "o'rganilgan moslik ishlamadi"
    print("windows testlari o'tdi")


if __name__ == "__main__":
    main()
