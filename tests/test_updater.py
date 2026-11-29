"""Yangilovchi: limitsiz veb usul, zaxira API, qat'iy tekshiruvlar (tarmoqsiz)."""
import email.message
import io
import os
import sys
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from win_shortcuts import updater  # noqa: E402


def redirect_error(location, code=302):
    h = email.message.Message()
    h["Location"] = location
    return urllib.error.HTTPError("https://github.com/x", code, "Found", h, io.BytesIO())


class FakeOpener:
    def __init__(self, exc):
        self.exc = exc

    def open(self, *a, **k):
        raise self.exc


def main():
    base = "https://github.com/TheUzbekDev/win-shortcuts/releases/tag/"
    updater._NO_REDIRECT_OPENER = FakeOpener(redirect_error(base + "v1.0.9"))

    updater.__version__ = "1.0.0"
    r = updater.check_update()
    assert r["version"] == "1.0.9" and r["size"] == 0
    assert r["deb_url"] == "https://github.com/TheUzbekDev/win-shortcuts/releases/download/v1.0.9/win-shortcuts_1.0.9_all.deb"
    assert r["sums_url"].endswith("/v1.0.9/SHA256SUMS")
    updater.__version__ = "1.0.9"
    assert updater.check_update() is None, "bir xil versiyada yangilanish chiqmasligi kerak"
    updater.__version__ = "1.0.0"

    # nisbiy Location ham ishlaydi
    updater._NO_REDIRECT_OPENER = FakeOpener(redirect_error("/TheUzbekDev/win-shortcuts/releases/tag/v2.0.0"))
    assert updater.check_update()["version"] == "2.0.0"

    # zararli/noto'g'ri Location rad etiladi -> zaxira API'ga o'tadi (u ham limitda: do'stona xabar)
    def api_403(*a, **k):
        raise urllib.error.HTTPError(updater.API, 403, "rate limit exceeded", email.message.Message(), io.BytesIO())
    updater._open = api_403
    for bad in (base + "v1.0.9;rm", base + "v1.0.9/../x", "https://evil.example/releases/tag/v9.9.9"):
        updater._NO_REDIRECT_OPENER = FakeOpener(redirect_error(bad))
        try:
            r = updater.check_update()
        except RuntimeError as e:
            assert "limiti" in str(e), e
        else:
            assert r is None or r["version"] != "9.9.9", "begona/noto'g'ri versiya o'tib ketdi"

    # veb usul ishlamasa va API ishlasa, API natijasi olinadi
    updater._NO_REDIRECT_OPENER = FakeOpener(urllib.error.URLError("tarmoq yo'q"))
    import json

    class R(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): pass
    data = {"tag_name": "v1.5.0", "assets": [{"name": "win-shortcuts_1.5.0_all.deb", "size": 5,
            "browser_download_url": "https://github.com/x/y", "digest": "sha256:" + "a" * 64}]}
    updater._open = lambda *a, **k: R(json.dumps(data).encode())
    assert updater.check_update()["version"] == "1.5.0"

    # veb usul 403 bersa ham (limit) API ga o'tadi, ikkalasi ham limitda bo'lsa do'stona xabar
    updater._NO_REDIRECT_OPENER = FakeOpener(redirect_error("x", 403))
    updater._open = api_403
    try:
        updater.check_update()
    except RuntimeError as e:
        assert "limiti" in str(e)
    else:
        raise AssertionError("limit xabari chiqmadi")
    print("updater testlari o'tdi")


if __name__ == "__main__":
    main()
