"""Tasodifiy boshlang'ich joy/o'lcham va tugmalar bilan modelga asoslangan sinov (soxta WM)."""
import json
import os
import random
import sys
import tempfile

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import test_snap as T  # noqa: E402


def main():
    tmp = tempfile.mkdtemp()
    db_path = os.path.join(tmp, "xw.json")
    for n, b in (("xprop", T.XPROP), ("xwininfo", T.XWININFO), ("wmctrl", T.WMCTRL), ("xdotool", T.XDOTOOL), ("xrandr", T.XRANDR)):
        T.script(os.path.join(tmp, n), b)
    os.environ.update(PATH=tmp + os.pathsep + os.environ["PATH"], FAKE_XW=db_path, XDG_RUNTIME_DIR=tmp, XDG_CONFIG_HOME=tmp)
    from win_shortcuts import windows
    windows.time.sleep = lambda *_: None  # sinov tezroq bo'lsin

    WA = (0, 0, 1920, 1040)
    rng = random.Random(7)
    failures, checked, kinds = [], 0, {}

    for trial in range(int(os.environ.get('FUZZ_TRIALS', '40'))):
        inc = rng.choice([None, "1,1", "9,18", "8,16"])
        if inc:
            os.environ["FAKE_INC"] = inc
        else:
            os.environ.pop("FAKE_INC", None)
        ow, oh = rng.randint(200, 2200), rng.randint(150, 1250)
        ox, oy = rng.randint(-300, 1800), rng.randint(-100, 1000)
        if os.path.exists(os.path.join(tmp, "win-shortcuts", "snap.json")):
            os.remove(os.path.join(tmp, "win-shortcuts", "snap.json"))
        maximized = rng.random() < 0.2
        win = {"state": [], "fx": ox, "fy": oy, "cw": ow - 4, "ch": oh - 26}
        if maximized:
            win.update(state=["MAXIMIZED_VERT", "MAXIMIZED_HORZ"], fx=0, fy=0, cw=1916, ch=1014, old=[ox, oy, ow - 4, oh - 26])
        json.dump({"stack": [1], "active": 1, "win": {"1": win}}, open(db_path, "w"))

        def state_now():
            d = json.load(open(db_path))["win"]["1"]
            rect = (d["fx"], d["fy"], d["cw"] + 4, d["ch"] + 26)
            return rect, d["state"]

        rect, st = state_now()
        model = windows.classify(rect, WA, set(st))
        kinds[str(model) if model in ("N", "M") else "snapped"] = kinds.get(str(model) if model in ("N", "M") else "snapped", 0) + 1
        orig = rect if model == "N" else None
        hist = [('boshlang\'ich', rect, st, model)]
        tol = 20
        for key in [rng.choice(["up", "down", "left", "right"]) for _ in range(6)]:
            new = windows.step(model, key)
            assert windows.snap(key) == 0, (trial, key)
            rect, st = state_now()
            ok = True
            if new == "MIN":
                ok = "HIDDEN" in st
            elif new == "M":
                ok = "MAXIMIZED_VERT" in st
            elif new == "N":
                exp = orig if orig else (384, 208, 1152, 624)
                if model == "M" and not orig:
                    exp = None  # WM o'zi eski joyni qaytaradi
                ok = "MAXIMIZED_VERT" not in st and (exp is None or all(abs(a - b) <= tol for a, b in zip(rect, exp)))
            else:
                tgt = windows._target(WA, *new)
                ok = "MAXIMIZED_VERT" not in st and all(abs(a - b) <= tol for a, b in zip(rect, tgt))
            hist.append((key, model, new, rect, st))
            checked += 1
            if not ok:
                failures.append((trial, inc, hist))
                break
            if model == "N" and new not in ("N", "MIN"):
                pass
            if new == "N":
                orig = orig  # saqlangan asl joy ishlatildi; model bo'yicha qayta N dan chiqsak yangidan eslanadi
            if new == "N" and model == "M" and not orig:
                new = windows.classify(rect, WA, set(st))  # maximize'dan keyin WM eski joyni qaytaradi (u chorak bo'lishi mumkin)
            model = new
            if model == "MIN":
                break
            if model != "N" and orig is None:
                orig = None
            if model == "N":
                orig = rect  # N dan chiqishda joriy joy eslanadi
        # keyingi trial uchun yangi oyna
    print(f"tekshirildi: {checked} qadam, boshlang'ich holatlar: {kinds}")
    for f in failures[:8]:
        print("XATO:", f)
    assert not failures, f"{len(failures)} ta xato"
    print("snap fuzz testi o'tdi")


if __name__ == "__main__":
    main()
