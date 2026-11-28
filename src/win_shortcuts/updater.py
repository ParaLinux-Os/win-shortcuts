"""GitHub Releases orqali yangilanish: tekshirish, yuklash, tekshiruv, o'rnatish."""
import hashlib
import hmac
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request

from . import __version__

REPO = "TheUzbekDev/win-shortcuts"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
ALLOWED_HOSTS = {
    "api.github.com",
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
}
MAX_DEB = 50 * 1024 * 1024
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def vtuple(v):
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", v)
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def _check_url(url):
    u = urllib.parse.urlparse(url)
    if u.scheme != "https" or u.hostname not in ALLOWED_HOSTS:
        raise RuntimeError("ruxsat etilmagan manzil")


class _Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_Redirect)


def _open(url, accept="*/*"):
    _check_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": f"win-shortcuts/{__version__}", "Accept": accept})
    return _OPENER.open(req, timeout=20)


def check_update():
    """Yangi versiya bo'lsa dict, bo'lmasa None."""
    with _open(API, "application/vnd.github+json") as r:
        data = json.loads(r.read(2_000_000))
    m = re.fullmatch(r"v(\d+\.\d+\.\d+)", str(data.get("tag_name", "")))
    if not m or data.get("draft") or data.get("prerelease"):
        return None
    ver = m.group(1)
    if vtuple(ver) <= vtuple(__version__):
        return None
    name = f"win-shortcuts_{ver}_all.deb"
    deb = sums = None
    for a in data.get("assets", []):
        if a.get("name") == name:
            deb = a
        elif a.get("name") == "SHA256SUMS":
            sums = a
    if not deb:
        return None
    return {
        "version": ver,
        "name": name,
        "deb_url": deb["browser_download_url"],
        "size": int(deb.get("size") or 0),
        "digest": deb.get("digest"),
        "sums_url": sums["browser_download_url"] if sums else None,
    }


def _expected_sha(info):
    d = str(info.get("digest") or "")
    if d.startswith("sha256:") and HEX64.match(d[7:]):
        return d[7:]
    if info.get("sums_url"):
        with _open(info["sums_url"]) as r:
            for line in r.read(100_000).decode("utf-8", "replace").splitlines():
                parts = line.split()
                if len(parts) == 2 and parts[1].lstrip("*") == info["name"] and HEX64.match(parts[0]):
                    return parts[0]
    raise RuntimeError("checksum topilmadi — o'rnatish bekor qilindi")


def install(info):
    """Yuklaydi, tekshiradi, pkexec orqali o'rnatadi. Xatoda RuntimeError."""
    if info["size"] > MAX_DEB:
        raise RuntimeError("fayl juda katta")
    expected = _expected_sha(info)
    tmp = tempfile.mkdtemp(prefix="winsc-")  # 0700
    try:
        path = os.path.join(tmp, info["name"])
        h = hashlib.sha256()
        total = 0
        with _open(info["deb_url"]) as r, open(path, "wb") as f:
            while True:
                chunk = r.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_DEB:
                    raise RuntimeError("fayl juda katta")
                h.update(chunk)
                f.write(chunk)
        if not hmac.compare_digest(h.hexdigest(), expected):
            raise RuntimeError("SHA256 mos kelmadi — fayl buzilgan yoki almashtirilgan")
        os.chmod(path, 0o400)
        meta = subprocess.run(["dpkg-deb", "--field", path, "Package", "Version"],
                              capture_output=True, text=True, timeout=30)
        fields = dict(l.split(": ", 1) for l in meta.stdout.splitlines() if ": " in l)
        if fields.get("Package") != "win-shortcuts" or fields.get("Version") != info["version"]:
            raise RuntimeError("paket ichidagi nom/versiya reliz bilan mos emas")
        r = subprocess.run(["pkexec", "/usr/bin/win-shortcuts", "root-install", path, expected, info["version"]],
                           capture_output=True, text=True, timeout=1000)
        if r.returncode in (126, 127):
            raise RuntimeError("o'rnatish bekor qilindi (parol kiritilmadi yoki ruxsat berilmadi)")
        if r.returncode != 0:
            tail = "\n".join((r.stdout + "\n" + r.stderr).strip().splitlines()[-8:])
            hint = ""
            if "lock" in tail.lower():
                hint = "\nBoshqa dastur (masalan Update Manager) apt'ni band qilgan. Uni yopib, qayta urinib ko'ring."
            raise RuntimeError(f"o'rnatish xatosi (kod {r.returncode}):\n{tail}{hint}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
